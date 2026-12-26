import orders as sales
from flask import Blueprint as Group

catalog = Group("catalog", __name__, url_prefix="/original/")
catalog.register_blueprint(sales.orders, url_prefix="/purchases/")
