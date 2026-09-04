import io
import base64
from PIL import Image
import pytest
from app.services.ocr import optimize_image_for_ocr


def test_optimize_image_rotation(tmp_path):
    # Create a test landscape image (800 wide x 400 high)
    test_img = Image.new("RGB", (800, 400), color="blue")
    img_file = tmp_path / "test_memo.jpg"
    test_img.save(img_file, format="JPEG")

    # 1. Zero rotation - dimensions stay 800 x 400
    b64_0, mime_0 = optimize_image_for_ocr(str(img_file), rotation=0)
    assert mime_0 == "image/jpeg"
    decoded_0 = Image.open(io.BytesIO(base64.b64decode(b64_0)))
    assert decoded_0.size == (800, 400)

    # 2. 90 degree clockwise rotation - width and height swap to (400, 800)
    b64_90, mime_90 = optimize_image_for_ocr(str(img_file), rotation=90)
    assert mime_90 == "image/jpeg"
    decoded_90 = Image.open(io.BytesIO(base64.b64decode(b64_90)))
    assert decoded_90.size == (400, 800)

    # 3. 270 degree rotation - width and height swap to (400, 800)
    b64_270, mime_270 = optimize_image_for_ocr(str(img_file), rotation=270)
    decoded_270 = Image.open(io.BytesIO(base64.b64decode(b64_270)))
    assert decoded_270.size == (400, 800)

    # 4. 180 degree rotation - dimensions stay (800, 400)
    b64_180, mime_180 = optimize_image_for_ocr(str(img_file), rotation=180)
    decoded_180 = Image.open(io.BytesIO(base64.b64decode(b64_180)))
    assert decoded_180.size == (800, 400)
