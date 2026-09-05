import io
import openpyxl
import pytest
from datetime import date
from fastapi.testclient import TestClient

from main import app
from app.database import SessionLocal
from app.models import User, SalesEntry, Customer
from app.auth import hash_password


@pytest.fixture
def client_with_data():
    db = SessionLocal()
    try:
        # Create test user
        user = db.query(User).filter(User.username == "test_excel_user").first()
        if not user:
            user = User(
                username="test_excel_user",
                password_hash=hash_password("pass123"),
                role="admin",
                credits=100
            )
            db.add(user)
            db.commit()
            db.refresh(user)

        # Create test customers
        c1 = db.query(Customer).filter(Customer.name == "Credence Housing Ltd").first()
        if not c1:
            c1 = Customer(name="Credence Housing Ltd", address="Dhanmondi, Dhaka")
            db.add(c1)
        c2 = db.query(Customer).filter(Customer.name == "Unimass Holding Ltd").first()
        if not c2:
            c2 = Customer(name="Unimass Holding Ltd", address="Gulshan, Dhaka")
            db.add(c2)
        db.commit()

        # Clean existing test entries for test customers
        db.query(SalesEntry).filter(SalesEntry.customer_name.in_(["Credence Housing Ltd", "Unimass Holding Ltd"])).delete()
        db.commit()

        # Add sample entries for current month
        today = date.today()
        e1 = SalesEntry(
            date=today,
            serial_no=1,
            challan_no="27946",
            customer_name="Credence Housing Ltd",
            address="Dhanmondi, Dhaka",
            vehicle_no="DHK-1234",
            brick_type="1st Class",
            quantity=4500,
            truck_fare=0.0,
            rate_with_fare=15.70,
            rate_without_fare=15.70,
            loading_unloading=0.25,
            sales_commission=0.20,
            total_amount=70650.0,
            payment_type="DUE",
            dispatch_point="HEAD_OFFICE"
        )
        e2 = SalesEntry(
            date=today,
            serial_no=2,
            challan_no="27947",
            customer_name="Credence Housing Ltd",
            address="Dhanmondi, Dhaka",
            vehicle_no="DHK-5678",
            brick_type="Picket",
            quantity=3000,
            truck_fare=0.0,
            rate_with_fare=15.00,
            rate_without_fare=15.00,
            loading_unloading=0.25,
            sales_commission=0.20,
            total_amount=45000.0,
            payment_type="CHEQUE",
            dispatch_point="HEAD_OFFICE"
        )
        e3 = SalesEntry(
            date=today,
            serial_no=3,
            challan_no="27948",
            customer_name="Unimass Holding Ltd",
            address="Gulshan, Dhaka",
            vehicle_no="DHK-9999",
            brick_type="2nd Class",
            quantity=2000,
            truck_fare=0.0,
            rate_with_fare=10.00,
            rate_without_fare=10.00,
            loading_unloading=0.0,
            sales_commission=0.0,
            total_amount=20000.0,
            payment_type="CASH",
            dispatch_point="FACTORY"
        )
        db.add_all([e1, e2, e3])
        db.commit()

        client = TestClient(app)
        # Login
        client.post("/login", data={"username": "test_excel_user", "password": "pass123"}, follow_redirects=True)
        yield client

    finally:
        db.close()


def test_monthly_excel_template_alignment(client_with_data):
    today = date.today()
    response = client_with_data.get(f"/reports/export/monthly?month={today.month}&year={today.year}")
    assert response.status_code == 200
    assert "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in response.headers["content-type"]

    wb = openpyxl.load_workbook(io.BytesIO(response.content), data_only=False)
    sheet_title = today.strftime("%b-%y")
    assert sheet_title in wb.sheetnames

    ws = wb[sheet_title]
    # Header block checks
    assert ws["A1"].value == "H.Auto Bricks Limited"
    assert ws["A2"].value == "Sales Report"
    assert "Date " in str(ws["A3"].value)

    # Row 4 headers check
    row4_vals = [ws.cell(row=4, column=c).value for c in range(1, 9)]
    expected_headers = ['Date', 'Name of Party', 'Address', 'Challan No', 'Type of Bricks', 'Quantity', 'Rate without truck Fare', 'Amount']
    assert row4_vals == expected_headers

    # Row 5 data check (first entry should have valid columns and live formula)
    assert ws["B5"].value is not None
    assert ws["F5"].value is not None
    assert ws["G5"].value is not None
    assert ws["H5"].value == "=F5*G5"

    # Find the subtotal row dynamically
    subtotal_row = None
    for r in range(5, ws.max_row + 1):
        if ws.cell(row=r, column=5).value == "Total":
            subtotal_row = r
            break
    assert subtotal_row is not None
    last_data_row = subtotal_row - 1
    assert ws.cell(row=subtotal_row, column=6).value == f"=SUBTOTAL(9,F5:F{last_data_row})"
    assert ws.cell(row=subtotal_row, column=8).value == f"=SUBTOTAL(9,H5:H{last_data_row})"

    # Break Down table check
    bd_title_row = subtotal_row + 3
    assert ws.cell(row=bd_title_row, column=1).value == "Break Down"
    bd_headers = [ws.cell(row=bd_title_row + 1, column=c).value for c in range(1, 5)]
    assert bd_headers == ['SL', 'Type of Bricks', 'Quantity', 'Amount']

    # 1st Class row
    first_class_row = bd_title_row + 2
    assert ws.cell(row=first_class_row, column=2).value == "1st Class"
    assert ws.cell(row=first_class_row, column=3).value == f'=SUMIF(E$5:E${last_data_row}, "1st Class", F$5:F${last_data_row})'
    assert ws.cell(row=first_class_row, column=4).value == f'=SUMIF(E$5:E${last_data_row}, "1st Class", H$5:H${last_data_row})'

    # Sheet 2 Dispatch Summary check
    assert "Dispatch Summary" in wb.sheetnames


