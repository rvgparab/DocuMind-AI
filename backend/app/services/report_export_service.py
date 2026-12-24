"""In-memory multi-page PDF export service for completed research reports using PyMuPDF."""

import html
import io
import re

import pymupdf

from app.schemas.report import ReportDetailData

_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")

_REPORT_CSS = """
body {
  font-family: sans-serif;
  font-size: 10.5pt;
  line-height: 1.48;
  color: #1e293b;
}
h1 {
  font-size: 18pt;
  color: #0f172a;
  margin: 0 0 6pt 0;
}
h2 {
  font-size: 13pt;
  color: #1e1b4b;
  margin: 14pt 0 6pt 0;
  border-bottom: 1pt solid #cbd5e1;
  padding-bottom: 3pt;
}
h3 {
  font-size: 11.5pt;
  color: #0f172a;
  margin: 10pt 0 4pt 0;
}
p {
  margin: 0 0 7pt 0;
}
.meta {
  font-size: 9pt;
  color: #475569;
  margin-bottom: 10pt;
}
.banner-warning {
  background-color: #fef2f2;
  border: 1pt solid #f87171;
  padding: 8pt 10pt;
  margin: 8pt 0 12pt 0;
  color: #991b1b;
  font-size: 9.5pt;
}
.banner-insufficient {
  background-color: #fffbeb;
  border: 1pt solid #f59e0b;
  padding: 7pt 10pt;
  margin: 6pt 0 10pt 0;
  color: #92400e;
  font-size: 9.5pt;
}
.citation-card {
  background-color: #f8fafc;
  border: 0.75pt solid #cbd5e1;
  padding: 6pt 8pt;
  margin: 5pt 0;
  font-size: 9.5pt;
}
.badge-verified {
  color: #065f46;
  font-weight: bold;
}
.badge-review {
  color: #92400e;
  font-weight: bold;
}
.badge-deleted {
  color: #991b1b;
  font-weight: bold;
}
ul {
  margin: 4pt 0 8pt 16pt;
  padding: 0;
}
li {
  margin-bottom: 3pt;
}
"""


def build_safe_pdf_filename(title: str, report_id: str) -> str:
    """Build an ASCII-safe attachment filename free of path separators or control chars."""
    cleaned = _FILENAME_SAFE_RE.sub("-", (title or "").strip()).strip("-.")
    base = cleaned[:64] if cleaned else f"research-report-{report_id[:8]}"
    return f"{base}.pdf"


