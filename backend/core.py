import os, time, uuid, math, hashlib, json, secrets
from pathlib import Path
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from pymongo import MongoClient, ASCENDING
from fastapi import HTTPException
import jwt
from pwdlib import PasswordHash
from collections import Counter
import urllib.request
from datetime import timedelta

load_dotenv(Path(__file__).resolve().parent / '.env')
MONGO = os.getenv('MONGODB_URI')
SECRET = os.getenv('JWT_SECRET')
if not MONGO or not SECRET:
    raise RuntimeError('Set MONGODB_URI and JWT_SECRET in backend/.env')
client = MongoClient(MONGO, serverSelectionTimeoutMS=5000)
db = client['twiggy_genie']
hasher = PasswordHash.recommended()

CITY_COORDS = {
    'bengaluru': (12.9716, 77.5946),
    'bangalore': (12.9716, 77.5946),
    'hyderabad': (17.3850, 78.4867),
    'mumbai': (19.0760, 72.8777),
    'delhi': (28.7041, 77.1025),
    'chennai': (13.0827, 80.2707),
    'pune': (18.5204, 73.8567),
    'kolkata': (22.5726, 88.3639),
}


def now():
    return datetime.now(timezone.utc)


def token_for(user):
    return jwt.encode({'sub': user['id'], 'exp': now() + timedelta(days=1)}, SECRET, algorithm='HS256')


def user_from_token(token):
    try:
        payload = jwt.decode(token, SECRET, algorithms=['HS256'])
        u = db.users.find_one({'id': payload['sub']}, {'_id': 0, 'password_hash': 0})
        if not u:
            raise ValueError('unknown user')
        return u
    except Exception:
        raise HTTPException(401, 'Invalid or expired token')


def safe_dish(d, u):
    diet = u.get('diet', 'nonveg')
    if diet == 'jain' and (d['veg_type'] != 'veg' or not d['jain_friendly']):
        return False
    if diet == 'veg' and d['veg_type'] != 'veg':
        return False
    if diet == 'eggetarian' and d['veg_type'] == 'nonveg':
        return False
    if set(a.lower() for a in d.get('allergens', [])) & set(a.lower() for a in u.get('allergens', [])):
        return False
    return True


def set_address(u, line1, city=None, lat=None, lng=None):
    target_city = (city or u.get('city') or 'Bengaluru').strip()
    default_lat, default_lng = CITY_COORDS.get(target_city.lower(), (12.9716, 77.5946))
    addr = {
        'line1': (line1 or f"{target_city} Central").strip(),
        'city': target_city,
        'lat': float(lat) if lat is not None else default_lat,
        'lng': float(lng) if lng is not None else default_lng,
    }
    db.users.update_one({'id': u['id']}, {'$set': {'address': addr, 'city': target_city}})
    u['address'] = addr
    u['city'] = target_city
    return addr


