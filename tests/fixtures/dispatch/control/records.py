from sqlalchemy import Column, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Depot(Base):
    __tablename__ = "depots"
    id = Column(Integer, primary_key=True)


class Shipment(Base):
    __tablename__ = "shipments"
    tracking_id = Column(String, primary_key=True)
    depot_id = Column(Integer, ForeignKey("depots.id"))
    carrier_id = Column(Integer, ForeignKey("carriers.id"))
