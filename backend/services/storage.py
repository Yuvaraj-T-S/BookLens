"""Supabase Storage helpers for private book-cover objects."""

import uuid

from backend.supabase_client import get_supabase

BUCKET = "book-covers"
SIGNED_URL_SECONDS = 60 * 60


def upload_cover(file_bytes: bytes, content_type: str, extension: str) -> str:
    path = f"covers/{uuid.uuid4()}.{extension}"
    get_supabase().storage.from_(BUCKET).upload(
        path,
        file_bytes,
        file_options={"content-type": content_type, "upsert": "false"},
    )
    return path


def delete_cover(path: str | None) -> None:
    if path:
        get_supabase().storage.from_(BUCKET).remove([path])


def signed_cover_url(path: str | None) -> str | None:
    if not path:
        return None
    result = get_supabase().storage.from_(BUCKET).create_signed_url(path, SIGNED_URL_SECONDS)
    return result.get("signedURL") or result.get("signedUrl")
