import pytest
from app.services.ocr import resolve_ditto_values, sanitize_and_reconcile_entries


def test_resolve_ditto_single_row():
    # Single row should be returned unchanged
    entries = [{"customer_name": "Credence Housing Ltd", "quantity": 3000}]
    resolved = resolve_ditto_values(entries)
    assert resolved == entries


def test_resolve_ditto_vertical_bars():
    entries = [
        {
            "serial_no": 1,
            "customer_name": "Credence Housing Ltd",
            "address": "Dhanmondi, Dhaka",
            "vehicle_no": "DHK-1234",
            "brick_type": "1st Class",
            "quantity": 3000,
            "rate_with_fare": 15.50,
            "rate_without_fare": 14.50,
            "truck_fare": 1.00,
            "loading_unloading": 0.25,
            "sales_commission": 0.20,
            "total_amount": 46500,
            "payment_type": "DUE",
        },
        {
            "serial_no": 2,
            "customer_name": "||",
            "address": "||",
            "vehicle_no": "DHK-5678",
            "brick_type": "Picket",
            "quantity": 2000,
            "rate_with_fare": 15.00,
            "rate_without_fare": 14.00,
            "truck_fare": 1.00,
            "loading_unloading": 0.25,
            "sales_commission": 0.20,
            "total_amount": 30000,
            "payment_type": "CASH",
        },
    ]

    resolved = resolve_ditto_values(entries)
    assert resolved[1]["customer_name"] == "Credence Housing Ltd"
    assert resolved[1]["address"] == "Dhanmondi, Dhaka"
    assert resolved[1]["vehicle_no"] == "DHK-5678"
    assert resolved[1]["brick_type"] == "Picket"


def test_resolve_ditto_consecutive_chaining():
    # 3 rows where row 2 and row 3 use ditto marks
    entries = [
        {
            "customer_name": "Basic Builders",
            "address": "Mirpur, Dhaka",
            "rate_with_fare": 12.50,
            "quantity": 1000,
            "total_amount": 12500,
        },
        {
            "customer_name": "||",
            "address": '"',
            "rate_with_fare": "||",
            "quantity": 2000,
            "total_amount": 0,
        },
        {
            "customer_name": "||",
            "address": "||",
            "rate_with_fare": 12.50,
            "quantity": 3000,
            "total_amount": 37500,
        },
    ]

    resolved = resolve_ditto_values(entries)
    assert resolved[1]["customer_name"] == "Basic Builders"
    assert resolved[1]["address"] == "Mirpur, Dhaka"
    assert resolved[1]["rate_with_fare"] == 12.50
    # Total amount recalculated
    assert resolved[1]["total_amount"] == 25000

    assert resolved[2]["customer_name"] == "Basic Builders"
    assert resolved[2]["address"] == "Mirpur, Dhaka"


def test_resolve_ditto_various_tokens():
    # Test "//", ",,", '""', "do"
    entries = [
        {"customer_name": "Star Enterprise", "payment_type": "ADVANCE"},
        {"customer_name": "//", "payment_type": "||"},
        {"customer_name": ",,", "payment_type": '""'},
        {"customer_name": "do", "payment_type": "CHEQUE"},
    ]

    resolved = resolve_ditto_values(entries)
    assert resolved[1]["customer_name"] == "Star Enterprise"
    assert resolved[1]["payment_type"] == "ADVANCE"
    assert resolved[2]["customer_name"] == "Star Enterprise"
    assert resolved[2]["payment_type"] == "ADVANCE"
    assert resolved[3]["customer_name"] == "Star Enterprise"
    assert resolved[3]["payment_type"] == "CHEQUE"


def test_dash_and_none_do_not_propagate():
    # Demonstrates that dashes and None are NOT treated as ditto marks
    # (fixing the bug where 'R.M Politech' propagated to subsequent rows)
    entries = [
        {
            "serial_no": 1,
            "customer_name": "R.M Politech",
            "address": "Shibrampur",
            "truck_fare": 0.75,
            "remarks": "K-1"
        },
        {
            "serial_no": 2,
            "customer_name": None,
            "address": "-",
            "truck_fare": 0,
            "remarks": None
        },
        {
            "serial_no": 3,
            "customer_name": "Sheikh Imran",
            "address": "Vanga",
            "truck_fare": 1.00,
            "remarks": ""
        }
    ]

    resolved = resolve_ditto_values(entries)
    # Row 2 customer_name was None and MUST remain None (not overwritten with R.M Politech)
    assert resolved[1]["customer_name"] is None
    # Row 2 address was '-' (nil) and MUST remain '-' (not overwritten with Shibrampur)
    assert resolved[1]["address"] == "-"
    # Row 3 must be Sheikh Imran
    assert resolved[2]["customer_name"] == "Sheikh Imran"


