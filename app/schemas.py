from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel


# --- Auth ---
class LoginRequest(BaseModel):
    username: str
    password: str


# --- Sales Entry ---
class SalesEntryCreate(BaseModel):
    date: date
    serial_no: int = 0
    customer_name: str
    address: str = ""
    ledger_page: str = ""
    vehicle_no: str = ""
    challan_no: str = ""
    brick_type: str
    quantity: float = 0
    unit: str = "PIS"
    rate_with_fare: float = 0
    rate_without_fare: float = 0
    truck_fare: float = 0
    loading_unloading: float = 0
    sales_commission: float = 0
    total_amount: float = 0
    dispatch_point: str = "FACTORY"
    payment_type: str = "CASH"
    remarks: str = ""


class SalesEntryUpdate(BaseModel):
    date: Optional[date] = None
    serial_no: Optional[int] = None
    customer_name: Optional[str] = None
    address: Optional[str] = None
    ledger_page: Optional[str] = None
    vehicle_no: Optional[str] = None
    challan_no: Optional[str] = None
    brick_type: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    rate_with_fare: Optional[float] = None
    rate_without_fare: Optional[float] = None
    truck_fare: Optional[float] = None
    loading_unloading: Optional[float] = None
    sales_commission: Optional[float] = None
    total_amount: Optional[float] = None
    dispatch_point: Optional[str] = None
    payment_type: Optional[str] = None
    remarks: Optional[str] = None


class SalesEntryResponse(BaseModel):
    id: int
    date: date
    serial_no: int
    customer_name: str
    address: str
    ledger_page: str
    vehicle_no: str
    challan_no: str
    brick_type: str
    quantity: float
    unit: str
    rate_with_fare: float
    rate_without_fare: float
    truck_fare: float
    loading_unloading: float = 0
    sales_commission: float = 0
    total_amount: float
    dispatch_point: str
    payment_type: str
    remarks: str
    synced_to_erp: bool
    batch_id: Optional[str] = None

    class Config:
        from_attributes = True


# --- Batch ---
class BatchCommitRequest(BaseModel):
    batch_id: str
    entries: List[SalesEntryCreate]


# --- OCR ---
class OCRResult(BaseModel):
    date: str
    entries: List[SalesEntryCreate]


# --- Reports ---
class DailyReportEntry(BaseModel):
    date: date
    customer_name: str
    address: str
    challan_no: str
    brick_type: str
    quantity: float
    rate_without_fare: float
    total_amount: float


class MonthlySummaryItem(BaseModel):
    brick_type: str
    total_quantity: float
    unit: str
    head_office_qty: float
    factory_qty: float


class LedgerEntry(BaseModel):
    date: date
    brick_type: str
    quantity: float
    rate_without_fare: float
    total_amount: float
    payment_type: str
    running_balance: float
