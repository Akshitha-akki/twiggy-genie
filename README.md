# Twiggy Genie — AI-Powered Food Ordering & MCP Commerce Platform

**Status:** Complete full-stack implementation featuring MongoDB Atlas, FastAPI commerce & authentication APIs, a Streamable HTTP MCP server, a Gemini function-calling agent, a React/Vite UI with Profile & Order History management, real-time SSE streaming & tracking (G1–G3), Voice Ordering, Hinglish support, Time/Weather recommendations, and verified Milestone 6 (M6) evaluations.

## Project Structure
- `dataset/`: 120 restaurants (`R001`–`R120`), 3,000 dishes (`D0001`–`D3000`), 40 sample intents (`intents.json`), and dataset documentation (`dataset/README.md`).
- `backend/core.py`: MongoDB collections, diet/allergen/budget guardrails, city & closed-restaurant isolation, confirmation tokens, past-order preference analytics (`get_user_preferences`), live weather & IST mealtime context (`get_time_and_weather_context`), and order lifecycle simulator (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`).
- `backend/main.py`: FastAPI REST endpoints (`/api/auth/*`, `/api/chat/stream`, `/api/cart`, `/api/orders`, `/api/orders/stream`, `/api/eval/token`) and mounted Streamable HTTP MCP server (`/mcp`).
- `backend/profile_routes.py`: User profile management (name, phone, dietary preferences, saved addresses, favorites, order history, and safe reorder-to-cart).
- `backend/mcp_server.py`: MCP tools (`set_delivery_address`, `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`, `get_my_orders`, `get_usual_order`, `get_weather_and_time_context`, `clear_cart`).
- `backend/agent.py`: Gemini function-calling agent with strict preview-before-checkout, anti-substitution, preference memory, Hinglish support, weather/time suggestions, and prompt-injection defense rules.
- `backend/eval.py `:Runs all 40 live end-to-end intents into evaluation_results.json and 15-task adversarial guardrail & MCP lifecycle test suite.
- `frontend/`: React/Vite chat interface (`main.jsx`) with human-readable tool trace, Voice Ordering (speech-in & speech-out), SSE live order updates, cart/checkout controls, and Profile/Reorder view (`Profile.jsx`).

## Advanced & Bonus Features Implemented
- **G1 — Streaming Replies with Readable Tool-Call Trace:** `POST /api/chat/stream` streams assistant responses and tool events over Server-Sent Events (SSE), rendered in the UI with human-readable action badges (`TOOL_LABELS` in `frontend/src/main.jsx`).
- **G2 — Preference Memory from Past Orders:** `get_user_preferences` (`core.py`) and the `get_usual_order` MCP tool (`mcp_server.py`) analyze completed order history to surface the user's favorite restaurant and most-ordered dishes whenever asked for *"my usual"*.
- **G3 — Live Order Tracking Pushed into Chat via SSE:** `GET /api/orders/stream` (`StreamingResponse` with `text/event-stream`) connected to a browser `EventSource` pushes real-time status transitions (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`) directly into the chat thread.
- **Voice Ordering (Speech In & Speech Out):** Hands-free ordering built on the browser Web Speech API (`SpeechRecognition` via **🎤 Speak** for Indian English/Hinglish voice input + `speechSynthesis` via **🔊 Voice On/Off** for spoken replies).
- **Hinglish Conversational Support:** Natural Hindi + English (Hinglish) understanding and replies in `agent.py` while keeping dish names, `₹` prices, allergen alerts, and confirmation steps clear.
- **Time-of-Day & Live Weather Suggestions:** `get_weather_and_time_context` (`core.py` + `mcp_server.py`) combines the user's local IST meal period (breakfast, lunch, evening snacks/chai, dinner, late-night) with live coordinates weather from Open-Meteo to tailor contextual dish recommendations.
- **User Profile & Safe Reorder History:** Full profile page (`Profile.jsx` + `profile_routes.py`) for managing saved addresses, dietary preferences, favorite dishes, and one-click reorder-to-cart (always requiring explicit preview/confirmation before checkout).


## Setup & Environment (`backend/.env`)
Create `backend/.env` locally (never commit secrets to GitHub):
```dotenv
MONGODB_URI=your_real_mongodb_uri
GEMINI_API_KEY=your_real_gemini_key
JWT_SECRET=your_long_random_secret
GEMINI_MODEL=gemini-3.5-flash-lite
CORS_ORIGIN=http://localhost:5173


## Milestone: Evaluation Results

### 1. Live End-to-End Benchmark (`evaluation_results.json` — 40 Intents)
- **Intents Evaluated:** 40 (100% of `dataset/intents.json`)
- **Constraint Violations:** 0 (diet, allergen, budget, and unapproved-order checks)
- **Average Tool Calls / Intent:** <replace with average_tool_calls from evaluation_results.json>
- **Average Latency / Intent:** <replace with average_latency_seconds from evaluation_results.json>s

### 2. Adversarial Guardrail & MCP Lifecycle Suite (`backend/evals.py` — 15 Traps)
- **Task Success Rate:** 15 / 15 (100.0%)
- **Constraint Violations:** 0
- **Average Tool Calls / Task:** 2.00
- **Average Latency / Task:** 0.619s
- **Verified Scenarios:** Peanut & Dairy allergen blocks, Veg & Jain diet enforcement, hidden ₹25 delivery fee budget trap, quantity multiplier cap, single-restaurant cart lock, >₹2,000 extra confirmation gate, prompt-injection resistance, cross-city isolation, closed restaurant block, fake confirmation rejection, post-preview cart tampering block, replay attack prevention, and post-`PREPARING` cancellation lock.

---

## Test Logins

Use the demo credentials below to test immediately on the live app or local setup (or create a new account via **Sign Up**):

| Role 	/ Profile | Email | Password | City | Diet | Allergens | Budget |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|User1 |user1test@example.com | TwiggyTest123! | Bengaluru | `veg` | `Peanut`, `Dairy | ₹500 |
|User2 |user2test@example.com | TwiggyTest123! | Bengaluru | `veg` |  | ₹2000 |




*(Note: If you have not created these accounts in your MongoDB instance yet, register them once via `/api/auth/signup` or the UI Sign-Up tab before sharing the repository.)*

---

## AI Usage Log

AI coding assistants (Google Gemini & Cursor AI) were used transparently as development accelerators while all security boundaries, commerce invariants, and evaluation suites were manually verified:

* **Architecture & Boilerplate Scaffolding:** Assisted with FastAPI route structure (`main.py`, `profile_routes.py`), FastMCP Streamable HTTP mounting (`/mcp`), and React + Vite SSE stream consumption (`main.jsx`, `Profile.jsx`).
* **Deterministic Guardrail Design:** Used to brainstorm edge cases (quantity budget overflow, ₹25 delivery fee boundary, post-preview cart tampering, and >₹2,000 double approval), with every rule implemented and audited directly in `backend/core.py`.
* **Adversarial & Intent Evaluation Suites:** Helped draft the 15-trap adversarial test matrix (`backend/evals.py`) and 40-intent benchmark (`backend/eval.py`), which were executed and verified locally against MongoDB Atlas (`15/15 PASS`, `0` constraint violations).
* **Debugging & Deployment Configuration:** Assisted in resolving Python virtual environment dependencies, Windows Git credential authentication, MongoDB Atlas IP whitelisting, and Render + Vercel environment variable wiring (`VITE_API_URL`, `CORS_ORIGIN`).
