import contextvars
from mcp.server.fastmcp import FastMCP
from core import (
    user_from_token,
    search,
    db,
    add_item,
    build_cart,
    preview,
    place,
    track,
    cancel,
    safe_dish,
    set_address,
    get_user_preferences,
    get_time_and_weather_context,
)



current_token = contextvars.ContextVar("twiggy_token", default=None)
mcp = FastMCP(
    "Twiggy Commerce",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/",
)

def me():
    token = current_token.get()
    if not token:
        raise ValueError("Bearer token required")
    return user_from_token(token)

@mcp.tool()
def set_delivery_address(
    line1: str,
    city: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> dict:
    """Save delivery address for the user, auto-filling lat/lng from city if omitted."""
    addr = set_address(me(), line1, city, lat, lng)
    return {"status": "success", "address": addr}

@mcp.tool()
def search_restaurants(
    cuisine: str | None = None,
    veg: bool | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    limit: int = 10,
    city: str | None = None,
) -> list[dict]:
    return search(me(), cuisine, veg, max_price, min_rating, max_eta, limit, city)

@mcp.tool()
def get_menu(restaurant_id: str) -> dict:
    u = me()
    r = db.restaurants.find_one({"id": restaurant_id, "city": u["city"]}, {"_id": 0})
    if not r:
        raise ValueError("Restaurant not in city")
    return {
        "restaurant": r,
        "dishes": [
            d
            for d in db.dishes.find({"restaurant_id": restaurant_id}, {"_id": 0})
            if safe_dish(d, u)
        ],
    }

@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
    return add_item(me(), dish_id, quantity)

@mcp.tool()
def view_cart() -> dict:
    return build_cart(me())

@mcp.tool()
def preview_order() -> dict:
    return preview(me())

@mcp.tool()
def place_order(
    confirmation_id: str,
    user_approved: bool = False,
    extra_approved: bool = False,
) -> dict:
    return place(me(), confirmation_id, user_approved, extra_approved)

@mcp.tool()
def track_order(order_id: str) -> dict:
    return track(me(), order_id)

@mcp.tool()
def cancel_order(order_id: str) -> dict:
    return cancel(me(), order_id)

@mcp.tool()
def get_my_orders() -> list[dict]:
    """Fetch the user's recent orders and their current statuses."""
    u = me()
    orders = list(db.orders.find({"user_id": u["id"]}, {"_id": 0}).sort("created_at", -1).limit(5))
    return [track(u, o["id"]) for o in orders]


@mcp.tool()
def clear_cart() -> dict:
    """Remove all items from the user's cart."""
    u = me()
    db.carts.update_one({"user_id": u["id"]}, {"$set": {"items": []}, "$inc": {"version": 1}}, upsert=True)
    return build_cart(u)

@mcp.tool()
def get_usual_order() -> dict:
    """Fetch the user's favorite restaurant and most frequently ordered dishes from past orders."""
    return get_user_preferences(me())

@mcp.tool()
def get_weather_and_time_context() -> dict:
    """Get the user's current local IST time, meal period (breakfast/lunch/snacks/dinner), and live local weather to tailor food recommendations."""
    return get_time_and_weather_context(me())
