import base64
import io
import os
from PIL import Image, ImageOps


def _to_rgb(pil_img: Image.Image) -> Image.Image:
    """Converts any PIL Image mode (including RGBA/P/LA) to RGB on a white background."""
    if pil_img.mode == "RGB":
        return pil_img
    if pil_img.mode in ("RGBA", "LA") or (
        pil_img.mode == "P" and "transparency" in pil_img.info
    ):
        rgba = pil_img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[-1])
        return bg
    return pil_img.convert("RGB")


def _encode_jpeg_b64(pil_img: Image.Image, max_dim: int, quality: int) -> tuple:
    """Returns (base64_str, width, height) for a resized RGB JPEG."""
    img = pil_img.copy()
    if max(img.size) > max_dim:
        resample = getattr(Image, "LANCZOS", Image.BICUBIC)
        img.thumbnail((max_dim, max_dim), resample)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return b64, img.size[0], img.size[1]


def prepare_pil_image(
    pil_img: Image.Image,
    max_dim: int = 1600,
    jpeg_quality: int = 85,
    thumb_dim: int = 240,
    label: str = "image",
) -> dict:
    """
    Normalizes orientation, resizes, and base64-encodes a PIL Image for multimodal LLM APIs.
    Also produces a lightweight thumbnail (`thumb_b64`) for UI previews and session history.
    """
    if pil_img is None:
        raise ValueError("No image provided.")
    try:
        pil_img = ImageOps.exif_transpose(pil_img)
    except Exception:
        pass

    rgb = _to_rgb(pil_img)
    full_b64, width, height = _encode_jpeg_b64(rgb, max_dim=max_dim, quality=jpeg_quality)
    thumb_b64, _, _ = _encode_jpeg_b64(rgb, max_dim=thumb_dim, quality=72)

    return {
        "mime_type": "image/jpeg",
        "data": full_b64,
        "thumb_b64": thumb_b64,
        "width": width,
        "height": height,
        "label": label or "image",
    }


def prepare_photo_asset(asset, label: str, max_dim: int = 1600, stage=lambda _: None) -> dict:
    """Keep the native JPEG; decode a reduced copy only for the preview."""
    stage('Reading photo dimensions')
    w, h = asset.pixel_width, asset.pixel_height
    if min(w, h) <= 0:
        raise ValueError("Photo has no image dimensions")
    scale = min(1.0, max_dim / max(w, h))
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    stage('Requesting resized photo from Photos')
    image = asset.get_ui_image(size=size, crop=False)
    if image is None:
        raise ValueError("Photo unavailable on this device")
    stage('Encoding photo as JPEG')
    jpeg = image.to_jpeg(0.85)
    del image
    stage('Preparing attachment preview')
    with io.BytesIO(jpeg) as buf, Image.open(buf) as preview:
        width, height = preview.size
        # A rendition can have a device scale or carry orientation metadata.
        if max(width, height) > max_dim or preview.getexif().get(274, 1) != 1:
            preview.draft('RGB', (max_dim, max_dim))
            return prepare_pil_image(preview, max_dim=max_dim, label=label)
        preview.draft('RGB', (240, 240))
        preview.thumbnail((240, 240))
        thumb, _, _ = _encode_jpeg_b64(preview, 240, 72)
    return {'mime_type': 'image/jpeg', 'data': base64.b64encode(jpeg).decode('ascii'),
            'thumb_b64': thumb, 'width': width, 'height': height, 'label': label}


def load_image_from_path(filepath: str, max_dim: int = 1600) -> dict:
    """Loads an image file from disk and prepares it for multimodal API calls."""
    with Image.open(filepath) as img:
        return prepare_pil_image(
            img,
            max_dim=max_dim,
            label=os.path.basename(filepath) or "image",
        )