def _escape(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _badge_markup(status_value: str) -> tuple[str, str]:
    normalized = (status_value or "").upper()
    if normalized == "VERIFIED":
        return "badge-verified", "[VERIFIED]"
    if normalized == "REVIEW_REQUIRED":
        return "badge-review", "[REVIEW REQUIRED]"
    if normalized == "SOURCE_DELETED":
        return "badge-deleted", "[SOURCE DELETED]"
    return "badge-review", f"[{_escape(normalized or 'UNKNOWN')}]"


class ReportExportService:
    """Renders completed research reports into sanitized PDF bytes."""

    @staticmethod
    def build_report_html(report: ReportDetailData) -> str:
        """Build clean, HTML-escaped report markup for PyMuPDF Story pagination."""
        parts: list[str] = [
            f"<p class='meta'>DocuMind AI &middot; Evidence-Grounded Research Report &middot; Report ID: {_escape(report.id)}</p>",
            f"<h1>{_escape(report.title)}</h1>",
            f"<p><strong>Research Question:</strong> {_escape(report.research_question)}</p>",
        ]

        created_text = report.created_at.strftime("%Y-%m-%d %H:%M UTC")
        completed_text = (
            report.completed_at.strftime("%Y-%m-%d %H:%M UTC")
            if report.completed_at is not None
            else "N/A"
        )
        model_text = _escape(report.model_name or "Local RAG")
        parts.append(
            f"<p class='meta'>Created: {_escape(created_text)} &middot; Completed: {_escape(completed_text)} &middot; Model: {model_text}</p>"
        )

        if report.has_deleted_sources and report.deleted_source_warning:
            parts.append(
                f"<div class='banner-warning'><strong>Deleted Source Notice:</strong> {_escape(report.deleted_source_warning)}</div>"
            )

        if report.insufficient_evidence:
            parts.append(
                "<div class='banner-insufficient'><strong>Insufficient Evidence Notice:</strong> "
                "The selected documents did not contain sufficient verifiable evidence to fully answer this research question.</div>"
            )

        parts.append("<h2>Executive Summary</h2>")
        exec_text = report.executive_summary or "No executive summary available."
        parts.append(f"<p>{_escape(exec_text)}</p>")

        if report.evidence_gaps:
            parts.append("<h3>Evidence Gaps</h3><ul>")
            for gap in report.evidence_gaps:
                parts.append(f"<li>{_escape(gap)}</li>")
            parts.append("</ul>")

        parts.append("<h2>Detailed Findings &amp; Citations</h2>")
        if not report.sections:
            parts.append("<p>No findings sections were generated for this report.</p>")
        else:
            for idx, sec in enumerate(report.sections, start=1):
                parts.append(f"<h3>{idx}. {_escape(sec.title)}</h3>")
                if sec.insufficient_evidence:
                    parts.append(
                        "<div class='banner-insufficient'><strong>Insufficient Evidence:</strong> "
                        "No verified claims could be confirmed from the selected sources for this section.</div>"
                    )
                if sec.has_deleted_sources:
                    parts.append(
                        "<div class='banner-warning'><strong>Deleted Source Warning:</strong> "
                        "One or more citations in this section belong to deleted documents and cannot be verified.</div>"
                    )

                parts.append(f"<p>{_escape(sec.summary)}</p>")

                if sec.citations:
                    for cit in sec.citations:
                        badge_cls, badge_label = _badge_markup(cit.verification_status)
                        doc_label = _escape(cit.document_name)
                        page_num = int(cit.page_number)
                        parts.append("<div class='citation-card'>")
                        parts.append(
                            f"<p><span class='{badge_cls}'>{badge_label}</span> "
                            f"<strong>{doc_label}</strong> &middot; Page {page_num}</p>"
                        )
                        if cit.verification_status == "SOURCE_DELETED" or not cit.source_available:
                            parts.append(
                                "<p><em>Source document deleted — quotation removed and citation is no longer verifiable.</em></p>"
                            )
                        elif cit.quoted_text:
                            parts.append(f"<p>&ldquo;{_escape(cit.quoted_text)}&rdquo;</p>")
                        parts.append("</div>")

        parts.append("<h2>Source Documents</h2>")
        if not report.source_documents:
            parts.append("<p>No source documents recorded.</p>")
        else:
            parts.append("<ul>")
            for src in report.source_documents:
                status_note = "Available" if src.source_available else "Deleted (source removed)"
                parts.append(
                    f"<li><strong>{_escape(src.document_name)}</strong> &mdash; {_escape(status_note)}</li>"
                )
            parts.append("</ul>")

        return f"<html><body>{''.join(parts)}</body></html>"

    @staticmethod
    def render_report_pdf(report: ReportDetailData) -> bytes:
        """Render a completed ResearchReport detail payload into PDF-1.7 bytes."""
        html_content = ReportExportService.build_report_html(report)
        buffer = io.BytesIO()
        mediabox = pymupdf.paper_rect("a4")
        content_rect = mediabox + (48, 48, -48, -48)

        story = pymupdf.Story(html=html_content, user_css=_REPORT_CSS)
        writer = pymupdf.DocumentWriter(buffer)
        try:
            story.write(writer, lambda _rect_num, _filled: (mediabox, content_rect, None))
        finally:
            writer.close()

        return buffer.getvalue()
