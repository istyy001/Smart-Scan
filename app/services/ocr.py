import base64
import json
import io
from pathlib import Path
import httpx
from typing import Union
from PIL import Image, ImageOps

from app.config import settings


OCR_PROMPT = """You are an expert data extraction assistant for H. Auto Bricks Limited, an automated brick manufacturing plant in Bangladesh.

This image is a handwritten daily sales memo table. Extract ALL rows from this memo into structured JSON.

The memo columns in Bengali and their exact field mappings:
1. ক্র: নং (serial number) → serial_no (integer)
2. মেমো নম্বর / গেট পাস (memo / challan number) → challan_no (string)
3. ক্রেতার নাম (customer name) → customer_name (string)
4. ঠিকানা (address) → address (string)
5. লেজার পাতা (ledger page number, if present) → ledger_page (string)
6. গাড়ীর নম্বর (vehicle / truck number) → vehicle_no (string)
7. ইটের বিবরণ / ধরন (brick type) → brick_type (one of: "1st Class", "Picket", "2nd Class", "Adhla", "Macadam", "Siptin", "Rabish")
8. পরিমাণ (quantity) → quantity (number)
9. গাড়ী ভাড়া / ইট প্রতি (truck transportation fare per brick) → truck_fare (number, e.g. 0.75, 0.50, or 0)
10. ইট প্রতি দাম (gross rate with fare) → rate_with_fare (number, e.g. 11.70)
11. ইট প্রতি দাম (net rate without fare / base brick rate) → rate_without_fare (number, e.g. 10.50)
12. লোড, আনলোড / ইট (loading & unloading charge per brick) → loading_unloading (number, e.g. 0.25, or 0)
13. কমিশন / হার (sales commission rate per brick) → sales_commission (number, e.g. 0.20, or 0)
14. মোট টাকা (total amount in BDT) → total_amount (number, e.g. 35100)
15. নগদ / বাকি / অগ্রিম (payment method / status column) → payment_type (one of: "CASH", "ADVANCE", "DUE", "CHEQUE")
    - "নগদ" or "cash" or paid amount → "CASH"
    - "অগ্রিম" or "advance" → "ADVANCE"
    - "বাকি" or blank or due/credit → "DUE"
    - "চেক" or "cheque" or "check" → "CHEQUE"
16. মন্তব্য / স্বাক্ষর (remarks / notations) → remarks (string)

CRITICAL RULES:
- "K-1" / "K1" / "কে-১" IS NOT A PAYMENT TYPE. It is an operational kiln/batch notation (Kiln-1). Put "K-1" or similar notes into `remarks`.
- Formula consistency:
    Gross Rate (`rate_with_fare`) = Base Rate (`rate_without_fare`) + `truck_fare` + `loading_unloading` + `sales_commission`
    `total_amount` = `quantity` × `rate_with_fare`
- Also look for the dispatch point. If the memo says "Head Office" or shows entries from head office, set dispatch_point to "HEAD_OFFICE". Otherwise default to "FACTORY".
- Extract the memo date (তারিখ) from the top-right header area in "YYYY-MM-DD" format.

For brick_type, determine the unit:
- 1st Class, Picket, 2nd Class = unit "PIS" (pieces)
- Macadam, Siptin, Rabish, Adhla = unit "CFT" (cubic feet)

If abbreviations are used:
- "1st" = 1st Class, "2nd" = 2nd Class, "adhla" / "আধলা" = Adhla, "pic" / "পিস" = PIS.

CRITICAL DITTO / "||" SAME AS UPPER CELL RULE:
- In handwritten Bengali sales memos, clerks frequently use "||", '"', ",,", "//", or "-" to mean "SAME AS UPPER CELL" (ditto mark).
- When you see "||" or any ditto mark in ANY column (customer name, address, vehicle number, challan number, brick type, rate, truck fare, etc.):
  You MUST copy and output the exact value from the cell directly above it in that column.
  NEVER return literal "||" or ditto marks in the output JSON.

IMPORTANT: Extract EVERY row carefully. Do NOT skip any rows. Always resolve "||" to the upper row value.

Return ONLY valid JSON in this exact structure (no markdown, no code fences, no explanations):
{
    "date": "YYYY-MM-DD",
    "entries": [
        {
            "serial_no": 1,
            "customer_name": "...",
            "address": "...",
            "ledger_page": "...",
            "vehicle_no": "...",
            "challan_no": "...",
            "brick_type": "1st Class",
            "quantity": 3000,
            "unit": "PIS",
            "rate_with_fare": 11.70,
            "rate_without_fare": 10.50,
            "truck_fare": 0.75,
            "loading_unloading": 0.25,
            "sales_commission": 0.20,
            "total_amount": 35100,
            "dispatch_point": "FACTORY",
            "payment_type": "DUE",
            "remarks": "K-1"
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
    return data


DITTO_TOKENS = {"||", '"', "”", "“", "''", ",,", "//", "--", "-", "|", "do", "ditto", "do."}


def resolve_ditto_values(entries: list) -> list:
    """
    Resolves '||' or ditto marks across all entries by inheriting the value
    from the row directly above it in the same column.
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
            elif val is None and field in ("customer_name", "address", "brick_type"):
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
