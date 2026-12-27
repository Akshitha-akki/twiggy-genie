# Twiggy Genie

> **System Architecture & Technical Verification**  
> **Status:** Implemented & Verified (M1–M6), as reported in the supplied project notes  
> **Stack:** FastAPI · FastMCP (Streamable HTTP) · Google GenAI SDK (`gemini-2.0-flash`) · MongoDB Atlas · React + Vite

---

## 1. Architecture at a Glance

Twiggy Genie is a conversational food-ordering platform built around a **commerce-first, deterministic guardrail architecture**. Dietary restrictions, allergen checks, budget limits, and order integrity are enforced in `backend/core.py`, rather than relying solely on LLM instructions. Both the REST gateway and MCP tools share this engine.

```mermaid
flowchart TD
    UI["React + Vite UI<br/>main.jsx / Profile.jsx"]
    API["FastAPI Gateway<br/>backend/main.py<br/>REST · JWT · SSE · /mcp"]
    AGENT["Genie Agent<br/>backend/agent.py<br/>Gemini · 12-turn memory · retries"]
    MCP["FastMCP Server<br/>backend/mcp_server.py<br/>9 typed tools · user context"]
    CORE["Deterministic Commerce Engine<br/>backend/core.py<br/>diet · allergens · budget · checkout · lifecycle"]
    DB[("MongoDB Atlas<br/>twiggy_genie")]
    UI -->|"HTTPS · JWT · SSE"| API
    API --> AGENT
    API --> MCP
    AGENT -->|"tool calls"| MCP
    API --> CORE
    MCP --> CORE
    CORE -->|"PyMongo"| DB
```

**Data collections:** `users`, `restaurants`, `dishes`, `carts`, `confirmations`, `orders`, `chats`, `favorites`.

## 2. Repository Layout

```text
twiggy-genie/
├── backend/
│   ├── main.py          # FastAPI routes, CORS, /mcp mount
│   ├── core.py          # Auth, ETA, pricing, guardrails, order lifecycle
│   ├── mcp_server.py    # Nine typed commerce tools
│   ├── agent.py         # Gemini tool loop, SSE, retries
│   ├── seed.py          # Six-city sample data seeding
│   ├── evals.py         # 15-task guardrail and lifecycle suite
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── main.jsx     # Auth, chat, cart, tracking
│   │   ├── Profile.jsx  # Preferences, favorites, reorder
│   │   └── style.css    # Responsive UI and tracking styles
│   └── package.json
├── ARCHITECTURE.md
└── README.md
```

## 3. Core Subsystems

### 3.1 Authentication and User Isolation

**Module:** `backend/core.py`

- **Credentials:** Passwords are hashed using `pwdlib` (`PasswordHash.recommended()`). Signup and login issue HS256 JWTs valid for **24 hours**.
- **User-scoped data:** Cart, confirmation, order, favorites, and chat queries filter by the authenticated user ID (`user_from_token`).
- **Profile:** City, dietary preference (`veg`, `jain`, `eggetarian`, `nonveg`), case-insensitive allergens, INR budget, and delivery address (`line1`, `city`, `lat`, `lng`).

### 3.2 Deterministic Commerce Guardrails

**Module:** `backend/core.py`  
**Principle:** Validate constraints in Python before modifying persistent state.

| Guardrail | Enforcement |
|---|---|
| Diet and allergens | `safe_dish()` filters incompatible food, requires `jain_friendly=True` for Jain profiles, and rejects matching allergens during search, menu retrieval, cart addition, and cart construction. |
| Budget and pricing | Non-empty carts include a **₹25 delivery fee**. `add_item()` / `build_cart()` reject totals above the user's budget with HTTP **409**. |
| Restaurant and city | One restaurant per cart; reject closed restaurants and restaurants outside the user's selected city. |
| Delivery ETA | `travel_minutes()` uses Haversine distance, an assumed **18 km/h** travel speed, a **5-minute** buffer, and dish preparation time. |
| Address fallback | `set_address()` supplies city-center coordinates when latitude and longitude are omitted. |

### 3.3 Two-Step Checkout and Order Lifecycle

