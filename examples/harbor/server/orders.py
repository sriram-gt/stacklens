from fastapi import APIRouter
from .service import find_order

orders = APIRouter(prefix="/orders")


@orders.get("/{order_id}", response_model=dict)
def get_order(order_id: int, currency: str = "USD"):
    return find_order(order_id, currency)
