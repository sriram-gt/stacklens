from control.service import load_shipment
from fastapi import APIRouter

router = APIRouter(prefix="/shipments")


@router.get("/{tracking_id}")
def shipment(tracking_id: str):
    return load_shipment(tracking_id)
