from fastapi import FastAPI
from .routes import router

app = FastAPI(title="Harbor")
app.include_router(router, prefix="/api")
