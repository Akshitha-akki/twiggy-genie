import os,json,uuid
import asyncio
from contextlib import asynccontextmanager
from typing import Literal
from fastapi import FastAPI,HTTPException,Depends,Header,Request
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel,Field
from core import db,client,hasher,token_for,user_from_token,add_item,build_cart,preview,place,track,cancel,search,safe_dish
from mcp_server import mcp,current_token
from agent import agent_events

class Profile(BaseModel):
    diet:Literal['veg','jain','eggetarian','nonveg']='veg'
    allergens:list[str]=Field(default_factory=list)
    city:str='Bengaluru'
    budget:int=Field(default=500,ge=1)
    address:dict|None=None
class Signup(Profile):
    email:str
    password:str=Field(min_length=8)
class Login(BaseModel):
    email:str
    password:str
class CartInput(BaseModel):
    dish_id:str
    quantity:int=Field(ge=0,le=20)
class Checkout(BaseModel):
    confirmation_id:str
    user_approved:bool=False
    extra_approved:bool=False
class ChatInput(BaseModel):
    message:str=Field(min_length=1,max_length=2000)
# Authentication
def auth(authorization:str|None=Header(default=None)):
    if not authorization or not authorization.lower().startswith('bearer '):raise HTTPException(401,'Bearer token required')
    return user_from_token(authorization.split(' ',1)[1])
class MCPAuthMiddleware:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        headers={k.lower():v for k,v in scope.get('headers',[])}
        value=headers.get(b'authorization',b'').decode()
        if not value.lower().startswith('bearer '):return await self.reject(send)
        try:user_from_token(value.split(' ',1)[1])
        except Exception:return await self.reject(send)
        marker=current_token.set(value.split(' ',1)[1])
        try:await self.app(scope,receive,send)
        finally:current_token.reset(marker)
    async def reject(self,send):
        await send({'type':'http.response.start','status':401,'headers':[(b'content-type',b'application/json')]})
        await send({'type':'http.response.body','body':b'{"detail":"Unauthorized"}'})
@asynccontextmanager
async def lifespan(app):
    client.admin.command('ping')
    for collection,key in [('users','id'),('restaurants','id'),('dishes','id'),('orders','id'),('confirmations','id')]:db[collection].create_index(key,unique=True)
    db.users.create_index('email',unique=True,sparse=True)
    async with mcp.session_manager.run():yield
# app=FastAPI(title='Twiggy Genie Commerce API',lifespan=lifespan)
# app.add_middleware(CORSMiddleware,allow_origins=[os.getenv('CORS_ORIGIN','http://localhost:5173')],allow_credentials=True,allow_methods=['*'],allow_headers=['*'])
# FastAPI application
app = FastAPI(
    title="Twiggy Genie Commerce API",
    lifespan=lifespan
)

# Profile routes
from profile_routes import router as profile_router

app.include_router(profile_router)

# CORS configuration for Twiggy Genie frontend
cors_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

# Include any additional frontend origin configured in .env
extra_origin = os.getenv("CORS_ORIGIN")

if extra_origin:
    cors_origins.append(extra_origin.strip().rstrip("/"))

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(set(cors_origins)),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

app.mount('/mcp',MCPAuthMiddleware(mcp.streamable_http_app()))
@app.get('/api/health')
def health():return {'ok':True}
@app.post('/api/eval/token')
def eval_token(profile:Profile):
    u={'id':uuid.uuid4().hex,**profile.model_dump()};db.users.insert_one(u);return {'token':token_for(u)}
@app.post('/api/auth/signup')
def signup(data:Signup):
    if db.users.find_one({'email':data.email.lower()}):raise HTTPException(409,'Email exists')
    u={'id':uuid.uuid4().hex,**data.model_dump(exclude={'password'}),'email':data.email.lower(),'password_hash':hasher.hash(data.password)}
    db.users.insert_one(u);return {'token':token_for(u)}