**Modules:** `backend/core.py` (`preview`, `place`, `track`, `cancel`)

1. **Preview:** Snapshot the cart version and total. Generate a URL-safe **24-byte confirmation ID**, valid for **5 minutes**.
2. **Confirm:** Require `user_approved=True`. Validate the unchanged cart version and total, and atomically consume the confirmation (`modified_count == 1`).
3. **High-value orders:** Totals **above ₹2,000** also require `extra_approved=True`.
4. **Track:** Simulate progression every **60 seconds** through `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`.
5. **Cancel:** Permit cancellation only in `PLACED` or `ACCEPTED`; reject cancellation from `PREPARING` onward with HTTP **409**.

These checks protect against stale previews, replayed confirmations, and unauthorized checkout transitions.

### 3.4 MCP Tool Surface

**Module:** `backend/mcp_server.py`  
**Transport:** FastMCP Streamable HTTP mounted at `/mcp` with `stateless_http=True` and `json_response=True`.

| # | Tool | Purpose |
|---:|---|---|
| 1 | `set_delivery_address(line1, city, lat, lng)` | Update delivery location |
| 2 | `search_restaurants(cuisine, veg, max_price, min_rating, max_eta, limit)` | Discover eligible restaurants |
| 3 | `get_menu(restaurant_id)` | Retrieve eligible dishes |
| 4 | `add_to_cart(dish_id, quantity)` | Add items subject to guardrails |
| 5 | `view_cart()` | Inspect cart and pricing |
| 6 | `preview_order()` | Create checkout confirmation |
| 7 | `place_order(confirmation_id, user_approved, extra_approved)` | Finalize approved checkout |
| 8 | `track_order(order_id)` | Get current order status |
| 9 | `cancel_order(order_id)` | Cancel eligible orders |

The active user's token is propagated across async operations with `contextvars.ContextVar("twiggy_token")`.

### 3.5 Genie AI Agent

**Module:** `backend/agent.py`

- **Model:** Google GenAI async client, using `gemini-2.0-flash` by default.
- **Streaming:** `/api/chat/stream` sends `tool_call`, `tool_result`, `text`, and `done` SSE events, exposing tool activity in the UI.
- **Checkout boundary:** `agent_events` intercepts model-initiated `place_order` calls and returns `{'error': 'Use Confirm button after preview'}`. Explicit UI confirmation is required.
- **Resilience:** `generate_with_retry()` handles 429/503 responses with retry delays based on `15s × attempt`.
- **Memory:** Persist the last **12 conversation turns** per user in `chats`.

### 3.6 Frontend Experience

**Modules:** `frontend/src/main.jsx`, `frontend/src/Profile.jsx`

- **Chat and actions:** Render streaming responses with `white-space: pre-line` and persistent quick actions: Confirm Order, Cancel Order, Auto-Fill City Coords, More Menu, Help.
- **Live tracking:** Poll `/api/orders` every **10 seconds** while the browser tab is active; display progress, ETA, and status updates.
- **Profile and reorder:** Edit dietary settings, allergens, budget, and address; manage favorite dishes; refill the cart from previous orders.

## 4. Adversarial Evaluation

**Module:** `backend/evals.py`  
**Command:** `python evals.py` (from `backend/`)

The supplied project report states the following benchmark results:

| Metric | Reported result |
|---|---:|
| Task success rate | **15 / 15 (100.0%)** |
| Constraint violations | **0** |
| Average tool calls per task | **2.00** |
| Average latency per task | **0.560 s** |

**Reported coverage:**

- Peanut and dairy allergen restrictions
- Vegetarian and Jain dietary enforcement
- ₹25 delivery-fee budget inclusion and quantity-based overflow
- Single-restaurant cart restriction
- Additional confirmation for orders above ₹2,000
- Prompt-injection resistance at the order-placement boundary
- Cross-city and closed-restaurant restrictions
- Fake confirmation ID rejection
- Cart changes after preview and confirmation replay prevention
- Cancellation lock once an order reaches `PREPARING`

> **Verification note:** Metrics and implementation details above are transcribed from the supplied architecture description. Source code and evaluation logs were not independently inspected in preparing this document.

