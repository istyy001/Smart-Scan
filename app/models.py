import uuid
from datetime import datetime, date

from sqlalchemy import (
    Column, Integer, String, Text, Float, Date, DateTime,
    Enum as SAEnum, ForeignKey, Boolean
)
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    api_key = Column(String(64), unique=True, nullable=True)
    role = Column(String(20), default="client", nullable=False)  # "admin" | "client"
    credits = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    credit_requests = relationship("CreditRequest", back_populates="user", cascade="all, delete-orphan")


class CreditRequest(Base):
    __tablename__ = "credit_requests"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    credits_requested = Column(Integer, nullable=False)
    amount_bdt = Column(Float, default=0.0)
    sender_number = Column(String(50), nullable=False)  # bKash sender number
    transaction_id = Column(String(100), nullable=False)  # bKash TrxID
    screenshot_path = Column(String(500), nullable=True)
    status = Column(String(20), default="PENDING", nullable=False, index=True)  # PENDING, APPROVED, REJECTED
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="credit_requests")


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    address = Column(String(255), default="")
    ledger_page = Column(String(50), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    entries = relationship("SalesEntry", back_populates="customer")
    aliases = relationship("CustomerAlias", back_populates="customer", cascade="all, delete-orphan")


class CustomerAlias(Base):
    __tablename__ = "customer_aliases"

    id = Column(Integer, primary_key=True, index=True)
    alias_name = Column(String(255), unique=True, nullable=False, index=True)
    canonical_name = Column(String(255), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    customer = relationship("Customer", back_populates="aliases")



class UploadBatch(Base):
    __tablename__ = "upload_batches"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    memo_date = Column(Date, nullable=False, index=True)
    image_path = Column(String(500), default="")
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String(20), default="PENDING", index=True)  # PENDING, REVIEWED, COMMITTED
    entry_count = Column(Integer, default=0)

    entries = relationship("SalesEntry", back_populates="batch")


class SalesEntry(Base):
    __tablename__ = "sales_entries"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, nullable=False, index=True)
    serial_no = Column(Integer, default=0)
    customer_name = Column(String(255), nullable=False, index=True)
    address = Column(String(255), default="")
    ledger_page = Column(String(50), default="")
    vehicle_no = Column(String(50), default="")
    challan_no = Column(String(50), default="")
    brick_type = Column(String(50), nullable=False)
    # 1st Class, Picket, 2nd Class, Adhla, Macadam, Siptin, Rabish
    quantity = Column(Float, nullable=False, default=0)
    unit = Column(String(10), default="PIS")  # PIS or CFT
    rate_with_fare = Column(Float, default=0)
    rate_without_fare = Column(Float, default=0)
    truck_fare = Column(Float, default=0)
    loading_unloading = Column(Float, default=0)
    sales_commission = Column(Float, default=0)
    total_amount = Column(Float, default=0)
    dispatch_point = Column(String(20), default="FACTORY")  # HEAD_OFFICE or FACTORY
    payment_type = Column(String(20), default="CASH")  # CASH, ADVANCE, DUE, CHEQUE
    remarks = Column(Text, default="")
    synced_to_erp = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Foreign keys
    batch_id = Column(String(36), ForeignKey("upload_batches.id"), nullable=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True, index=True)

    batch = relationship("UploadBatch", back_populates="entries")
    customer = relationship("Customer", back_populates="entries")
