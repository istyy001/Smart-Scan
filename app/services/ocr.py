import base64
import json
import io
import re
from datetime import date, datetime
from pathlib import Path
import httpx
from typing import Union
from PIL import Image, ImageOps

from app.config import settings


OCR_PROMPT = """You are an expert data extraction assistant for H. Auto Bricks Limited, an automated brick manufacturing plant in Bangladesh.

This image is a handwritten daily sales memo table. Extract ONLY rows with actual handwritten sales entries into structured JSON.

The memo columns printed in Bengali from left to right and their exact field mappings:
Column 1: ক্র: নং (serial number) -> serial_no (integer)
Column 2: নাম (customer / buyer name) -> customer_name (string)
Column 3: ঠিকানা (destination / address) -> address (string)
Column 4: লেজার পাতা (ledger page, e.g. "M", "own", "uom", "won", or page number) -> ledger_page (string)
Column 5: গাড়ির নম্বর (vehicle / truck number, e.g. "11-0313", "18-8341", "22-6246") -> vehicle_no (string)
Column 6: গেট পাস নম্বর (challan / gate pass number, e.g. "30626", "30630", "30631") -> challan_no (string)
Column 7: ইটের ধরন (brick type) -> brick_type (one of: "1st Class", "Picket", "2nd Class", "Adhla", "Macadam", "Siptin", "Rabish")
Column 8: ইটের পরিমাণ (brick quantity) -> quantity (number, e.g. 3000, 5000, 4500, 450)
Column 9: ইট প্রতি দাম (gross rate with fare / total rate per brick) -> rate_with_fare (number, e.g. 12.00, 12.30, 11.70, 12.60, 14.80, 11.80, 55, 15.00)
Column 10: ইট প্রতি দাম (net rate without fare / base brick rate) -> rate_without_fare (number, e.g. 11.00, 10.50, 10.70, 10.80, 55, 9.40)
Column 11: ট্রাক ভাড়া/ইট (truck fare: if total fare e.g. 3000, 9000, 18000 is written, calculate fare per brick = total fare / quantity, or rate_with_fare - rate_without_fare; otherwise rate per brick) -> truck_fare (number, e.g. 1.00, 0.75, 4.00, or 0)
Column 12: লোড, আনলোড/ইট (loading & unloading charge per brick) -> loading_unloading (number, e.g. 0.25, or 0 if blank/dash)
Column 13: কমিশন/হার (sales commission rate per brick) -> sales_commission (number, e.g. 0.20, 0.50, or 0 if blank/dash)
Column 14: মোট দাম (total amount in BDT) -> total_amount (number, e.g. 36000, 61500, 58500, 37800, 66600, 35400, 24750, 67500)
Column 15: নগদ/বাকি/অগ্রিম (payment method column) -> payment_type (one of: "CASH", "ADVANCE", "DUE", "CHEQUE")
    - "নগদ" or "cash" or paid amount -> "CASH"
    - "অগ্রিম" or "advance" -> "ADVANCE"
    - "বাকি" or blank or due -> "DUE"
    - "চেক" or "cheque" or "check" -> "CHEQUE"
Signature / notations column (e.g. "K-1" or "কে-১") -> remarks (string)

CRITICAL COLUMN ALIGNMENT:
- Column 2 is ALWAYS the Customer Name (নাম).
- Column 3 is ALWAYS the Address (ঠিকানা).
- Column 4 is ALWAYS the Ledger Page (লেজার পাতা, often written as "M"). Do NOT put "M" into address!
- Column 5 is ALWAYS the Vehicle Number (গাড়ির নম্বর, e.g. "11-0313").
- Column 6 is ALWAYS the Gate Pass / Challan Number (গেট পাস নম্বর, e.g. "30626").
- Column 7 is ALWAYS the Brick Type (ইটের ধরন).

CRITICAL EMPTY ROWS RULE:
- The printed paper form has 20 blank numbered rows printed.
- ONLY extract rows that actually have handwriting on them.
- If rows at the bottom (e.g. rows 18, 19, 20) are empty/blank with NO handwriting, DO NOT EXTRACT THEM.
- DO NOT invent, hallucinate, or repeat previous rows into blank table lines.
- DO NOT generate fake sequential challan numbers.

CRITICAL READ ACTUAL NUMBERS:
- Carefully transcribe the actual handwritten numbers for quantity, rates, and amounts from each row.
- DO NOT copy the same rates or quantities across all rows.
- Each row has distinct, unique values written by the clerk.

CRITICAL RULES:
- "K-1" / "K1" / "কে-১" IS NOT A PAYMENT TYPE. It is an operational kiln notation (Kiln-1). Put "K-1" into `remarks`.
- Formula consistency:
    Gross Rate (`rate_with_fare`) = Base Rate (`rate_without_fare`) + `truck_fare` + `loading_unloading` + `sales_commission`
    `total_amount` = `quantity` × `rate_with_fare`
- Look for dispatch point. Default to "FACTORY" unless "Head Office" is indicated.

CRITICAL DATE EXTRACTION (তারিখ):
- First inspect the upper-right header area for the printed Bengali label "তারিখ :" (Date).
- Handwritten dates next to "তারিখ :" follow Bangladeshi DD/MM/YY or DD/MM/YYYY format (Day/Month/Year).
  * Example: "20/08/26" -> Day 20, Month 08, Year 2026.
  * Example: "19/08/26" -> Day 19, Month 08, Year 2026.
- Two-digit years like "26" represent 2026, "25" represent 2025, "24" represent 2024. Do NOT hallucinate past years like 2023.
- If Bengali numerals are written (e.g. "২০/০৮/২৬"), convert them to standard numbers ("20/08/26").
- Output the date in "DD/MM/YY" format (e.g. "20/08/26") or "YYYY-MM-DD".
- If no date is written next to "তারিখ" or if it is unreadable, output null.

For brick_type, determine the unit:
- 1st Class, Picket, 2nd Class = unit "PIS" (pieces)
- Macadam, Siptin, Rabish, Adhla = unit "CFT" (cubic feet)

If abbreviations are used:
- "1st" = 1st Class, "2nd" = 2nd Class, "adhla" / "আধলা" = Adhla, "pic" / "pie" / "পিস" = PIS (Picket).

CRITICAL DITTO / "||" SAME AS UPPER CELL RULE:
- In handwritten Bengali sales memos, clerks use "||", '"', ",,", or "//" to mean "SAME AS UPPER CELL" (ditto mark).
- When you see an explicit ditto mark ("||", '"', ",,", "//") in ANY column:
  Copy and output the exact value from the cell directly above it in that column.
  NEVER return literal "||" or ditto marks in the output JSON.
- A dash ("-") or empty cell means Nil / None / Blank (e.g. no truck fare or no commission). A DASH IS NOT A DITTO MARK. Do NOT copy the upper cell on dashes.
- Almost every row has a DIFFERENT customer name (e.g., Kazim Monzil, Akij Jute Mills, Rim Green Flare, Sheikh Imran, Rim Politech, Dr. Parvez Sazzat, Professon Babul, Rahim, Morshed, Ab. Mannan, M.R.A, Unimass). NEVER blindly repeat customer names across rows unless an explicit ditto mark is written in that customer cell.

Return ONLY valid JSON in this exact structure (no markdown, no code fences, no explanations):
{
    "date": "DD/MM/YY",
    "entries": [
        {
            "serial_no": 1,
            "customer_name": "Kazim Monzil",
            "address": "Faridpur",
            "ledger_page": "M",
            "vehicle_no": "11-0313",
            "challan_no": "30626",
            "brick_type": "1st Class",
            "quantity": 3000,
            "unit": "PIS",
            "rate_with_fare": 12.00,
            "rate_without_fare": 11.00,
            "truck_fare": 1.00,
            "loading_unloading": 0,
            "sales_commission": 0,
            "total_amount": 36000,
            "dispatch_point": "FACTORY",
            "payment_type": "CASH",
            "remarks": ""
        }
    ]
}"""


