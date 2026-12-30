"""Safe file upload validation and storage helpers."""

import hashlib
import os
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings

# Minimal magic-byte signatures for commonly uploaded binary formats
_MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "pdf": (b"%PDF-",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "webp": (b"RIFF",),
    "zip": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    "docx": (b"PK\x03\x04",),
    "xlsx": (b"PK\x03\x04",),
    "doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    "xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
}

_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def sanitize_filename(original_name: str) -> str:
    """Strip paths and unsafe characters from user-provided filenames."""
    base = os.path.basename(original_name or "file")
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return (cleaned or "file")[:200]


def validate_magic_bytes(ext: str, header: bytes) -> bool:
    signatures = _MAGIC_SIGNATURES.get(ext)
    if not signatures:
        return True
    return any(header.startswith(sig) for sig in signatures)


async def save_validated_upload(file: UploadFile, subdir: str) -> dict[str, str | int]:
    """Validate extension, size, magic bytes and save under a randomized UUID filename."""
    original_name = sanitize_filename(file.filename or "")
    ext = Path(original_name).suffix.lower().lstrip(".")

    if not ext or ext not in settings.allowed_extensions_set:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type '.{ext or 'unknown'}' is not allowed.",
        )

    content = await file.read()
    size_bytes = len(content)

    if size_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if size_bytes > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    if not validate_magic_bytes(ext, content[:16]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match its declared extension.",
        )

    base_dir = settings.upload_path.resolve()
    target_dir = (base_dir / subdir).resolve()
    if not str(target_dir).startswith(str(base_dir)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage directory.",
        )

    target_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}.{ext}"
    destination = target_dir / stored_filename
    destination.write_bytes(content)

    return {
        "original_filename": original_name,
        "stored_filename": stored_filename,
        "storage_path": f"{subdir}/{stored_filename}",
        "mime_type": (file.content_type or "application/octet-stream")[:128],
        "file_size_bytes": size_bytes,
        "sha256": hashlib.sha256(content).hexdigest(),
    }
