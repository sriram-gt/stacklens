from .models import Order


def find_order(key: int, currency: str):
    order = Order(id=key)
    return {"id": order.id, "currency": currency}
