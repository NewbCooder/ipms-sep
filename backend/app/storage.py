"""Where uploaded files live on disk.

Files are saved under a random name, so a user-supplied file name can never
choose the path. The original name is kept only in the database.
"""

import mimetypes
import uuid
from pathlib import Path, PurePath

from fastapi import HTTPException, UploadFile

from .config import get_settings

ALLOWED_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".png", ".jpg", ".jpeg", ".gif", ".txt", ".csv", ".zip",
}
CHUNK = 1024 * 1024


def attachments_dir() -> Path:
    path = Path(get_settings().attachments_dir).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def clean_filename(raw: str | None) -> str:
    # Keep only the last path part (browsers on Windows may send full paths).
    name = PurePath((raw or "").replace("\\", "/")).name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="The file has no name.")
    return name[:255]


def check_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(e.lstrip(".") for e in ALLOWED_EXTENSIONS))
        raise HTTPException(status_code=415, detail=f"File type not allowed. Allowed: {allowed}.")
    return ext


def content_type_for(filename: str) -> str:
    # Decided from the extension, not from what the browser claims.
    return mimetypes.guess_type(filename)[0] or "application/octet-stream"


def save_upload(upload: UploadFile) -> tuple[str, int]:
    """Write the upload to disk under a random name. Returns (stored_name, size)."""
    max_bytes = get_settings().max_attachment_mb * 1024 * 1024
    stored_name = uuid.uuid4().hex
    target = attachments_dir() / stored_name
    size = 0
    try:
        with target.open("wb") as out:
            while chunk := upload.file.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File is larger than {get_settings().max_attachment_mb} MB.",
                    )
                out.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    if size == 0:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="The file is empty.")
    return stored_name, size


def stored_path(stored_name: str) -> Path:
    return attachments_dir() / stored_name


def delete_stored(stored_names: list[str]) -> None:
    for name in stored_names:
        stored_path(name).unlink(missing_ok=True)