def optimize_image_for_ocr(image_input: Union[str, bytes, io.BytesIO], rotation: int = 0, max_dimension: int = 2048) -> tuple[str, str]:
    """
    Compress & normalize image before sending to OpenRouter Vision API.
    Supports in-memory bytes, BytesIO, or filesystem path (str).
    - Resolves EXIF auto-rotation (ensuring handwritten memos aren't rotated sideways).
    - Applies explicit manual rotation angle (90, 180, 270 clockwise) if provided.
    - Downscales large camera photos (e.g. 12MP/4K) to max 2048px on the longest side.
    - Re-encodes to high-quality JPEG (quality=85).
    - Reduces payload transfer size by up to 80-90%, cutting network transit time significantly.
    Returns (base64_data_string, mime_type).
    """
    if isinstance(image_input, bytes):
        stream = io.BytesIO(image_input)
    elif isinstance(image_input, io.BytesIO):
        stream = image_input
    else:
        stream = str(image_input)

    try:
        with Image.open(stream) as img:
            # Auto-rotate based on EXIF tag
            transposed = ImageOps.exif_transpose(img)
            img = transposed if transposed is not None else img

            # Apply explicit rotation (clockwise degrees) if requested
            if rotation in (90, 180, 270):
                img = img.rotate(-rotation, expand=True)

            # Ensure proper color mode
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")

            # Scale down if exceeds max dimension
            w, h = img.size
            if max(w, h) > max_dimension:
                scale = max_dimension / max(w, h)
                new_w = max(1, int(w * scale))
                new_h = max(1, int(h * scale))
                img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=85, optimize=True)
            compressed_bytes = buffer.getvalue()
            return base64.b64encode(compressed_bytes).decode("utf-8"), "image/jpeg"
    except Exception:
        if isinstance(image_input, bytes):
            return base64.b64encode(image_input).decode("utf-8"), "image/jpeg"
        # Fallback to direct raw bytes if Pillow cannot process
        image_bytes = Path(image_input).read_bytes()
        ext = Path(image_input).suffix.lower()
        mime_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
        return base64.b64encode(image_bytes).decode("utf-8"), mime_map.get(ext, "image/jpeg")


