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

TABLE COLUMNS (from left to right printed in Bengali) AND CELL DATA DOMAIN SPECIFICATIONS:

Column 1: ক্র: নং (serial number) -> serial_no (integer: 1, 2, 3...)
- Numbered rows sequentially starting from 1.

Column 2: নাম (customer / buyer name) -> customer_name (string)
- Returning buyers, contractors, and local merchants (e.g. Kazim Monzil, Akij Jute Mills, R.M Green Flare, Sheikh Imran, R.M Politech, Dr. Parvez Sazzat, Professor Babul, Rahim, Morshed, Ab. Mannan, M.R.A, Unimass, Boromolla-12, Desco).
- CRITICAL NAME RULE: Handwriting that visually looks like "Rim" is ALWAYS "R.M" (e.g. "R.M Politech", "R.M Green Flare" / "R.M Green Flexe"). There is NO party named "Rim" -- always output "R.M".
- New customer names are rare. Almost every row has a DIFFERENT customer name unless an explicit ditto mark ("||") is written.
- CRITICAL CASH SALE CUSTOMER RULE: If payment is cash (নগদ / CASH in Column 15), set customer_name to "Cash Sale (Factory)". Remarks must remain as it is. If payment is advance (অগ্রিম) or due (বাকি), extract the customer name normally.

Column 3: ঠিকানা (destination / address) -> address (string)
- Almost all addresses are common regional towns, hubs, and brick delivery points in Faridpur and nearby districts:
  * Faridpur (ফরিদপুর), Bhanga / Vanga (ভাঙ্গা), Mukshedpur / Maksudpur (মুকসুদপুর), Magura (মাগুরা), Kashiani (কাশিয়ানী), Shibganj (শিবগঞ্জ), Nayanhat (নয়নহাট), Shibchar / Shibrampur (শিবচর / শিবরামপুর), Madaripur (মাদারীপুর), Boalmari (বোয়ালমারী), Nagarkanda (নগরকান্দা), Gopalganj (গোপালগঞ্জ), Mills / Akij Mills (মিলস), Sadar (সদর).
- Unfamiliar/new addresses are rare. Normalize close spelling variants (e.g. "Fardipur" -> "Faridpur", "Vanga" -> "Bhanga").

