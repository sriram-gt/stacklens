from flask import Blueprint, Flask

app = Flask(__name__)
items = Blueprint("items", __name__, url_prefix="/items")
app.register_blueprint(items)


@items.route("/<int:key>", methods=["DELETE"])
def remove(key):
    return {"key": key}
