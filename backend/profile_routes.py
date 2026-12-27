"""Add-on routes. Register with app.include_router(router) in main.py."""
import uuid
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from typing import Literal
from core import db,safe_dish,add_item
from main import auth
router=APIRouter(prefix='/api',tags=['Profile and saved items'])
class Address(BaseModel):
    label:str=Field(min_length=1,max_length=40)
    line1:str=Field(min_length=3,max_length=250)
    city:str=Field(min_length=2,max_length=60)
    lat:float=Field(ge=-90,le=90)
    lng:float=Field(ge=-180,le=180)
class Details(BaseModel):
    name:str=Field(default='',max_length=100)
    phone:str=Field(default='',max_length=20)
class Preferences(BaseModel):
    diet:Literal['veg','jain','eggetarian','nonveg']
    allergens:list[str]
    budget:int=Field(ge=1,le=100000)
@router.patch('/profile/details')
def details(data:Details,u=Depends(auth)):
    db.users.update_one({'id':u['id']},{'$set':data.model_dump()})
    return {'ok':True}
@router.patch('/profile/preferences')
def preferences(data:Preferences,u=Depends(auth)):
    db.users.update_one({'id':u['id']},{'$set':data.model_dump()})
    return {'ok':True}
@router.get('/addresses')
def addresses(u=Depends(auth)):
    return list(db.addresses.find({'user_id':u['id']},{'_id':0}))
@router.post('/addresses')
def save_address(data: Address, u=Depends(auth)):
    address = data.model_dump()

    existing = db.addresses.find_one({
        'user_id': u['id'],
        'line1': address['line1'],
        'city': address['city'],
        'lat': address['lat'],
        'lng': address['lng']
    })

    if existing:
        raise HTTPException(
            status_code=409,
            detail='This address is already saved.'
        )

    a = {
        'id': uuid.uuid4().hex,
        'user_id': u['id'],
        **address
    }

    db.addresses.insert_one(a)

    return {
        k: v
        for k, v in a.items()
        if k != '_id'
    }
@router.put('/addresses/{address_id}/default')
def select_address(address_id:str,u=Depends(auth)):
    a=db.addresses.find_one({'id':address_id,'user_id':u['id']})
    if not a:raise HTTPException(404,'Address not found')
    db.users.update_one({'id':u['id']},{'$set':{'address':{'line1':a['line1'],'lat':a['lat'],'lng':a['lng']},'city':a['city']}})
    return {'ok':True}
@router.delete('/addresses/{address_id}')
def delete_address(address_id:str,u=Depends(auth)):
    result=db.addresses.delete_one({'id':address_id,'user_id':u['id']})
    if not result.deleted_count:raise HTTPException(404,'Address not found')
    return {'ok':True}
@router.get('/favorites')
def favorites(u=Depends(auth)):
    return list(db.favorites.find({'user_id':u['id']},{'_id':0}))
@router.post('/favorites/{dish_id}')
def favorite(dish_id:str,u=Depends(auth)):
    d=db.dishes.find_one({'id':dish_id})
    if not d:raise HTTPException(404,'Dish not found')
    db.favorites.update_one({'user_id':u['id'],'dish_id':dish_id},{'$set':{'user_id':u['id'],'dish_id':dish_id,'name':d['name']}},upsert=True)
    return {'ok':True}
@router.delete('/favorites/{dish_id}')
def unfavorite(dish_id:str,u=Depends(auth)):
    db.favorites.delete_one({'user_id':u['id'],'dish_id':dish_id})
    return {'ok':True}
@router.post('/orders/{order_id}/reorder')
def reorder(order_id:str,u=Depends(auth)):
    order=db.orders.find_one({'id':order_id,'user_id':u['id']})
    if not order:raise HTTPException(404,'Order not found')
    # Revalidate every dish and prevent partial cart changes on an invalid order.
    lines=order['cart']['items']
    restaurant_ids={x['restaurant_id'] for x in lines}
    if len(restaurant_ids)!=1:raise HTTPException(409,'Reorder supports one restaurant')
    for line in lines:
        d=db.dishes.find_one({'id':line['dish_id']})
        rr=db.restaurants.find_one({'id':line['restaurant_id']})
        if not d or not rr or not rr['is_open'] or rr['city']!=u['city'] or not safe_dish(d,u):
            raise HTTPException(409,'Previous order is no longer eligible')
    db.carts.update_one({'user_id':u['id']},{'$set':{'items':[{'dish_id':x['dish_id'],'quantity':x['quantity']} for x in lines]},'$inc':{'version':1}},upsert=True)
    return {'ok':True,'message':'Cart updated. Preview and explicitly confirm before ordering.'}