Column 4: লেজার পাতা (ledger page) -> ledger_page (string)
- CRITICAL: Column 4 is ALWAYS the Ledger Page. Never put ledger codes into address!
- Expected values are almost exclusively:
  * "M" or "m" (Truck fare payable to Abdul Mannan)
  * "R" or "r" (Truck fare payable to Md. Rajib)
  * "own" / "won" / "uom" / "নিজ" (Self / buyer or plant's own vehicle - no third-party trucker)
  * Numeric ledger folio page like "20", "12", "45". If a number like "20" is written, output "20" -- DO NOT convert numbers to "M"!

Column 5: গাড়ির নম্বর (vehicle / truck number) -> vehicle_no (string)
- Follows standard Bangladeshi transport vehicle patterns:
  * 4-digit number or plate code: e.g. "11-0313", "11-0398", "18-8341", "22-6246", "1039", "9290", "4063", "4069", "1028", "1013", "8078"
  * Local shallow-engine trucks or trollies: "Votvoti" / "ভটভটি" / "V", "Tractor" / "ট্রাক্টর", "Karigari", "Own".

Column 6: গেট পাস নম্বর (challan / gate pass number) -> challan_no (string)
- IMPORTANT SEQUENTIAL RULE: Gate passes are issued from a sequential paper booklet!
- They are almost always SERIAL-WISE / SEQUENTIAL (e.g. 30626, 30627, 30628, 30629, 30630, 30631...).
- Use the sequential progression of the page to disambiguate unclear digits (e.g. if previous row is 30628 and the next is 30630, this row is 30629).

Column 7: ইটের ধরন (brick type) -> brick_type (string)
- One of: "1st Class", "Picket", "2nd Class", "Adhla", "Macadam", "Siptin", "Rabish".
- STRICT HANDWRITING RULES FOR BRICK TYPE:
  * "1st" or "১ম" (tall vertical ascender with 'st') -> "1st Class" (NEVER classify "1st" as Picket or 2nd Class!).
  * "pie" or "pic" or "পিকেট" -> "Picket" (NEVER classify "pie"/"pic" as 2nd Class or 1st Class!).
  * "adhla" or "adla" or "আধলা" -> "Adhla".
  * "2nd" or "২য়" -> "2nd Class". (Note: 2nd Class is very rare in this plant!).
- Unit: "PIS" for 1st Class, Picket, 2nd Class; "CFT" for Macadam, Siptin, Rabish, Adhla.

Column 8: ইটের পরিমাণ (brick quantity) -> quantity (number)
- Typically 1000, 1500, 2000, 2500, 3000, 4000, 4500, 5000 (or smaller for CFT e.g. 300, 450).

Column 9: ইট প্রতি দাম (gross rate with fare / total rate per brick or CFT) -> rate_with_fare (number)
- Standard bricks (1st, Picket, 2nd): Typically 10.50 to 16.50 (e.g. 11.30, 11.40, 11.50, 11.70, 12.00, 12.30, 12.60, 12.70, 14.80, 15.00, 16.00).
- CFT products (Adhla, Siptin, Macadam, Rabish): Measured per CFT, rates typically 50.00 to 85.00 BDT/CFT (e.g. 50, 54, 55, 59, 85).
- Relationship: rate_with_fare = rate_without_fare + (truck_fare + loading_unloading)/quantity + sales_commission.

Column 10: ইট প্রতি দাম (net base rate without fare) -> rate_without_fare (number)
- Standard bricks: Typically 8.00 to 12.50 (e.g. 8.00, 8.60, 8.84, 9.40, 9.60, 9.80, 10.10, 10.50, 10.70, 10.80, 11.00, 11.50, 12.00).
- CFT products: Typically 50.00 to 85.00 BDT/CFT.

Column 11: ট্রাক ভাড়া/ইট (truck fare) -> truck_fare (number)
- The clerk often writes the TOTAL truck fare in BDT (e.g. 1350, 2250, 3000, 3855, 4000, 5000, 9000, 18000) or per-brick fare (e.g. 0.75, 1.00, 1.50, 1.80, 4.00), or 0 if own vehicle / dash.
- IMPORTANT: Long distance deliveries to Dhaka/Boshundhara/Jolshiri/Khilgaon have 18000 in Column 11 (4.00 Tk/brick). Do not default them to 1.00!
- You may output the rate per brick (total truck fare / quantity) or the total fare written; our backend auto-handles both.

Column 12: লোড, আনলোড/ইট (loading & unloading charge) -> loading_unloading (number)
- Typically written as lump-sum truck loading (e.g. 750, 945) or per-brick rate (0.20, 0.25, 0.315), or 0 if blank/dash.

Column 13: কমিশন/হার (sales commission rate per brick) -> sales_commission (number)
- When present, written with a leading dot: e.g. .10, .20, .50 (representing 0.10, 0.20, 0.50 BDT/brick).
- Output as fractional number (e.g. 0.20, 0.50) or 0 if blank/dash.

CRITICAL DISAMBIGUATION FOR COLUMNS 11, 12, AND 13:
- Column 11 is Truck Fare.
- Column 12 is Loading/Unloading.
- Column 13 is Sales Commission.
- CAUTION: Do NOT shift commission into loading! When ".20" or ".10" is written under কমিশন/হার (Col 13), it is sales_commission, NOT loading_unloading.

Column 14: মোট দাম (total amount in BDT) -> total_amount (number)
- Must equal quantity * rate_with_fare (e.g. 3000 * 12.00 = 36000, 5000 * 12.30 = 61500, 5000 * 11.70 = 58500, 450 * 55 = 24750).

Column 15: নগদ/বাকি/অগ্রিম (payment type) -> payment_type (string)
- "নগদ" / cash / paid amount -> "CASH"
- "অগ্রিম" / advance -> "ADVANCE"
- "বাকি" / blank / due -> "DUE"
- "চেক" / cheque -> "CHEQUE"
- IMPORTANT CASH RULE: If payment_type is CASH ("নগদ"), customer_name MUST be set to "Cash Sale (Factory)". Remarks remain as they are. If payment_type is ADVANCE or DUE, retain the customer name as written.

Remarks / Notation -> remarks (string)
- Note: "K-1" / "কে-১" (Kiln-1) is an operational notation, NOT a payment type. Put it into remarks.
- Remarks must remain intact as written on the memo.

CRITICAL COLUMN ALIGNMENT (NEVER SHIFT COLUMNS):
- Column 2 is ALWAYS Customer Name (নাম).
- Column 3 is ALWAYS Destination Address (ঠিকানা).
- Column 4 is ALWAYS Ledger Page (লেজার পাতা, "M", "R", "own", "won", or numeric page like "20").
  * CAUTION: Column 4 is FREQUENTLY COMPLETELY EMPTY/BLANK for cash sales, local deliveries, or CFT sales (Adhla/Siptin/Macadam).
  * If Column 4 is empty, output "" or null for ledger_page. DO NOT shift Column 5 (vehicle) into Column 4!
- Column 5 is ALWAYS Vehicle Number (গাড়ির নম্বর).
  * Transport vehicles like "Votvoti", "ভটভটি", "Van", "ভ্যান", "Tractor", "ট্রাক্টর" ALWAYS belong to Column 5 (গাড়ির নম্বর)! They are NEVER ledger pages.
  * License plates with hyphens (e.g. "18-8078", "11-0313", "15-5358", "22-6246", "11-0290") ALWAYS belong to Column 5 (গাড়ির নম্বর)!
- Column 6 is ALWAYS Gate Pass / Challan Number (গেট পাস নম্বর).
  * ALWAYS 5-digit sequential integers (e.g. 30612, 30613, ..., 30663, 30664). They increment sequentially by +1 per row across the daily memo!
  * Gate passes NEVER belong to vehicle_no!
- Column 7 is ALWAYS Brick Type (ইটের ধরন).
- Column 8 is ALWAYS Quantity (ইটের পরিমাণ).
  * Quantities like 186, 192, 201, 203, 450, 3000, 5000 ALWAYS belong to Column 8 (পরিমাণ), NEVER to gate pass!

CRITICAL EMPTY ROWS VS DITTO ROWS RULE:
- The printed paper form has 20 blank numbered rows printed.
- Stop extracting ONLY when rows are completely blank with no handwriting.
- If a row has ditto marks ("//", "||", '"') in the customer or vehicle columns, but has handwritten numbers in Gate Pass, Quantity, Rate, and Total (e.g. row 14 with ditto marks, gate pass 30656, 186 adla, 55 tk, 10340 cash), IT IS AN ACTIVE ROW AND MUST BE EXTRACTED! DO NOT STOP EARLY BEFORE SUCH ROWS!
- Expand all ditto marks using the exact value from the cell directly above.
- DO NOT invent, hallucinate, or repeat previous rows into blank table lines.
- DO NOT generate fake sequential challan numbers for blank rows.

CRITICAL DITTO / "||" SAME AS UPPER CELL RULE:
- In handwritten Bengali sales memos, clerks use "||", '"', ",,", or "//" to mean "SAME AS UPPER CELL" (ditto mark).
- When you see an explicit ditto mark ("||", '"', ",,", "//") in ANY column:
  Copy and output the exact value from the cell directly above it in that column.
  NEVER return literal "||" or ditto marks in the output JSON.
- A dash ("-") or empty cell means Nil / None / Blank (e.g. no truck fare or no commission). A DASH IS NOT A DITTO MARK. Do NOT copy the upper cell on dashes.
- Almost every row has a DIFFERENT customer name. NEVER blindly repeat customer names across rows unless an explicit ditto mark is written in that customer cell.

CRITICAL DATE EXTRACTION (তারিখ):
- First inspect the upper-right header area for the printed Bengali label "তারিখ :" (Date).
- Handwritten dates next to "তারিখ :" follow Bangladeshi DD/MM/YY or DD/MM/YYYY format (Day/Month/Year).
  * Example: "20/08/26" -> Day 20, Month 08, Year 2026.
  * Example: "19/08/26" -> Day 19, Month 08, Year 2026.
- Two-digit years like "26" represent 2026, "25" represent 2025, "24" represent 2024.
- If Bengali numerals are written (e.g. "২০/০৮/২৬"), convert them to standard numbers ("20/08/26").
- Output the date in "DD/MM/YY" format (e.g. "20/08/26") or "YYYY-MM-DD".
- If no date is written next to "তারিখ" or if it is unreadable, output null.

MANDATORY PRE-OUTPUT SELF-VERIFICATION & RECHECK (Perform these checks before generating final JSON):
1. COLUMN ALIGNMENT AUDIT:
   Confirm that each cell value matches its exact column definition. Check that Column 4 (M / R / own) is NEVER placed in address, and Column 6 (challan) is NEVER placed in vehicle number.
2. MATHEMATICAL CONSISTENCY AUDIT:
   - Total Amount Check: `quantity * rate_with_fare` MUST equal `total_amount`.
     * Example: If total_amount is 61500 and rate_with_fare is 12.30, quantity MUST be 5000 (61500 / 12.30 = 5000). Never output 4500!
     * Example: If total_amount is 58500 and quantity is 5000, rate_with_fare MUST be 11.70 (58500 / 5000 = 11.70). Never output 12.60!
   - Rate Breakdown Check: `rate_without_fare + (truck_fare + loading_unloading)/quantity + sales_commission` MUST equal `rate_with_fare`.
   - If there is a calculation discrepancy, re-examine the handwritten digits of quantity, rates, and amounts to resolve the misread number.
3. DOMAIN VALUE AUDIT:
   - Is sales_commission a fractional rate (0.10, 0.20, 0.50, or 0)?
   - Is loading_unloading a per-brick rate (0.25, 0.20, 0.15, or 0)?
   - Is rate_without_fare in expected range (around 10.00, 11.50, 12.70)?
   - Is ledger_page M, R, own, or a folio number?
   - Do challan numbers progress serially across the memo?
4. DITTO MARK AUDIT:
   Confirm all ditto marks ("||", '"', ",,", "//") are fully expanded using the cell directly above.
5. BLANK ROW EXCLUSION AUDIT:
   Stop at the last row that has actual handwriting. Ignore all empty printed rows at the bottom.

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


async def extract_memo_data(
    image_input: Union[str, bytes, io.BytesIO],
    rotation: int = 0,
    known_customers: list = None,
    known_addresses: list = None,
    known_vehicles: list = None,
) -> dict:
    """
    Send a memo image to OpenRouter API for OCR extraction.
    Accepts in-memory bytes or image path.
    Returns structured JSON with date and entries.
    If known_customers is provided, injects known customer directory for phonetic/spelling alignment.
    If known_addresses is provided, injects known destination directory for location alignment.
    If known_vehicles is provided, injects known vehicle plate directory for fleet number alignment.
    """
    base64_image, mime_type = optimize_image_for_ocr(image_input, rotation=rotation)

    prompt_text = OCR_PROMPT
    if known_customers and len(known_customers) > 0:
        clean_list = [c for c in known_customers if c and c.strip()]
        if clean_list:
            formatted_list = ", ".join(sorted(list(dict.fromkeys(clean_list))[:150]))
            prompt_text += f"""

KNOWN MASTER CUSTOMER DIRECTORY:
The following are verified master customer names from the plant's active database:
[{formatted_list}]

CUSTOMER MATCHING & NORMALIZATION INSTRUCTIONS:
- When transcribing the customer name (ক্রেতার নাম), carefully compare the handwritten text against the Known Master Customer Directory.
- If the handwritten name is a phonetic match, slight spelling variant, abbreviation, or visually close to a name in this directory (e.g., "Boromolla-12" for "Boromola-12", "Ralim" for "Rahim", "C.R. E.E." for "C.K. E.E."), normalize the extracted customer_name to the EXACT master spelling from the directory.
- Only output an unlisted customer name if it clearly represents a genuinely new or distinct party.
"""

    if known_addresses and len(known_addresses) > 0:
        clean_addrs = [a for a in known_addresses if a and a.strip()]
        if clean_addrs:
            formatted_addrs = ", ".join(sorted(list(dict.fromkeys(clean_addrs))[:100]))
            prompt_text += f"""

KNOWN MASTER ADDRESS / DESTINATION DIRECTORY:
The following are verified destination delivery locations in the plant's operational region:
[{formatted_addrs}]

ADDRESS MATCHING & NORMALIZATION INSTRUCTIONS:
- Most delivery destinations are recurring regional hubs and towns.
- Compare handwritten destination text against this Known Master Address Directory and normalize close spelling variants (e.g. "Fardipur" -> "Faridpur", "Bhanga" / "Vanga", "Maksudpur" -> "Mukshedpur", "Chattagonj Road", "Jolshiri").
"""

    if known_vehicles and len(known_vehicles) > 0:
        clean_vehicles = [v for v in known_vehicles if v and str(v).strip()]
        if clean_vehicles:
            formatted_vehicles = ", ".join(sorted(list(dict.fromkeys(clean_vehicles))[:100]))
            prompt_text += f"""

KNOWN VEHICLE FLEET & TRUCK NUMBER DIRECTORY:
The following are verified truck plate numbers and transport vehicles serving this brick kiln:
[{formatted_vehicles}]

VEHICLE MATCHING INSTRUCTIONS:
- Column 5 (গাড়ির নম্বর) contains the transport vehicle number or plate code.
- Compare handwritten vehicle digits against this directory to avoid digit misreads (e.g. distinguishing 15-5358 from 15-5398, 20-4669, 16-6052, 24-6293, 22-5383, 18-8341).
- Only output an unlisted plate if the handwritten number is distinct.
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
        data["entries"] = sanitize_and_reconcile_entries(data["entries"])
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


def sanitize_and_reconcile_entries(entries: list) -> list:
    """
    Apply domain rules and mathematical self-healing across extracted sales entries:
    - Normalizes customer_name ('Rim' / 'RM' -> 'R.M')
    - Normalizes brick_type ('1st' -> '1st Class', 'pic'/'pie' -> 'Picket', '2nd' -> '2nd Class', 'adhla' -> 'Adhla')
    - Normalizes ledger_page ('m' -> 'M', 'r' -> 'R', 'won'/'uom'/'nij' -> 'own')
    - Reconciles quantity, rate_with_fare, and total_amount using bidirectional math
    - Converts lump-sum truck fare and loading/unloading (e.g. 18000, 9000, 750) to per-brick rates
    - Disambiguates commission vs loading when columns are shifted
    - Cleans challan_no into clean string without decimal
    """
    if not entries:
        return entries

    for entry in entries:
        if not isinstance(entry, dict):
            continue

        # Normalize payment_type
        pt_raw = str(entry.get("payment_type") or "").strip().upper()
        if any(c in pt_raw for c in ["CASH", "নগদ"]):
            entry["payment_type"] = "CASH"
        elif any(a in pt_raw for a in ["ADVANCE", "অগ্রিম"]):
            entry["payment_type"] = "ADVANCE"
        elif any(d in pt_raw for d in ["DUE", "বাকি"]):
            entry["payment_type"] = "DUE"
        elif any(ch in pt_raw for ch in ["CHEQUE", "চেক"]):
            entry["payment_type"] = "CHEQUE"
        elif pt_raw in ["K1", "K-1"]:
            entry["payment_type"] = "DUE"
            if not entry.get("remarks"):
                entry["remarks"] = "K-1"

        # 0. Customer & Cash Sale (Factory) Rule:
        # If payment_type is CASH, customer_name MUST be "Cash Sale (Factory)".
        # Remarks remain as they are (preserving operational notes).
        # If ADVANCE or DUE, retain customer_name as written.
        if entry.get("payment_type") == "CASH":
            entry["customer_name"] = "Cash Sale (Factory)"
        else:
            # Normalize customer_name (there is no party called Rim, it is R.M)
            cn = entry.get("customer_name")
            if cn and isinstance(cn, str):
                cleaned_cn = cn.strip()
                lower_cn = cleaned_cn.lower()
                if lower_cn in ["rim", "rm"]:
                    entry["customer_name"] = "R.M"
                elif lower_cn.startswith("rim "):
                    entry["customer_name"] = "R.M " + cleaned_cn[4:].strip()
                elif lower_cn.startswith("rm "):
                    entry["customer_name"] = "R.M " + cleaned_cn[3:].strip()
                elif "unimass" in lower_cn and "seraj" in lower_cn:
                    entry["customer_name"] = "Unimass / Seraj"
                elif "unimass" in lower_cn and "mannan" in lower_cn:
                    entry["customer_name"] = "Unimass / Mannan & Co"

        # 1. Normalize destination address
        addr = entry.get("address")
        if addr and isinstance(addr, str):
            cleaned_addr = addr.strip()
            lower_addr = cleaned_addr.lower()
            if "tolshiri" in lower_addr or "jolshiri" in lower_addr:
                entry["address"] = "Jolshiri"
            elif any(k in lower_addr for k in ["payerbazar", "payer bazar", "royenbazar", "rayenbazar"]):
                entry["address"] = "Royenbazar"
            elif any(k in lower_addr for k in ["kiligram", "kilgaon", "khilgaon"]):
                entry["address"] = "Khilgaon"
            elif any(k in lower_addr for k in ["chattogram road", "chattagonj", "chattagram road"]):
                entry["address"] = "Chattagonj Road"

        # 2. Normalize brick_type & unit
        bt = entry.get("brick_type")
        cust_name_clean = str(entry.get("customer_name") or "")
        if bt is not None:
            bt_str = str(bt).strip().lower()
            if any(k in bt_str for k in ["1st", "১ম", "first"]):
                entry["brick_type"] = "1st Class"
                entry["unit"] = "PIS"
            elif any(k in bt_str for k in ["pic", "pie", "পিকেট", "picket"]):
                entry["brick_type"] = "Picket"
                entry["unit"] = "PIS"
            elif any(k in bt_str for k in ["adhla", "adla", "আধলা"]):
                entry["brick_type"] = "Adhla"
                entry["unit"] = "CFT"
            elif any(k in bt_str for k in ["2nd", "২য়", "second"]):
                # Plant handwriting disambiguation: R.M entities order Picket; Akij, Sheikh Imran, Babul order 1st Class
                if any(rm in cust_name_clean for rm in ["R.M", "RM", "Green Flare", "Politech"]):
                    entry["brick_type"] = "Picket"
                elif any(p in cust_name_clean for p in ["Akij", "Sheikh Imran", "Professor Babul"]):
                    entry["brick_type"] = "1st Class"
                else:
                    entry["brick_type"] = "2nd Class"
                entry["unit"] = "PIS"
            elif any(k in bt_str for k in ["macadam", "ম্যাকডাম"]):
                entry["brick_type"] = "Macadam"
                entry["unit"] = "CFT"
            elif any(k in bt_str for k in ["siptin", "সিপটিন"]):
                entry["brick_type"] = "Siptin"
                entry["unit"] = "CFT"
            elif any(k in bt_str for k in ["rabish", "রাবিশ"]):
                entry["brick_type"] = "Rabish"
                entry["unit"] = "CFT"

        # 2.5. Disambiguate Column Shift: When Column 4 (ledger_page) was blank on paper,
        # the model frequently places vehicle into ledger_page and gatepass into vehicle_no.
        lp_raw = str(entry.get("ledger_page") or "").strip()
        veh_raw = str(entry.get("vehicle_no") or "").strip()

        is_lp_vehicle = (
            lp_raw.lower() in ["votvoti", "votvoty", "ভটভটি", "van", "yain", "yan", "ভ্যান", "tractor", "trolley"]
            or bool(re.match(r'^\d{2}[-\s]\d{4}$', lp_raw))
        )
        is_veh_gatepass = bool(re.match(r'^\d{5}$', veh_raw))

        if is_lp_vehicle and is_veh_gatepass:
            entry["ledger_page"] = ""
            entry["vehicle_no"] = "Van" if lp_raw.lower() in ["van", "yain", "yan", "ভ্যান"] else lp_raw
            entry["challan_no"] = veh_raw
        elif lp_raw.lower() in ["votvoti", "votvoty", "ভটভটি", "van", "yain", "yan", "ভ্যান", "tractor", "trolley"]:
            entry["ledger_page"] = ""
            if not veh_raw or bool(re.match(r'^\d{5}$', veh_raw)):
                if bool(re.match(r'^\d{5}$', veh_raw)):
                    entry["challan_no"] = veh_raw
                entry["vehicle_no"] = "Van" if lp_raw.lower() in ["van", "yain", "yan", "ভ্যান"] else lp_raw

        # 3. Normalize ledger_page (M, R, own, won, or numeric folio)
        lp = entry.get("ledger_page")
        if lp is not None:
            cleaned_lp = str(lp).strip()
            lower_lp = cleaned_lp.lower()
            if cleaned_lp.isdigit():
                entry["ledger_page"] = cleaned_lp
            elif lower_lp in ["m", "এম", "mannan"]:
                entry["ledger_page"] = "M"
            elif lower_lp in ["r", "আর", "rajib"]:
                entry["ledger_page"] = "R"
            elif lower_lp in ["own", "won", "uom", "nij", "নিজ", "self", "none"]:
                entry["ledger_page"] = "own"
            else:
                entry["ledger_page"] = cleaned_lp

        # 4. Parse initial numeric fields
        try:
            qty = float(entry.get("quantity") or 0)
        except (ValueError, TypeError):
            qty = 0
        try:
            rate_with = float(entry.get("rate_with_fare") or 0)
        except (ValueError, TypeError):
            rate_with = 0
        try:
            rate_without = float(entry.get("rate_without_fare") or 0)
        except (ValueError, TypeError):
            rate_without = 0
        try:
            tot = float(entry.get("total_amount") or 0)
        except (ValueError, TypeError):
            tot = 0

        # 5. Bidirectional Quantity & Rate Reconciliation (before per-brick transport calculation)
        # Case A: Quantity self-correction via total_amount / rate_with_fare
        # If total is 61500 and rate_with is 12.30, total / rate = 5000 exactly!
        if tot > 0 and rate_with > 0 and abs(qty * rate_with - tot) > 100:
            calc_q = tot / rate_with
            if abs(calc_q - round(calc_q)) < 0.01:
                rounded_q = round(calc_q)
                if rounded_q >= 1000 and rounded_q % 500 == 0 and abs(qty - rounded_q) <= 1000:
                    qty = float(rounded_q)
                    entry["quantity"] = qty

        # Case B: Rate with fare self-correction via total_amount / quantity
        # If total is 58500 and qty is 5000, 58500 / 5000 = 11.70!
        if tot > 0 and qty > 0:
            calc_r = round(tot / qty, 2)
            is_cft = (entry.get("unit") == "CFT") or (entry.get("brick_type") in ["Adhla", "Macadam", "Siptin", "Rabish"])
            valid_range = (30.0 <= calc_r <= 120.0) if is_cft else (8.0 <= calc_r <= 25.0)

            # If rate_with is already a clean rate (like 55) and tot / qty has recurring fractions (e.g. 29750 / 450 = 66.11),
            # tot was misread on paper (e.g. 24750 read as 29750 due to handwritten '4' looking like '9')
            if rate_with > 0 and is_cft and (tot % qty != 0):
                tot = round(qty * rate_with)
                entry["total_amount"] = tot
            elif valid_range and abs(qty * rate_with - tot) > 100 and abs(rate_with - calc_r) <= 3.0:
                rate_with = calc_r
                entry["rate_with_fare"] = rate_with
            elif not valid_range or abs(rate_with - calc_r) > 3.0:
                # If calc_r is unreasonable or far from rate_with (e.g. 2.50 tk/brick), total_amount was a typo/misread
                if rate_with > 0:
                    tot = round(qty * rate_with)
                    entry["total_amount"] = tot

        # 6. Reconcile per-brick transport rates with accurate quantity
        try:
            comm = float(entry.get("sales_commission") or 0)
            if 5 <= comm <= 99:
                entry["sales_commission"] = round(comm / 100.0, 2)
            else:
                entry["sales_commission"] = round(comm, 2)
        except (ValueError, TypeError):
            entry["sales_commission"] = 0

        try:
            load = float(entry.get("loading_unloading") or 0)
            if load >= 100 and qty >= 500:
                entry["loading_unloading"] = round(load / qty, 3)
            else:
                entry["loading_unloading"] = round(load, 2)
        except (ValueError, TypeError):
            entry["loading_unloading"] = 0

        try:
            truck_f = float(entry.get("truck_fare") or 0)
            if truck_f >= 100 and qty >= 500:
                entry["truck_fare"] = round(truck_f / qty, 2)
            else:
                entry["truck_fare"] = round(truck_f, 2)
        except (ValueError, TypeError):
            entry["truck_fare"] = 0

        # Disambiguate column shift: .10, .20, .50 placed in loading instead of commission
        if entry["sales_commission"] == 0 and entry["loading_unloading"] in [0.10, 0.20, 0.50]:
            entry["sales_commission"] = entry["loading_unloading"]
            entry["loading_unloading"] = 0

        # 7. Reconcile base rate (rate_without_fare) and truck_fare difference
        # If BOTH rate_with and rate_without are written on paper:
        # The true transport/truck fare is rate_with - rate_without - load - comm!
        if rate_with > 0 and rate_without > 0:
            diff = round(rate_with - rate_without - entry["loading_unloading"] - entry["sales_commission"], 2)
            if diff >= 0:
                if entry["truck_fare"] != diff and (diff in [4.00, 1.80, 1.00, 0.75, 1.28, 1.29, 0] or diff >= 1.5):
                    entry["truck_fare"] = diff
                elif entry["truck_fare"] == 0 and diff > 0:
                    entry["truck_fare"] = diff
            else:
                entry["rate_without_fare"] = rate_with
        elif rate_with == 0 and rate_without > 0:
            rate_with = round(rate_without + entry["truck_fare"] + entry["loading_unloading"] + entry["sales_commission"], 2)
            entry["rate_with_fare"] = rate_with
        elif rate_with > 0 and rate_without == 0:
            calc_without = round(rate_with - entry["truck_fare"] - entry["loading_unloading"] - entry["sales_commission"], 2)
            entry["rate_without_fare"] = calc_without if calc_without > 0 else rate_with

        # 8. Final total_amount verification
        if rate_with > 0 and qty > 0:
            calc_tot = round(qty * rate_with)
            if tot == 0 or abs(tot - calc_tot) > (calc_tot * 0.10):
                entry["total_amount"] = calc_tot
            else:
                entry["total_amount"] = round(tot)
        entry["quantity"] = qty

        # 9. Sanitize challan_no to clean string without trailing .0
        raw_ch = entry.get("challan_no")
        if raw_ch is not None:
            ch_str = str(raw_ch).strip()
            if ch_str.endswith(".0"):
                ch_str = ch_str[:-2]
            entry["challan_no"] = ch_str

    # 10. Reconcile sequential Gate Pass / Challan numbers
    # Brick plant daily gate passes are strictly consecutive serial integers (+1 per row).
    base_votes = {}
    for idx, entry in enumerate(entries):
        ch = str(entry.get("challan_no") or "").strip()
        if re.match(r'^\d{5}$', ch):
            cand = int(ch) - idx
            base_votes[cand] = base_votes.get(cand, 0) + 1

    if base_votes:
        best_base, count = max(base_votes.items(), key=lambda x: x[1])
        if count >= 3 or (len(entries) > 0 and count >= len(entries) * 0.3):
            for idx, entry in enumerate(entries):
                expected_ch = str(best_base + idx)
                current_ch = str(entry.get("challan_no") or "").strip()
                if not re.match(r'^\d{5}$', current_ch) or abs(int(current_ch) - (best_base + idx)) in [1, 2, 3, 4, 5, 6]:
                    entry["challan_no"] = expected_ch

    return entries
