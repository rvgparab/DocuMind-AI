"""Secure filesystem storage helpers for uploaded PDFs."""

from dataclasses import dataclass
from pathlib import Path
import re
import uuid

from fastapi import UploadFile, status

from app.core.config import settings
from app.core.exceptions import AppException

_ALLOWED_PDF_MIME_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
    "",
}
_PDF_MAGIC_SIGNATURE = b"%PDF-"
_READ_CHUNK_SIZE = 512 * 1024  # 512 KB streaming chunks to bound memory on 8 GB DDR4 RAM.


@dataclass(frozen=True)
class StoredFileResult:
    """Metadata returned after safely writing an uploaded PDF to disk."""

    original_name: str
    stored_name: str
    relative_storage_path: str
    mime_type: str
    file_size: int


def get_storage_root() -> Path:
    """Return the resolved root directory for uploaded documents."""
    root = Path(settings.storage_path).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def sanitize_original_filename(filename: str | None) -> str:
    """Normalize a client-supplied filename and enforce the .pdf extension."""
    if not filename:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_FILE",
            message="A PDF filename is required",
        )

    # Strip any directory components and non-printable characters.
    base_name = Path(filename).name.strip()
    cleaned_name = re.sub(r"[\x00-\x1f\x7f<>:\"/\\|?*]", "_", base_name)
    if not cleaned_name or not cleaned_name.lower().endswith(".pdf"):
        raise AppException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            error_code="UNSUPPORTED_MEDIA_TYPE",
            message="Only PDF files (.pdf) are supported",
        )

    if len(cleaned_name) > 255:
        stem = cleaned_name[:-4][:251]
        cleaned_name = f"{stem}.pdf"

    return cleaned_name


def resolve_stored_file_path(relative_storage_path: str) -> Path:
    """Resolve a relative storage path safely inside the configured storage root."""
    storage_root = get_storage_root()
    candidate = (storage_root / relative_storage_path).resolve()
    if not candidate.is_relative_to(storage_root):
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_STORAGE_PATH",
            message="Invalid document storage reference",
        )
    return candidate


def delete_stored_file(relative_storage_path: str) -> None:
    """Safely delete an uploaded PDF from local storage if it exists."""
    file_path = resolve_stored_file_path(relative_storage_path)
    if file_path.exists() and file_path.is_file():
        file_path.unlink()


def check_storage_writable() -> bool:
    """Verify local storage root exists and is writable without leaking paths."""
    probe_path: Path | None = None
    try:
        root = get_storage_root()
        probe_path = root / f".readiness_probe_{uuid.uuid4().hex}"
        probe_path.write_bytes(b"ok")
        return True
    except OSError:
        return False
    finally:
        if probe_path is not None:
            try:
                probe_path.unlink(missing_ok=True)
            except OSError:
                pass


async def save_uploaded_pdf(upload_file: UploadFile, user_id: str) -> StoredFileResult:
    """Validate and stream an uploaded PDF to a safe, user-scoped server path."""
    safe_original_name = sanitize_original_filename(upload_file.filename)

    content_type = (upload_file.content_type or "").split(";")[0].strip().lower()
    if content_type not in _ALLOWED_PDF_MIME_TYPES:
        raise AppException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            error_code="UNSUPPORTED_MEDIA_TYPE",
            message="Only application/pdf uploads are supported",
        )

    safe_user_segment = re.sub(r"[^a-zA-Z0-9_-]", "", user_id)
    if not safe_user_segment:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_USER_SCOPE",
            message="Invalid user storage scope",
        )

    stored_name = f"{uuid.uuid4()}.pdf"
    relative_path = f"{safe_user_segment}/{stored_name}"
    target_path = resolve_stored_file_path(relative_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    max_bytes = settings.max_upload_size_bytes
    total_bytes = 0
    header_checked = False
    leading_buffer = bytearray()

    try:
        with target_path.open("wb") as out_file:
            while True:
                chunk = await upload_file.read(_READ_CHUNK_SIZE)
                if not chunk:
                    break

                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise AppException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        error_code="FILE_TOO_LARGE",
                        message=f"File exceeds the {settings.max_upload_size_mb} MB upload limit",
                    )

                if not header_checked:
                    leading_buffer.extend(chunk[: 1024 - len(leading_buffer)])
                    if len(leading_buffer) >= 5:
                        if _PDF_MAGIC_SIGNATURE not in bytes(leading_buffer):
                            raise AppException(
                                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                                error_code="UNSUPPORTED_MEDIA_TYPE",
                                message="Uploaded file content is not a valid PDF document",
                            )
                        header_checked = True

                out_file.write(chunk)

        if total_bytes == 0:
            raise AppException(
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_FILE",
                message="Uploaded PDF file is empty",
            )

        if not header_checked and _PDF_MAGIC_SIGNATURE not in bytes(leading_buffer):
            raise AppException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                error_code="UNSUPPORTED_MEDIA_TYPE",
                message="Uploaded file content is not a valid PDF document",
            )
    except Exception:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        raise
    finally:
        await upload_file.close()

    return StoredFileResult(
        original_name=safe_original_name,
        stored_name=stored_name,
        relative_storage_path=relative_path,
        mime_type="application/pdf",
        file_size=total_bytes,
    )
