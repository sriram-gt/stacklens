from fastapi import APIRouter
from .orders import orders

router = APIRouter(prefix="/v1")
router.include_router(orders, prefix="/shop")