def test_parse_memo_date_formats():
    from datetime import date
    from app.services.ocr import parse_memo_date

    # DD/MM/YY (standard Bangladeshi handwritten memo format)
    assert parse_memo_date("20/08/26") == date(2026, 8, 20)
    assert parse_memo_date("19/08/26") == date(2026, 8, 19)

    # DD/MM/YYYY
    assert parse_memo_date("20/08/2026") == date(2026, 8, 20)
    assert parse_memo_date("20-08-2026") == date(2026, 8, 20)

    # ISO YYYY-MM-DD
    assert parse_memo_date("2026-08-20") == date(2026, 8, 20)

    # Bengali digits
    assert parse_memo_date("২০/০৮/২৬") == date(2026, 8, 20)

    # Header label prefix
    assert parse_memo_date("তারিখ : 20/08/26") == date(2026, 8, 20)

    # Defaults to today when missing or invalid
    assert parse_memo_date(None) == date.today()
    assert parse_memo_date("") == date.today()
    assert parse_memo_date("invalid-date") == date.today()


def test_format_ddmmyy():
    from datetime import date, datetime
    from app.services.ocr import format_ddmmyy

    assert format_ddmmyy(date(2026, 8, 20)) == "20/08/26"
    assert format_ddmmyy(datetime(2026, 8, 20, 14, 30)) == "20/08/26"
    assert format_ddmmyy("2026-08-20") == "20/08/26"
    assert format_ddmmyy("20/08/26") == "20/08/26"
    assert format_ddmmyy("২০/০৮/২৬") == "20/08/26"
    assert format_ddmmyy("") == ""
    assert format_ddmmyy(None) == ""


def test_sanitize_and_reconcile_entries():
    from app.services.ocr import sanitize_and_reconcile_entries

    entries = [
        {
            "serial_no": 1,
            "customer_name": "Kazim Monzil",
            "address": "Faridpur",
            "ledger_page": "m",
            "vehicle_no": "11-0313",
            "challan_no": "30626.0",
            "brick_type": "1st Class",
            "quantity": 3000,
            "rate_with_fare": 12.00,
            "rate_without_fare": 11.00,
            "truck_fare": 1.00,
            "loading_unloading": 750,  # Lump-sum truck fee
            "sales_commission": 20,    # Written as 20 paisa
            "total_amount": 0,         # Missing total
        },
        {
            "serial_no": 2,
            "customer_name": "Akij Mills",
            "address": "Mills",
            "ledger_page": "won",      # own variant
            "vehicle_no": "Votvoti",
            "challan_no": "30627",
            "brick_type": "Picket",
            "quantity": 2000,
            "rate_with_fare": 0,       # Missing rate_with_fare
            "rate_without_fare": 11.50,
            "truck_fare": 0,
            "loading_unloading": 0.25,
            "sales_commission": 0.50,
            "total_amount": 0,
        },
        {
            "serial_no": 3,
            "customer_name": "Sheikh Imran",
            "address": "Vanga",
            "ledger_page": "r",        # R variant
            "vehicle_no": "4063",
            "challan_no": 30628,
            "brick_type": "1st Class",
            "quantity": 4000,
            "rate_with_fare": 12.50,
            "rate_without_fare": 11.00,
            "truck_fare": 1.50,
            "loading_unloading": 0.25,
            "sales_commission": 0.20,
            "total_amount": 10000,     # Obvious miscalculation (4000 * 12.50 = 50000)
        }
    ]

    reconciled = sanitize_and_reconcile_entries(entries)

    # Row 1 checks
    assert reconciled[0]["ledger_page"] == "M"
    assert reconciled[0]["challan_no"] == "30626"
    assert reconciled[0]["loading_unloading"] == 0.25  # 750 / 3000
    assert reconciled[0]["sales_commission"] == 0.20   # 20 / 100
    assert reconciled[0]["total_amount"] == 36000      # 3000 * 12.00

    # Row 2 checks
    assert reconciled[1]["ledger_page"] == "own"
    assert reconciled[1]["rate_with_fare"] == 12.25    # 11.50 + 0 + 0.25 + 0.50
    assert reconciled[1]["total_amount"] == 24500      # 2000 * 12.25

    # Row 3 checks
    assert reconciled[2]["ledger_page"] == "R"
    assert reconciled[2]["challan_no"] == "30628"
    assert reconciled[2]["total_amount"] == 50000      # 4000 * 12.50


def test_rm_customer_name_normalization():
    # Verify that handwriting mistakenly parsed as "Rim" or "RM" is normalized to "R.M"
    entries = [
        {"customer_name": "Rim Politech"},
        {"customer_name": "rim green flare"},
        {"customer_name": "RM Politech"},
        {"customer_name": "Rim"},
        {"customer_name": "RM"},
        {"customer_name": "Sheikh Imran"}
    ]
    reconciled = sanitize_and_reconcile_entries(entries)
    assert reconciled[0]["customer_name"] == "R.M Politech"
    assert reconciled[1]["customer_name"] == "R.M green flare"
    assert reconciled[2]["customer_name"] == "R.M Politech"
    assert reconciled[3]["customer_name"] == "R.M"
    assert reconciled[4]["customer_name"] == "R.M"
    assert reconciled[5]["customer_name"] == "Sheikh Imran"