async def extract_memo_data(image_input: Union[str, bytes, io.BytesIO], rotation: int = 0, known_customers: list = None) -> dict:
    """
    Send a memo image to OpenRouter API for OCR extraction.
    Accepts in-memory bytes or image path.
    Returns structured JSON with date and entries.
    If known_customers is provided, injects known customer directory for phonetic/spelling alignment.
    """
    base64_image, mime_type = optimize_image_for_ocr(image_input, rotation=rotation)


    prompt_text = OCR_PROMPT
    if known_customers and len(known_customers) > 0:
        clean_list = [c for c in known_customers if c and c.strip()]
        if clean_list:
            formatted_list = ", ".join(sorted(clean_list[:150]))
            prompt_text += f"""

KNOWN MASTER CUSTOMER DIRECTORY:
The following are verified master customer names from the plant's active database:
[{formatted_list}]

CUSTOMER MATCHING & NORMALIZATION INSTRUCTIONS:
- When transcribing the customer name (ক্রেতার নাম), carefully compare the handwritten text against the Known Master Customer Directory.
- If the handwritten name is a phonetic match, slight spelling variant, abbreviation, or visually close to a name in this directory (e.g., "Boromolla-12" for "Boromola-12", "Ralim" for "Rahim", "C.R. E.E." for "C.K. E.E."), normalize the extracted customer_name to the EXACT master spelling from the directory.
- Only output an unlisted customer name if it clearly represents a genuinely new or distinct party.
"""

    # Build the API request
    headers = {
        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": settings.APP_URL,
        "X-Title": "SetuSync",
    }

    payload = {
        "model": settings.OPENROUTER_MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{base64_image}"
                        }
                    }
                ]
            }
        ],

        "max_tokens": 4096,
        "temperature": 0.1,
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{settings.OPENROUTER_BASE_URL}/chat/completions",
            headers=headers,
            json=payload,
        )
        response.raise_for_status()

    result = response.json()
    content = result["choices"][0]["message"]["content"]

    # Parse the JSON from the response (handle markdown code blocks)
    content = content.strip()
    if content.startswith("```"):
        # Remove markdown code fence
        lines = content.split("\n")
        # Remove first line (```json) and last line (```)
        content = "\n".join(lines[1:-1])

    data = json.loads(content)
    if "entries" in data and isinstance(data["entries"], list):
        data["entries"] = resolve_ditto_values(data["entries"])
    if "date" in data:
        parsed_d = parse_memo_date(data["date"])
    else:
        parsed_d = date.today()
    data["date"] = parsed_d.strftime("%d/%m/%y")
    data["date_iso"] = parsed_d.isoformat()
    return data