@app.post('/api/auth/login')
def login(data:Login):
    u=db.users.find_one({'email':data.email.lower()})
    if not u or not u.get('password_hash') or not hasher.verify(data.password,u['password_hash']):raise HTTPException(401,'Invalid login')
    return {'token':token_for(u)}
@app.get('/api/profile')
def get_profile(u=Depends(auth)):return u
@app.put('/api/profile')
def update_profile(p:Profile,u=Depends(auth)):
    db.users.update_one({'id':u['id']},{'$set':p.model_dump()});return {**u,**p.model_dump()}
@app.get('/api/restaurants')
def restaurants(cuisine:str|None=None,max_price:int|None=None,min_rating:float|None=None,max_eta:int|None=None,u=Depends(auth)):
    return search(u,cuisine,max_price=max_price,min_rating=min_rating,max_eta=max_eta)
@app.get('/api/restaurants/{restaurant_id}/menu')
def menu(restaurant_id:str,u=Depends(auth)):
    r=db.restaurants.find_one({'id':restaurant_id,'city':u['city']},{'_id':0})
    if not r:raise HTTPException(404,'Restaurant not found')
    return {'restaurant':r,'dishes':[d for d in db.dishes.find({'restaurant_id':restaurant_id},{'_id':0}) if safe_dish(d,u)]}
@app.post('/api/cart')
def cart_add(data:CartInput,u=Depends(auth)):return add_item(u,data.dish_id,data.quantity)
@app.get('/api/cart')
def cart_view(u=Depends(auth)):return build_cart(u)
@app.post('/api/orders/preview')
def order_preview(u=Depends(auth)):return preview(u)
@app.post('/api/orders/place')
def order_place(data:Checkout,u=Depends(auth)):return place(u,data.confirmation_id,data.user_approved,data.extra_approved)
@app.get('/api/orders/{order_id}')
def order_track(order_id:str,u=Depends(auth)):return track(u,order_id)
@app.post('/api/orders/{order_id}/cancel')
def order_cancel(order_id:str,u=Depends(auth)):return cancel(u,order_id)
@app.get('/api/orders')
def orders(u=Depends(auth)):

    saved_orders = list(
        db.orders.find(
            {'user_id': u['id']},
            {'_id': 0}
        ).sort('created_at', -1).limit(20)
    )

    updated_orders = []

    for order in saved_orders:

        if order['status'] in ('CANCELLED', 'DELIVERED'):
            updated_orders.append(order)
            continue

        updated_order = track(
            u,
            order['id']
        )

        updated_orders.append(updated_order)

    return updated_orders
@app.post('/api/chat/stream')
async def chat_stream(data:ChatInput,request:Request,u=Depends(auth)):
    token=request.headers['authorization'].split(' ',1)[1]
    async def events():
        async for e in agent_events(u,token,data.message):yield 'data: '+json.dumps(e,default=str)+'\n\n'
    return StreamingResponse(events(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})

@app.get('/api/orders/stream')
async def stream_orders(token: str):
    u = user_from_token(token)

    async def event_generator():
        last_statuses = {}
        try:
            while True:
                active = list(
                    db.orders.find({'user_id': u['id']}, {'_id': 0})
                    .sort('created_at', -1)
                    .limit(5)
                )
                updates = []
                for o in active:
                    tracked = track(u, o['id'])
                    prev = last_statuses.get(tracked['id'])
                    if prev != tracked['status']:
                        last_statuses[tracked['id']] = tracked['status']
                        if prev is not None:
                            updates.append({
                                'id': tracked['id'],
                                'status': tracked['status'],
                                'eta_minutes': tracked.get('cart', {}).get('eta_minutes'),
                            })
                if updates:
                    yield f"data: {json.dumps({'type': 'order_update', 'updates': updates})}\n\n"
                else:
                    yield ": heartbeat\n\n"
                await asyncio.sleep(3)
        except asyncio.CancelledError:
            return

    return StreamingResponse(
        event_generator(),
        media_type='text/event-stream',
        headers={'Cache-Control': 'no-cache', 'Connection': 'keep-alive'},
    )