def test_bidirectional_math_reconciliation():
    # Scenario 1: Qty misread as 4500, but Total is 61500 and Rate is 12.30
    # 61500 / 12.30 = 5000 exactly -> self-heals quantity to 5000!
    # Lump sum truck fare 9000 -> 9000 / 5000 = 1.80 per brick
    entries = [
        {
            "customer_name": "Akij Jute Mills",
            "quantity": 4500,
            "rate_with_fare": 12.30,
            "rate_without_fare": 10.50,
            "truck_fare": 9000,
            "total_amount": 61500,
            "brick_type": "1st"
        },
        # Scenario 2: Rate misread as 12.60, but Total is 58500 and Qty is 5000
        # 58500 / 5000 = 11.70 -> self-heals rate_with_fare to 11.70!
        # Column shift: .20 placed in loading_unloading instead of commission -> self-heals!
        {
            "customer_name": "R.M Green Flare",
            "quantity": 5000,
            "rate_with_fare": 12.60,
            "rate_without_fare": 10.50,
            "truck_fare": 5000,
            "loading_unloading": 0.20,
            "sales_commission": 0,
            "total_amount": 58500,
            "brick_type": "pie"
        }
    ]

    reconciled = sanitize_and_reconcile_entries(entries)

    # Row 1 (Akij Jute Mills) checks
    assert reconciled[0]["quantity"] == 5000
    assert reconciled[0]["rate_with_fare"] == 12.30
    assert reconciled[0]["total_amount"] == 61500
    assert reconciled[0]["truck_fare"] == 1.80
    assert reconciled[0]["rate_without_fare"] == 10.50
    assert reconciled[0]["brick_type"] == "1st Class"
    assert reconciled[0]["unit"] == "PIS"

    # Row 2 (R.M Green Flare) checks
    assert reconciled[1]["quantity"] == 5000
    assert reconciled[1]["rate_with_fare"] == 11.70
    assert reconciled[1]["total_amount"] == 58500
    assert reconciled[1]["truck_fare"] == 1.00
    assert reconciled[1]["sales_commission"] == 0.20
    assert reconciled[1]["loading_unloading"] == 0
    assert reconciled[1]["rate_without_fare"] == 10.50
    assert reconciled[1]["brick_type"] == "Picket"
    assert reconciled[1]["unit"] == "PIS"


def test_long_distance_truck_fare_and_address_normalization():
    entries = [
        # Long-distance Dhaka trip (rate_with 14.80, rate_without 10.80 -> truck_fare 4.00)
        {
            "serial_no": 6,
            "customer_name": "Dr. Parvez Sazzat",
            "address": "Boshundhara",
            "quantity": 4500,
            "rate_with_fare": 14.80,
            "rate_without_fare": 10.80,
            "truck_fare": 1.00,  # Misread default
            "total_amount": 66600
        },
        # Rahim CFT: total 29750 misread from 24750 (450 @ 55), ledger 20
        {
            "serial_no": 9,
            "customer_name": "Rahim",
            "address": "Nayanhat",
            "ledger_page": "20",
            "brick_type": "adhla",
            "quantity": 450,
            "rate_with_fare": 55,
            "rate_without_fare": 55,
            "truck_fare": 0,
            "total_amount": 29750
        },
        # Addresses: Tolshiri -> Jolshiri, Payerbazar -> Royenbazar, Kiligram -> Khilgaon
        {
            "serial_no": 14,
            "customer_name": "M.R.A",
            "address": "Tolshiri",
            "quantity": 4500,
            "rate_with_fare": 15.00,
            "rate_without_fare": 11.00,
            "truck_fare": 1.00,
            "total_amount": 67500
        },
        {
            "serial_no": 16,
            "customer_name": "unimass/seraj",
            "address": "Payerbazar",
            "quantity": 4500,
            "rate_with_fare": 16.00,
            "rate_without_fare": 12.00,
            "truck_fare": 1.00,
            "total_amount": 72000
        },
        {
            "serial_no": 17,
            "customer_name": "unimass/mannan co",
            "address": "Kiligram",
            "quantity": 4500,
            "rate_with_fare": 16.00,
            "rate_without_fare": 12.00,
            "truck_fare": 1.00,
            "total_amount": 72000
        }
    ]

    reconciled = sanitize_and_reconcile_entries(entries)

    # Row 6 checks
    assert reconciled[0]["truck_fare"] == 4.00
    assert reconciled[0]["rate_without_fare"] == 10.80

    # Row 9 checks
    assert reconciled[1]["total_amount"] == 24750
    assert reconciled[1]["rate_with_fare"] == 55
    assert reconciled[1]["ledger_page"] == "20"
    assert reconciled[1]["brick_type"] == "Adhla"
    assert reconciled[1]["unit"] == "CFT"

    # Row 14 checks
    assert reconciled[2]["address"] == "Jolshiri"
    assert reconciled[2]["truck_fare"] == 4.00

    # Row 16 checks
    assert reconciled[3]["customer_name"] == "Unimass / Seraj"
    assert reconciled[3]["address"] == "Royenbazar"
    assert reconciled[3]["truck_fare"] == 4.00

    # Row 17 checks
    assert reconciled[4]["customer_name"] == "Unimass / Mannan & Co"
    assert reconciled[4]["address"] == "Khilgaon"
    assert reconciled[4]["truck_fare"] == 4.00




