"""Research report creation, listing, detail, rename, deletion, and PDF export routes."""

import math

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.exceptions import AppException
from app.core.rate_limit import rate_limit_reports
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.report import (
    ReportCreateRequest,
    ReportDetailData,
    ReportListData,
    ReportSummaryData,
    ReportUpdateRequest,
)
from app.services.report_export_service import ReportExportService, build_safe_pdf_filename
from app.services.research_report_service import ResearchReportService

router = APIRouter(prefix="/reports", tags=["Research Reports"])

_VALID_REPORT_STATUSES = {"QUEUED", "GENERATING", "COMPLETED", "FAILED"}


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=APIResponse[ReportSummaryData],
    summary="Queue an evidence-backed research report",
)
def create_report(
    payload: ReportCreateRequest,
    current_user: User = Depends(get_current_user),
    _rate_limit: None = Depends(rate_limit_reports),
    db: Session = Depends(get_db),
) -> APIResponse[ReportSummaryData]:
    """Validate selected completed PDFs or collection and queue sequential generation."""
    report = ResearchReportService.enqueue_report(
        db,
        current_user=current_user,
        title=payload.title,
        research_question=payload.research_question,
        document_ids=payload.document_ids,
        collection_id=payload.collection_id,
    )
    return APIResponse(
        success=True,
        message="Research report queued for generation",
        data=report,
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[ReportListData],
    summary="List research reports owned by the authenticated user",
)
def list_reports(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=255),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[ReportListData]:
    """Return a paginated, searchable list of the current user's research reports."""
    normalized_status: str | None = None
    if status_filter is not None and status_filter.strip():
        candidate = status_filter.strip().upper()
        if candidate not in _VALID_REPORT_STATUSES:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="Invalid report status filter",
            )
        normalized_status = candidate

    items, total = ResearchReportService.list_reports(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        status_filter=normalized_status,
        search=search,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return APIResponse(
        success=True,
        message="Research reports retrieved successfully",
        data=ReportListData(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/{report_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[ReportDetailData],
    summary="Get research report details, sections, and verified citations",
)
def get_report_detail(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[ReportDetailData]:
    """Return structured report findings, source snapshots, and deleted-source warnings."""
    detail = ResearchReportService.get_report_detail(
        db,
        current_user=current_user,
        report_id=report_id,
    )
    return APIResponse(
        success=True,
        message="Research report retrieved successfully",
        data=detail,
    )


@router.patch(
    "/{report_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[ReportSummaryData],
    summary="Rename an owned research report",
)
def rename_report(
    report_id: str,
    payload: ReportUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[ReportSummaryData]:
    """Rename a user-owned research report."""
    updated = ResearchReportService.rename_report(
        db,
        current_user=current_user,
        report_id=report_id,
        title=payload.title,
    )
    return APIResponse(
        success=True,
        message="Research report renamed successfully",
        data=updated,
    )


@router.delete(
    "/{report_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[None],
    summary="Delete an owned research report",
)
def delete_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[None]:
    """Delete an owned research report without modifying underlying documents."""
    ResearchReportService.delete_report(
        db,
        current_user=current_user,
        report_id=report_id,
    )
    return APIResponse(
        success=True,
        message="Research report deleted successfully",
        data=None,
    )


@router.get(
    "/{report_id}/export",
    status_code=status.HTTP_200_OK,
    summary="Export a completed research report as PDF",
)
def export_report(
    report_id: str,
    export_format: str = Query(default="pdf", alias="format"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Render and download a formatted PDF for an owned COMPLETED research report."""
    if export_format.strip().lower() != "pdf":
        raise AppException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            error_code="VALIDATION_ERROR",
            message="Unsupported export format. Supported format: pdf",
        )

    detail = ResearchReportService.get_report_detail(
        db,
        current_user=current_user,
        report_id=report_id,
    )
    if detail.status != "COMPLETED":
        raise AppException(
            status_code=status.HTTP_409_CONFLICT,
            error_code="REPORT_NOT_READY",
            message=(
                "Only completed research reports can be exported "
                f"(current status: {detail.status})"
            ),
        )

    pdf_bytes = ReportExportService.render_report_pdf(detail)
    filename = build_safe_pdf_filename(detail.title, detail.id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
