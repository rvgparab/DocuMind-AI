"""PyMuPDF text extraction and page-aware chunking utilities (MVP without OCR)."""

from dataclasses import dataclass
from pathlib import Path
import re

import pymupdf

from app.core.config import settings

_MIN_EXTRACTED_PAGE_CHARS = 20


@dataclass(frozen=True)
class ExtractedChunkData:
    """Chunk produced from a single extracted PDF page."""

    page_number: int
    chunk_index: int
    chunk_text: str
    token_count: int
    metadata: dict


@dataclass(frozen=True)
class ExtractedPageData:
    """Extracted text and status for a single PDF page."""

    page_number: int
    extracted_text: str
    extraction_method: str
    extraction_status: str
    chunks: list[ExtractedChunkData]


@dataclass(frozen=True)
class ExtractedPDFResult:
    """Full extraction output for a PDF document."""

    page_count: int
    extracted_pages_count: int
    scanned_or_empty_pages_count: int
    pages: list[ExtractedPageData]


class PDFExtractionError(Exception):
    """Raised when a PDF cannot be safely extracted in MVP."""


def clean_page_text(raw_text: str) -> str:
    """Normalize line endings and excessive blank lines while preserving paragraphs."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned_lines = [line.rstrip() for line in normalized.split("\n")]
    collapsed = re.sub(r"\n{3,}", "\n\n", "\n".join(cleaned_lines))
    return collapsed.strip()


def split_text_into_chunks(
    text: str,
    *,
    chunk_size: int,
    chunk_overlap: int,
) -> list[str]:
    """Split page text into overlapping chunks while respecting word boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []

    if len(cleaned) <= chunk_size:
        return [cleaned]

    safe_overlap = max(0, min(chunk_overlap, chunk_size // 2))
    chunks: list[str] = []
    start = 0
    text_length = len(cleaned)

    while start < text_length:
        end = min(start + chunk_size, text_length)
        if end < text_length:
            # Prefer breaking on whitespace inside the second half of the window.
            split_pos = cleaned.rfind(" ", start + chunk_size // 2, end)
            if split_pos > start:
                end = split_pos

        segment = cleaned[start:end].strip()
        if segment:
            chunks.append(segment)

        if end >= text_length:
            break

        next_start = end - safe_overlap
        if next_start <= start:
            next_start = end
        start = next_start

    return chunks


def estimate_token_count(text: str) -> int:
    """Estimate token count without loading external tokenizers."""
    words = len(text.split())
    return max(1, int(words * 1.3)) if words else 0


def extract_and_chunk_pdf(
    file_path: Path,
    *,
    max_extracted_chars: int | None = None,
) -> ExtractedPDFResult:
    """Extract page-by-page text from a text-based PDF using PyMuPDF.

    Enforces a streaming per-document character ceiling page by page so dense or
    adversarial PDFs fail fast without accumulating excessive memory on 8 GB RAM.
    """
    if not file_path.exists():
        raise PDFExtractionError("Stored PDF file could not be found")

    char_limit = max(
        1,
        int(
            max_extracted_chars
            if max_extracted_chars is not None
            else settings.max_extracted_chars_per_doc
        ),
    )

    try:
        with pymupdf.open(str(file_path)) as pdf_doc:
            if pdf_doc.needs_pass:
                raise PDFExtractionError(
                    "This PDF is password-protected or encrypted and cannot be processed."
                )

            page_count = pdf_doc.page_count
            if page_count <= 0:
                raise PDFExtractionError("This PDF contains zero pages.")

            if page_count > settings.max_pdf_pages:
                raise PDFExtractionError(
                    f"PDF has {page_count} pages, exceeding the {settings.max_pdf_pages}-page limit."
                )

            pages: list[ExtractedPageData] = []
            extracted_pages_count = 0
            scanned_or_empty_pages_count = 0
            running_chunk_index = 0
            running_extracted_chars = 0

            for zero_idx in range(page_count):
                page_number = zero_idx + 1
                page = pdf_doc.load_page(zero_idx)
                cleaned_text = clean_page_text(page.get_text("text") or "")

                running_extracted_chars += len(cleaned_text)
                if running_extracted_chars > char_limit:
                    raise PDFExtractionError(
                        f"Extracted text exceeds the {char_limit:,}-character limit for safe processing."
                    )

                if len(cleaned_text) >= _MIN_EXTRACTED_PAGE_CHARS:
                    extraction_status = "EXTRACTED"
                    extracted_pages_count += 1
                    chunk_texts = split_text_into_chunks(
                        cleaned_text,
                        chunk_size=settings.chunk_size_chars,
                        chunk_overlap=settings.chunk_overlap_chars,
                    )
                    page_chunks: list[ExtractedChunkData] = []
                    for chunk_text_value in chunk_texts:
                        page_chunks.append(
                            ExtractedChunkData(
                                page_number=page_number,
                                chunk_index=running_chunk_index,
                                chunk_text=chunk_text_value,
                                token_count=estimate_token_count(chunk_text_value),
                                metadata={
                                    "page_number": page_number,
                                    "chunking_version": "v1",
                                },
                            )
                        )
                        running_chunk_index += 1
                else:
                    extraction_status = "EMPTY_OR_SCANNED"
                    scanned_or_empty_pages_count += 1
                    page_chunks = []

                pages.append(
                    ExtractedPageData(
                        page_number=page_number,
                        extracted_text=cleaned_text,
                        extraction_method="TEXT",
                        extraction_status=extraction_status,
                        chunks=page_chunks,
                    )
                )
    except PDFExtractionError:
        raise
    except Exception as exc:
        raise PDFExtractionError(f"Failed to read PDF document: {exc}") from exc

    return ExtractedPDFResult(
        page_count=page_count,
        extracted_pages_count=extracted_pages_count,
        scanned_or_empty_pages_count=scanned_or_empty_pages_count,
        pages=pages,
    )
