from collector_config import mount_prefix
from flask import Blueprint, Flask

app = Flask(__name__)
events = Blueprint("events", __name__)


@events.post("/received")
def received():
    return "", 202


app.register_blueprint(events, url_prefix=mount_prefix())
