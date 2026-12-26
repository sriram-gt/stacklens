from flask import Blueprint

orders = Blueprint("orders", __name__, url_prefix="/orders")


@orders.get("/<int:order_id>/")
def details(order_id):
    return str(order_id)


@orders.get("/")
def index():
    return "orders"