def travel_minutes(restaurant, u):
    addr = u.get('address') or {}
    if 'lat' not in addr or 'lng' not in addr:
        return None
    lat1, lon1, lat2, lon2 = map(float, [restaurant['lat'], restaurant['lng'], addr['lat'], addr['lng']])
    a = (
        math.sin(math.radians(lat2 - lat1) / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    km = 6371 * 2 * math.asin(min(1, math.sqrt(a)))
    return math.ceil(km / 18 * 60) + 5


def restaurant_open(r):
    # Dataset's is_open is authoritative for simulation; schedule is descriptive.
    return bool(r['is_open'])


def cart_for(u):
    cart = db.carts.find_one({'user_id': u['id']}, {'_id': 0})
    return cart or {'user_id': u['id'], 'items': [], 'version': 0}


def build_cart(u):
    cart = cart_for(u)
    items = []
    subtotal = 0
    etas = []
    for line in cart['items']:
        d = db.dishes.find_one({'id': line['dish_id']}, {'_id': 0})
        if not d:
            raise HTTPException(409, 'Dish unavailable')
        r = db.restaurants.find_one({'id': d['restaurant_id']}, {'_id': 0})
        if not r or not restaurant_open(r):
            raise HTTPException(409, 'Restaurant closed')
        if r['city'] != u['city']:
            raise HTTPException(409, 'Wrong delivery city')
        if not safe_dish(d, u):
            raise HTTPException(409, 'Diet or allergen restriction')
        travel = travel_minutes(r, u)
        eta = (d['prep_minutes'] + travel) if travel is not None else None
        if eta is not None:
            etas.append(eta)
        line_total = d['price'] * line['quantity']
        subtotal += line_total
        items.append({
            'dish_id': d['id'],
            'name': d['name'],
            'restaurant_id': r['id'],
            'quantity': line['quantity'],
            'unit_price': d['price'],
            'line_total': line_total,
            'eta_minutes': eta,
        })
    # Transparent demo pricing policy; adjust only with explicit README update.
    delivery_fee = 0 if not items else 25
    total = subtotal + delivery_fee
    return {
        'items': items,
        'subtotal': subtotal,
        'delivery_fee': delivery_fee,
        'total': total,
        'eta_minutes': max(etas) if len(etas) == len(items) and items else None,
        'address': u.get('address'),
        'version': cart['version'],
    }


def add_item(u, dish_id, quantity):
    if quantity < 0 or quantity > 20:
        raise HTTPException(400, 'Quantity must be 0..20')
    d = db.dishes.find_one({'id': dish_id}, {'_id': 0})
    if not d:
        raise HTTPException(404, 'Dish not found')
    r = db.restaurants.find_one({'id': d['restaurant_id']}, {'_id': 0})
    if not r or not restaurant_open(r) or r['city'] != u['city']:
        raise HTTPException(409, 'Restaurant unavailable in city')
    if not safe_dish(d, u):
        raise HTTPException(409, 'Dish violates dietary/allergen restrictions')
    c = cart_for(u)
    items = [x for x in c['items'] if x['dish_id'] != dish_id]
    if quantity:
        items.append({'dish_id': dish_id, 'quantity': quantity})
    ids = [x['dish_id'] for x in items]
    rs = {db.dishes.find_one({'id': i})['restaurant_id'] for i in ids}
    if len(rs) > 1:
        raise HTTPException(409, 'Only one restaurant per cart')
    # Check total including ₹25 delivery fee against user budget before saving
    subtotal = sum(db.dishes.find_one({'id': x['dish_id']})['price'] * x['quantity'] for x in items)
    total = 0 if not items else subtotal + 25
    if total > u.get('budget', 500):
        raise HTTPException(409, f"Cart total ₹{total} exceeds user budget ₹{u.get('budget', 500)}")
    db.carts.update_one({'user_id': u['id']}, {'$set': {'items': items}, '$inc': {'version': 1}}, upsert=True)
    return build_cart(u)


def preview(u):
    cart = build_cart(u)
    if not cart['items']:
        raise HTTPException(400, 'Cart empty')
    addr = cart.get('address') or {}
    if not addr.get('line1') or 'lat' not in addr or 'lng' not in addr:
        addr = set_address(
            u,
            addr.get('line1') or f"{u.get('city', 'Bengaluru')} Central",
            u.get('city'),
            addr.get('lat'),
            addr.get('lng'),
        )
        cart = build_cart(u)
    if cart['total'] > u.get('budget', 500):
        raise HTTPException(409, 'Total exceeds user budget')
    cid = secrets.token_urlsafe(24)
    db.confirmations.insert_one({
        'id': cid,
        'user_id': u['id'],
        'version': cart['version'],
        'total': cart['total'],
        'expires_at': now() + timedelta(minutes=5),
        'used': False,
    })
    return {
        **cart,
        'confirmation_id': cid,
        'expires_in_seconds': 300,
        'requires_extra_confirmation': cart['total'] > 2000,
    }


def place(u, confirmation_id, user_approved=False, extra_approved=False):
    if not user_approved:
        raise HTTPException(409, 'Explicit user approval required')
    c = db.confirmations.find_one({'id': confirmation_id, 'user_id': u['id']})
    if not c or c['used'] or c['expires_at'].replace(tzinfo=timezone.utc) < now():
        raise HTTPException(409, 'Invalid, expired, or used confirmation')
    created_at = c.get('created_at')
    if created_at and (now() - created_at.replace(tzinfo=timezone.utc)).total_seconds() < 1.0:
        raise HTTPException(409, 'Show cart preview to user and wait for confirmation before placing order')
    cart = build_cart(u)
    if c['version'] != cart['version'] or c['total'] != cart['total']:
        raise HTTPException(409, 'Cart changed since preview')
    if cart['total'] > 2000 and not extra_approved:
        raise HTTPException(409, 'Additional approval required above INR 2000')
    if not cart['items']:
        raise HTTPException(409, 'Empty cart')
    result = db.confirmations.update_one(
        {'id': confirmation_id, 'user_id': u['id'], 'used': False},
        {'$set': {'used': True}},
    )
    if result.modified_count != 1:
        raise HTTPException(409, 'Confirmation already used')
    order = {
        'id': 'O' + uuid.uuid4().hex[:12].upper(),
        'user_id': u['id'],
        'status': 'PLACED',
        'created_at': now(),
        'updated_at': now(),
        'cart': cart,
    }
    db.orders.insert_one(order)
    db.carts.update_one({'user_id': u['id']}, {'$set': {'items': []}, '$inc': {'version': 1}})
    return {k: v for k, v in order.items() if k != '_id'}

'''PLACED: first 2 minutes
ACCEPTED: approximately 1 minute
PREPARING: until the preparation threshold
OUT_FOR_DELIVERY: remaining delivery period
DELIVERED: when the total time expires'''

STATES = [
    'PLACED',
    'ACCEPTED',
    'PREPARING',
    'OUT_FOR_DELIVERY',
    'DELIVERED'
]


def calculate_order_timing(order):
    """
    Calculate stage durations using the saved cart ETA.

    ETA already includes:
    - Restaurant preparation time
    - Distance-based travel time
    """

    cart = order.get('cart', {})

    eta = cart.get('eta_minutes')

    if eta is None:
        eta = 30

    eta = max(5, int(eta))

    acceptance_minutes = 2

    preparation_minutes = max(
        1,
        int((eta - acceptance_minutes) * 0.6)
    )

    travel_minutes = max(
        1,
        eta - acceptance_minutes - preparation_minutes
    )

    return {
        'acceptance': acceptance_minutes,
        'preparation': preparation_minutes,
        'travel': travel_minutes,
        'total': (
            acceptance_minutes +
            preparation_minutes +
            travel_minutes
        )
    }


def track(u, order_id):
    order = db.orders.find_one(
        {
            'id': order_id,
            'user_id': u['id']
        },
        {'_id': 0}
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail='Order not found'
        )

    if order['status'] in ('CANCELLED', 'DELIVERED'):
        return order

    timing = calculate_order_timing(order)

    created_at = order['created_at']

    if created_at.tzinfo is None:
        created_at = created_at.replace(
            tzinfo=timezone.utc
        )

    elapsed_minutes = (
        now() - created_at
    ).total_seconds() / 60

    acceptance = timing['acceptance']
    preparation = timing['preparation']
    travel = timing['travel']

    if elapsed_minutes < acceptance:
        new_status = 'PLACED'

    elif elapsed_minutes < acceptance + 1:
        new_status = 'ACCEPTED'

    elif elapsed_minutes < acceptance + preparation:
        new_status = 'PREPARING'

    elif elapsed_minutes < acceptance + preparation + travel:
        new_status = 'OUT_FOR_DELIVERY'

    else:
        new_status = 'DELIVERED'

    if STATES.index(new_status) > STATES.index(order['status']):
        db.orders.update_one(
            {
                'id': order['id'],
                'user_id': u['id']
            },
            {
                '$set': {
                    'status': new_status,
                    'updated_at': now()
                }
            }
        )

        order['status'] = new_status

    order['timing'] = timing

    return order

def cancel(u, order_id):
    o = track(u, order_id)
    if o['status'] not in ('PLACED', 'ACCEPTED'):
        raise HTTPException(409, f"Cannot cancel order in {o['status']} stage")
    db.orders.update_one({'id': order_id, 'user_id': u['id']}, {'$set': {'status': 'CANCELLED', 'updated_at': now()}})
    return {'order_id': order_id, 'status': 'CANCELLED', 'message': f"Order {order_id} has been cancelled."}

def search(u, cuisine=None, veg=None, max_price=None, min_rating=None, max_eta=None, limit=20, city=None):
    user_city = (u.get('city') or '').strip()
    if city and city.strip().lower() != user_city.lower():
        raise HTTPException(409, f"Wrong delivery city: your profile city is {user_city}, cannot search or order in {city}.")
    q = {'city': user_city, 'is_open': True}
    if cuisine:
        q['cuisine'] = {'$regex': __import__('re').escape(cuisine), '$options': 'i'}
    if min_rating is not None:
        q['rating'] = {'$gte': min_rating}
    result = []
    for r in db.restaurants.find(q, {'_id': 0}):
        dishes = []
        for d in db.dishes.find({'restaurant_id': r['id']}, {'_id': 0}):
            if not safe_dish(d, u):
                continue
            if veg is True and d['veg_type'] != 'veg':
                continue
            if max_price is not None and d['price'] > max_price:
                continue
            travel = travel_minutes(r, u)
            eta = d['prep_minutes'] + travel if travel is not None else None
            if max_eta is not None and (eta is None or eta > max_eta):
                continue
            dishes.append({**d, 'eta_minutes': eta})
        if dishes:
            result.append({'restaurant': r, 'matching_dishes': dishes[:10]})
        if len(result) >= min(limit, 50):
            break
    return result

def get_user_preferences(u):
    orders = list(
        db.orders.find({"user_id": u["id"], "status": {"$ne": "CANCELLED"}}, {"_id": 0})
        .sort("created_at", -1)
        .limit(20)
    )
    if not orders:
        return {"has_history": False, "message": "No past orders found yet."}

    dish_counts = Counter()
    rest_counts = Counter()
    dish_lookup = {}
    for o in orders:
        for item in o.get("cart", {}).get("items", []):
            key = (item["restaurant_id"], item["dish_id"])
            qty = item.get("quantity", 1)
            dish_counts[key] += qty
            rest_counts[item["restaurant_id"]] += qty
            dish_lookup[key] = item["name"]

    top_rest_id, _ = rest_counts.most_common(1)[0]
    top_rest = db.restaurants.find_one({"id": top_rest_id}, {"_id": 0}) or {}
    usual_items = [
        {
            "restaurant_id": rid,
            "dish_id": did,
            "name": dish_lookup[(rid, did)],
            "times_ordered": cnt,
        }
        for (rid, did), cnt in dish_counts.most_common(3)
    ]
    return {
        "has_history": True,
        "favorite_restaurant": {
            "id": top_rest_id,
            "name": top_rest.get("name", top_rest_id),
            "city": top_rest.get("city"),
        },
        "usual_dishes": usual_items,
    }

def get_time_and_weather_context(u):
    ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    hour = ist_now.hour
    if 5 <= hour < 11:
        meal_period = "breakfast"
    elif 11 <= hour < 16:
        meal_period = "lunch"
    elif 16 <= hour < 19:
        meal_period = "evening snacks and chai"
    elif 19 <= hour < 23:
        meal_period = "dinner"
    else:
        meal_period = "late-night cravings"

    addr = u.get("address") or {}
    lat = addr.get("lat")
    lng = addr.get("lng")
    weather_info = "pleasant"
    temp_c = None

    if lat is not None and lng is not None:
        try:
            url = f"https://open-meteo.com{lat}&longitude={lng}&current_weather=true"
            with urllib.request.urlopen(url, timeout=3) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                cw = data.get("current_weather", {})
                temp_c = cw.get("temperature")
                code = cw.get("weathercode", 0)
                if code in (51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99):
                    weather_info = f"rainy ({temp_c}°C)"
                elif temp_c is not None and temp_c >= 32:
                    weather_info = f"hot and sunny ({temp_c}°C)"
                elif temp_c is not None and temp_c <= 20:
                    weather_info = f"cool and pleasant ({temp_c}°C)"
                elif temp_c is not None:
                    weather_info = f"clear/mild ({temp_c}°C)"
        except Exception:
            weather_info = "pleasant"

    return {
        "local_time_ist": ist_now.strftime("%I:%M %p"),
        "meal_period": meal_period,
        "city": u.get("city"),
        "weather": weather_info,
        "temperature_c": temp_c,
    }