"""Detección del tipo de imagen por firma (magic bytes). Reemplaza al módulo imghdr."""
from typing import Optional


def detect_image_type(data: bytes) -> Optional[str]:
    """Devuelve 'png', 'jpeg', 'gif', 'webp' o None según la firma del archivo."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None
