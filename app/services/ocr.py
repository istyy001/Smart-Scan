import base64
import json
import io
from pathlib import Path
import httpx
from PIL import Image, ImageOps

from app.config import settings


OCR_PROMPT = """You are a data extraction assistant for H. Auto Bricks Limited, a brick manufacturing company in Bangladesh.

This image is a handwritten daily sales memo. Extract ALL rows from this memo into structured JSON.

The memo columns are in Bengali. Here is the mapping:
- ক্র: নং (serial number) → serial_no (integer)
- নাম (name) → customer_name (string)
- ঠিকানা (address) → address (string)
- লেজার পাতা (ledger page) → ledger_page (string)
- গাড়ির নম্বর (vehicle number) → vehicle_no (string)
- গেট পাস নম্বর (gate pass / challan number) → challan_no (string)
- ইটের ধরন (brick type) → brick_type (one of: "1st Class", "Picket", "2nd Class", "Adhla", "Macadam", "Siptin", "Rabish")
- ইটের পরিমাণ (quantity) → quantity (number)
- ইট প্রতি দাম (rate columns - there are usually two: with and without truck fare) → rate_with_fare (number), rate_without_fare (number)
- ট্রাক ভাড়া/হট (truck fare deduction) → truck_fare (number, this is the per-unit deduction shown as .20 or similar)
- মোট দাম (total amount) → total_amount (number)
- নগদ/অগ্রিম (payment type) → payment_type (one of: "CASH", "ADVANCE", "K1")
  - "নগদ" or "cash" = "CASH"
  - "অগ্রিম" or "advance" = "ADVANCE"  
  - "K-1" or "K1" or "কে-১" = "K1" (this is credit/pending payment)

Also look for the dispatch point. If the memo says "Head Office" or shows entries from head office, set dispatch_point to "HEAD_OFFICE". Otherwise use "FACTORY".

Also extract the date (তারিখ) from the top-right area of the memo. It's usually in DD/MM/YY or DD/MM/YYYY format.

For brick_type, determine the unit:
- 1st Class, Picket, 2nd Class = unit "PIS" (pieces)
- Macadam, Siptin, Rabish, Adhla = unit "CFT" (cubic feet)

If the brick type column shows abbreviations:
- "pie" or "pic" or "পিস" = pieces (1st Class, Picket, or 2nd Class depending on context)
- "1st" = 1st Class
- "2nd" = 2nd Class  
- "adhla" or "আধলা" = Adhla
- "adla" = Adhla

IMPORTANT: Read every single row carefully. Do NOT skip any rows. If a field is unclear, provide your best guess. If a value uses ditto marks (// or ") it means same as the row above.

Return ONLY valid JSON in this exact format (no markdown, no explanation):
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
            "quantity": 5000,
            "unit": "PIS",
            "rate_with_fare": 11.70,
            "rate_without_fare": 10.50,
            "truck_fare": 0.20,
            "total_amount": 58500,
            "dispatch_point": "FACTORY",
            "payment_type": "CASH"
        }
    ]
}"""


def optimize_image_for_ocr(image_path: str, rotation: int = 0, max_dimension: int = 2048) -> tuple[str, str]:
    """
    Compress & normalize image before sending to OpenRouter Vision API.
    - Resolves EXIF auto-rotation (ensuring handwritten memos aren't rotated sideways).
    - Applies explicit manual rotation angle (90, 180, 270 clockwise) if provided.
    - Downscales large camera photos (e.g. 12MP/4K) to max 2048px on the longest side.
    - Re-encodes to high-quality JPEG (quality=85).
    - Reduces payload transfer size by up to 80-90%, cutting network transit time significantly.
    Returns (base64_data_string, mime_type).
    """
    try:
        with Image.open(image_path) as img:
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
        # Fallback to direct raw bytes if Pillow cannot process
        image_bytes = Path(image_path).read_bytes()
        ext = Path(image_path).suffix.lower()
        mime_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
        return base64.b64encode(image_bytes).decode("utf-8"), mime_map.get(ext, "image/jpeg")


async def extract_memo_data(image_path: str, rotation: int = 0) -> dict:
    """
    Send a memo image to OpenRouter API for OCR extraction.
    Returns structured JSON with date and entries.
    """
    # Pre-process, orient & compress image (auto-orient + downscale large camera photos)
    base64_image, mime_type = optimize_image_for_ocr(image_path, rotation=rotation)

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
                    {"type": "text", "text": OCR_PROMPT},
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
    return data
