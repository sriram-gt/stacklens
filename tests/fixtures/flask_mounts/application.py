import flask
from catalog import catalog as inventory
from orders import orders as direct

app = flask.Flask(__name__)
app.register_blueprint(inventory, url_prefix="/v1/")
app.register_blueprint(blueprint=direct, url_prefix=None, name="defaults")
app.register_blueprint(direct, url_prefix="", name="root")