def test_single_ledger_excel_template_alignment(client_with_data):
    response = client_with_data.get("/reports/export/ledger?customer=Credence Housing Ltd")
    assert response.status_code == 200
    assert "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in response.headers["content-type"]

    wb = openpyxl.load_workbook(io.BytesIO(response.content), data_only=False)
    ws = wb.active

    # Customer name & address
    assert ws["A2"].value == "Credence Housing Ltd"
    assert "Dhanmondi" in str(ws["A3"].value)

    # Section Headers
    assert ws["A4"].value == "Sales Details"
    assert ws["G4"].value == "Received Details"

    # Column Headers (Row 5)
    row5_vals = [ws.cell(row=5, column=c).value for c in range(1, 10)]
    expected_headers = ['Date', 'Challan', 'PO No.', 'Quantity', 'Rate', 'Amount', 'Date', 'Cheque No', 'Amount']
    assert row5_vals == expected_headers

    # Row 6: First sales entry (DUE, so received cols empty)
    assert ws["B6"].value == 27946
    assert ws["D6"].value == 4500
    assert ws["E6"].value == 15.70
    assert ws["F6"].value == "=D6*E6"
    assert ws["G6"].value in (None, "")
    assert ws["H6"].value in (None, "")
    assert ws["I6"].value in (None, "")

    # Row 7: Second entry (CHEQUE, received cols populated)
    assert ws["B7"].value == 27947
    assert ws["D7"].value == 3000
    assert ws["E7"].value == 15.00
    assert ws["F7"].value == "=D7*E7"
    assert ws["H7"].value == "CHEQUE"
    assert ws["I7"].value == 45000.0

    # Summary rows (Credence has 2 entries: rows 6 and 7; summary at row 9, due at row 10)
    sum_row = 9
    assert ws.cell(row=sum_row, column=4).value == "=SUM(D6:D7)"
    assert ws.cell(row=sum_row, column=6).value == "=SUM(F6:F7)"
    assert ws.cell(row=sum_row, column=9).value == "=SUM(I6:I7)"

    due_row = 10
    assert ws.cell(row=due_row, column=8).value == "Due"
    assert ws.cell(row=due_row, column=9).value == f"=F{sum_row}-I{sum_row}"


def test_master_all_ledgers_excel_template_alignment(client_with_data):
    response = client_with_data.get("/reports/export/ledger/all")
    assert response.status_code == 200
    assert "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in response.headers["content-type"]

    wb = openpyxl.load_workbook(io.BytesIO(response.content), data_only=False)
    # Master sheet is All Due
    assert wb.sheetnames[0] == "All Due"
    ws_master = wb["All Due"]

    # Header check
    assert ws_master["B1"].value == "All Dhaka Party Outstanding Balance"
    assert "Up to-" in str(ws_master["H1"].value)

    # Column headers check
    row2_vals = [ws_master.cell(row=2, column=c).value for c in range(2, 11)]
    expected_headers = [
        'SL', 'Name of Party', 'Received Cheque Amount', 'Total Due',
        'Cheque Amount Less after Due', 'Rate', 'Quality',
        'Last Payment Date', 'Last Order Date'
    ]
    assert row2_vals == expected_headers

    # Both Credence Housing Ltd and Unimass Holding Ltd should have tabs
    assert any("Credence" in name for name in wb.sheetnames)
    assert any("Unimass" in name for name in wb.sheetnames)

    # Find Credence row in All Due sheet dynamically
    credence_tab = [n for n in wb.sheetnames if "Credence" in n][0]
    credence_row = None
    for r in range(3, ws_master.max_row + 1):
        if "Credence" in str(ws_master.cell(row=r, column=3).value or ""):
            credence_row = r
            break
    assert credence_row is not None

    rec_formula = str(ws_master.cell(row=credence_row, column=4).value)
    due_formula = str(ws_master.cell(row=credence_row, column=5).value)
    assert f"'{credence_tab}'!" in rec_formula
    assert f"'{credence_tab}'!" in due_formula
    assert ws_master.cell(row=credence_row, column=6).value == f"=E{credence_row}-D{credence_row}"