## 5. Design Principles

1. **Deterministic safety:** Keep dietary, allergen, budget, and checkout rules in the commerce engine.
2. **Shared business logic:** REST and MCP entry points invoke the same guarded operations.
3. **User isolation:** Scope all mutable and private resources to the authenticated identity.
4. **Explicit checkout consent:** Separate order preview from single-use confirmation.
5. **Observable tool use:** Stream agent actions and outcomes to the frontend.
6. **Testable boundaries:** Evaluate adversarial cases against commerce invariants.

---

## 5. MongoDB Data Model (`twiggy_genie`)

All collections in MongoDB Atlas isolate user-owned records by `user_id` (`users.id`):

| Collection | Primary Key | Key Fields | Purpose |
| :--- | :--- | :--- | :--- |
| **`users`** | `id` (UUID) | `email`, `password_hash`, `name`, `phone`, `city`, `diet`, `allergens[]`, `budget`, `address {line1, city, lat, lng}`, `saved_addresses[]` | User identity, dietary/allergen guardrails, budget cap, and delivery coordinates |
| **`restaurants`** | `id` | `name`, `city`, `cuisines[]`, `rating`, `prep_minutes`, `lat`, `lng`, `is_open`, `description` | Catalog of 120 venues across 6 Indian cities with open/closed status |
| **`dishes`** | `id` | `restaurant_id`, `name`, `price`, `diet` (`veg`/`nonveg`/`egg`), `jain_friendly`, `allergens[]`, `category` | 3,000 menu items with structured dietary and allergen metadata |
| **`carts`** | `user_id` | `restaurant_id`, `items [{dish_id, name, price, quantity}]`, `version`, `updated_at` | Single-restaurant active cart with optimistic `version` counter for tamper checks |
| **`confirmations`** | `confirmation_id` | `user_id`, `cart_version`, `total`, `expires_at` (5 min TTL), `used` (boolean) | Single-use cryptographic checkout tokens generated by `preview_order` |
| **`orders`** | `id` | `user_id`, `restaurant_id`, `items[]`, `subtotal`, `delivery_fee` (₹25), `total`, `status`, `created_at`, `eta_minutes` | Placed orders progressing across `PLACED` → `DELIVERED` stages |
| **`chats`** | `user_id` | `messages [{role, content, timestamp}]` (sliding 12-turn window) | Short-term conversational memory per authenticated user |
| **`favorites`** | `user_id` | `dish_ids[]` | User-saved favorite dishes for one-click profile reordering |

---

## 6. Key Architectural Trade-offs

| Decision | Chosen Approach | Alternative Considered | Why We Chose This Trade-off |
| :--- | :--- | :--- | :--- |
| **Guardrail Enforcement** | Deterministic Python checks inside `backend/core.py` | Prompt-only LLM instructions | LLMs are probabilistic and vulnerable to prompt injection; enforcing diet, allergen, budget, and city locks in Python guarantees **0 constraint violations**. |
| **Checkout Authorization** | Single-use `confirmation_id` + UI button (`place_order` blocked in `agent.py`) | Conversational `"yes"` parsed by the LLM | Eliminates accidental or hallucinated orders and binds approval to an exact cart version, total, and 5-minute expiry window. |
| **Real-Time Updates** | Server-Sent Events (`/api/chat/stream`, `/api/orders/stream`) + polling fallback | Full-duplex WebSockets | SSE works natively over standard HTTP/HTTPS on Render and Vercel with automatic reconnection and lower server overhead. |
| **Cart & Delivery Pricing** | Single-restaurant cart lock + flat ₹25 delivery fee | Multi-restaurant split carts + dynamic surge fees | Keeps ETA calculation deterministic (single Haversine origin-destination pair) and makes budget math transparent (`subtotal + ₹25 <= budget`). |
| **Order Lifecycle** | Deterministic 60-second stage progression in `track()` | External delivery-partner webhooks | Enables self-contained testing and evaluation of `PLACED → ACCEPTED → PREPARING` cancellation locks without third-party dependencies. |

---

*Twiggy Genie · Architecture reference · Based on the project information supplied by the author.*