BENGALI_DIGITS = {
    '০': '0', '১': '1', '২': '2', '৩': '3', '৪': '4',
    '৫': '5', '৬': '6', '৭': '7', '৮': '8', '৯': '9'
}


def format_ddmmyy(raw_date: Union[str, date, datetime, None]) -> str:
    """
    Format any date, datetime, or raw date string into standard dd/mm/yy format (e.g. '20/08/26').
    """
    if not raw_date:
        return ""
    if isinstance(raw_date, datetime):
        return raw_date.strftime("%d/%m/%y")
    if isinstance(raw_date, date):
        return raw_date.strftime("%d/%m/%y")
    d = parse_memo_date(raw_date)
    return d.strftime("%d/%m/%y")


def parse_memo_date(raw_date: Union[str, date, datetime, None]) -> date:
    """
    Parse the memo date extracted from the handwritten 'তারিখ' header.
    Supports:
    - ISO 'YYYY-MM-DD'
    - Bangladeshi handwritten 'DD/MM/YY' or 'DD/MM/YYYY' (e.g. '20/08/26' -> 2026-08-20)
    - Separators like '/', '-', '.'
    - Bengali numerals ('২০/০৮/২৬')
    - Two-digit year expansion (e.g. 26 -> 2026)
    - If unreadable, missing, or invalid, defaults strictly to date.today().
    """
    if isinstance(raw_date, datetime):
        return raw_date.date()
    if isinstance(raw_date, date):
        return raw_date
    if not raw_date or not str(raw_date).strip():
        return date.today()

    s = str(raw_date).strip()
    for b_char, e_char in BENGALI_DIGITS.items():
        s = s.replace(b_char, e_char)

    # Check ISO format YYYY-MM-DD
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        pass

    # Regex search for DD/MM/YY or DD/MM/YYYY or DD-MM-YY or DD-MM-YYYY
    # Example: 20/08/26 or 19/08/26 or 20-08-2026
    m = re.search(r'(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})', s)
    if m:
        day, month, yr = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if yr < 100:
            yr = 2000 + yr
        try:
            return date(yr, month, day)
        except ValueError:
            pass

    # Regex search for YYYY/MM/DD or YYYY-MM-DD
    m2 = re.search(r'(\d{4})[\/\-\.](\d{1,2})[\/\-\.](\d{1,2})', s)
    if m2:
        yr, month, day = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
        try:
            return date(yr, month, day)
        except ValueError:
            pass

    return date.today()


DITTO_TOKENS = {"||", '"', '""', "”", "“", "''", ",,", "//", "do", "ditto", "do."}


def resolve_ditto_values(entries: list) -> list:
    """
    Resolves '||' or explicit ditto marks across all entries by inheriting the value
    from the row directly above it in the same column.
    Dashes, pipes, blanks, or nulls are NEVER treated as ditto marks.
    """
    if not entries or len(entries) < 2:
        return entries

    fields_to_check = [
        "customer_name", "address", "ledger_page", "vehicle_no", "challan_no",
        "brick_type", "unit", "rate_with_fare", "rate_without_fare",
        "truck_fare", "loading_unloading", "sales_commission",
        "payment_type", "dispatch_point", "remarks"
    ]

    for i in range(1, len(entries)):
        prev = entries[i - 1]
        curr = entries[i]

        for field in fields_to_check:
            val = curr.get(field)
            is_ditto = False
            if isinstance(val, str):
                cleaned = val.strip()
                if cleaned in DITTO_TOKENS:
                    is_ditto = True

            if is_ditto and prev.get(field) is not None:
                curr[field] = prev[field]

        # If rates or quantity were set, recalculate total_amount if missing or zero
        try:
            qty = float(curr.get("quantity") or 0)
            rate_with = float(curr.get("rate_with_fare") or 0)
            rate_without = float(curr.get("rate_without_fare") or 0)
            tot = float(curr.get("total_amount") or 0)
            if tot == 0 and qty > 0:
                effective_rate = rate_with if rate_with > 0 else rate_without
                if effective_rate > 0:
                    curr["total_amount"] = round(qty * effective_rate)
        except (ValueError, TypeError):
            pass

    return entries
