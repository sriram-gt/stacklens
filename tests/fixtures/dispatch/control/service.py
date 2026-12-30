from control.records import Shipment


def load_shipment(tracking_id):
    return Shipment(tracking_id=tracking_id)
