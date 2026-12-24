import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../context/authContextValue'
import { ReportsPage } from '../pages/ReportsPage'
import { ApiError } from '../services/apiClient'
import { collectionService } from '../services/collectionService'
import { documentService } from '../services/documentService'
import { reportService } from '../services/reportService'

vi.mock('../services/reportService', () => ({
  reportService: {
    listReports: vi.fn(),
    createReport: vi.fn(),
    getReportDetail: vi.fn(),
    renameReport: vi.fn(),
    deleteReport: vi.fn(),
    exportReportPdf: vi.fn(),
  },
}))

vi.mock('../services/collectionService', () => ({
  collectionService: {
    listCollections: vi.fn(),
  },
}))

vi.mock('../services/documentService', () => ({
  documentService: {
    listDocuments: vi.fn(),
    getDocument: vi.fn(),
    getDocumentPages: vi.fn(),
    getDocumentFileUrl: vi.fn((id) => `/api/v1/documents/${id}/file`),
  },
}))

const COMPLETED_REPORT_DETAIL = {
  id: 'rep-1',
  title: 'Architecture & Privacy Synthesis',
  research_question: 'Summarize SQLite storage and deleted-source privacy safeguards.',
  status: 'COMPLETED',
  error_message: null,
  insufficient_evidence: false,
  has_deleted_sources: true,
  deleted_source_count: 1,
  source_document_count: 2,
  model_name: 'qwen2.5:1.5b',
  token_usage: { prompt_tokens: 420, completion_tokens: 180 },
  started_at: '2026-12-23T10:00:05Z',
  completed_at: '2026-12-23T10:01:15Z',
  created_at: '2026-12-23T10:00:00Z',
  updated_at: '2026-12-23T10:01:15Z',
  executive_summary: 'DocuMind uses WAL-mode SQLite and scrubs deleted citations safely.',
  evidence_gaps: [],
  deleted_source_names: ['Removed_Policy.pdf'],
  deleted_source_warning:
    'One or more source documents were deleted after this report was generated. Affected quotations have been removed and deleted-source citations can no longer be verified. Affected sources: Removed_Policy.pdf.',
  source_documents: [
    {
      document_id: 'doc-1',
      document_name: 'Architecture_Spec.pdf',
      source_available: true,
      added_at: '2026-12-23T10:00:00Z',
    },
    {
      document_id: null,
      document_name: 'Removed_Policy.pdf',
      source_available: false,
      added_at: '2026-12-23T10:00:00Z',
    },
  ],
  sections: [
    {
      section_id: 'sec-1',
      title: 'Storage & Vector Design',
      summary: 'SQLite runs in WAL mode with sqlite-vec 384-d embeddings.',
      insufficient_evidence: false,
      has_deleted_sources: true,
      citations: [
        {
          citation_id: 'cit-1',
          report_id: 'rep-1',
          section_id: 'sec-1',
          chunk_id: 'chunk-1',
          document_id: 'doc-1',
          document_name: 'Architecture_Spec.pdf',
          page_number: 2,
          quoted_text: 'SQLite serves as the permanent relational database in WAL mode.',
          verification_status: 'VERIFIED',
          source_available: true,
        },
        {
          citation_id: 'cit-2',
          report_id: 'rep-1',
          section_id: 'sec-1',
          chunk_id: null,
          document_id: null,
          document_name: 'Removed_Policy.pdf',
          page_number: 4,
          quoted_text: null,
          verification_status: 'SOURCE_DELETED',
          source_available: false,
        },
        {
          citation_id: 'cit-3',
          report_id: 'rep-1',
          section_id: 'sec-1',
          chunk_id: 'chunk-2',
          document_id: 'doc-1',
          document_name: 'Architecture_Spec.pdf',
          page_number: 3,
          quoted_text: 'CPU inference uses quantized ONNX weights.',
          verification_status: 'REVIEW_REQUIRED',
          source_available: true,
        },
        {
          citation_id: 'cit-4',
          report_id: 'rep-1',
          section_id: 'sec-1',
          chunk_id: null,
          document_id: 'doc-1',
          document_name: 'Architecture_Spec.pdf',
          page_number: 5,
          quoted_text: null,
          verification_status: 'FAILED',
          source_available: true,
        },
      ],
    },
  ],
}

function renderReportsPage(initialEntries = ['/reports']) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <AuthContext.Provider
        value={{
          user: { id: 'user-1', full_name: 'Alice', email: 'alice@example.com' },
          isAuthenticated: true,
          isInitializing: false,
          sessionExpiredMessage: '',
          clearSessionNotice: vi.fn(),
          logout: vi.fn(),
        }}
      >
        <Routes>
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/workspace" element={<div>Workspace Mock</div>} />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

describe('ReportsPage — Creation, Citations, Deleted-Source Privacy, Export & Lifecycle', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    reportService.listReports.mockResolvedValue({
      items: [COMPLETED_REPORT_DETAIL],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    })
    reportService.getReportDetail.mockResolvedValue(COMPLETED_REPORT_DETAIL)
    collectionService.listCollections.mockResolvedValue({
      items: [{ id: 'col-1', name: 'Architecture Docs', document_count: 2 }],
    })
    documentService.listDocuments.mockResolvedValue({
      items: [
        {
          id: 'doc-1',
          original_name: 'Architecture_Spec.pdf',
          page_count: 8,
          processing_status: 'COMPLETED',
        },
      ],
    })
    documentService.getDocument.mockResolvedValue({
      id: 'doc-1',
      original_name: 'Architecture_Spec.pdf',
      file_size: 120400,
      page_count: 8,
      processing_status: 'COMPLETED',
    })
    documentService.getDocumentPages.mockResolvedValue([])
  })

  it('distinguishes VERIFIED, REVIEW_REQUIRED, FAILED and SOURCE_DELETED citations and protects deleted sources', async () => {
    renderReportsPage()

    await waitFor(() => {
      expect(screen.getByText('Deleted-Source Privacy Notice')).toBeInTheDocument()
      expect(screen.getByText('VERIFIED')).toBeInTheDocument()
      expect(screen.getByText('REVIEW_REQUIRED')).toBeInTheDocument()
      expect(screen.getByText('FAILED')).toBeInTheDocument()
      expect(screen.getByText('SOURCE_DELETED')).toBeInTheDocument()
    })

    // Only VERIFIED and REVIEW_REQUIRED available citations get clickable page jump buttons
    const openPageButtons = screen.getAllByRole('button', { name: /Open PDF Page/i })
    expect(openPageButtons).toHaveLength(2)
    expect(screen.queryByRole('button', { name: 'Open PDF Page 4' })).not.toBeInTheDocument()

    // Jumping to VERIFIED page 2 loads document and opens preview modal
    fireEvent.click(screen.getByRole('button', { name: 'Open PDF Page 2' }))
    await waitFor(() => {
      expect(documentService.getDocument).toHaveBeenCalledWith('doc-1')
      expect(screen.getByRole('dialog')).toHaveTextContent('Jumping to page 2')
    })
  })

  it('queues reports from a collection, handles 429 cooldown, exports PDF, renames, and deletes', async () => {
    window.URL.createObjectURL = vi.fn(() => 'blob:mock-report-pdf')
    window.URL.revokeObjectURL = vi.fn()
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    reportService.exportReportPdf.mockResolvedValue({
      blob: new Blob(['%PDF-1.7'], { type: 'application/pdf' }),
      filename: 'architecture-synthesis.pdf',
    })
    reportService.createReport
      .mockRejectedValueOnce(
        new ApiError('Rate limit exceeded', {
          status: 429,
          errorCode: 'RATE_LIMIT_EXCEEDED',
          retryAfterSeconds: 12,
        }),
      )
      .mockResolvedValueOnce({
        ...COMPLETED_REPORT_DETAIL,
        id: 'rep-2',
        title: 'Collection Report',
        status: 'QUEUED',
      })
    reportService.renameReport.mockResolvedValue({
      ...COMPLETED_REPORT_DETAIL,
      title: 'Renamed Architecture Synthesis',
    })
    reportService.deleteReport.mockResolvedValue(undefined)

    renderReportsPage(['/reports?collectionId=col-1'])

    // Pre-opens CreateReportModal in Collection mode when coming from /collections
    const modal = await screen.findByRole('dialog')
    fireEvent.change(within(modal).getByLabelText(/Report Title/i), {
      target: { value: 'Collection Report' },
    })
    fireEvent.change(within(modal).getByLabelText(/Research Question/i), {
      target: { value: 'Summarize architectural tradeoffs across the collection.' },
    })
    fireEvent.click(within(modal).getByRole('button', { name: /Queue Research Report/i }))

    await waitFor(() => {
      expect(modal).toHaveTextContent(/Try again in 12 second\(s\)/i)
    })

    fireEvent.click(within(modal).getByRole('button', { name: 'Cancel' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

    // Trigger real PDF export
    fireEvent.click(screen.getByRole('button', { name: /Export PDF/i }))
    await waitFor(() => {
      expect(reportService.exportReportPdf).toHaveBeenCalledWith('rep-1')
    })

    // Rename report
    fireEvent.click(screen.getByRole('button', { name: /Rename/i }))
    const renameDialog = await screen.findByRole('dialog')
    fireEvent.change(within(renameDialog).getByLabelText(/Report Title/i), {
      target: { value: 'Renamed Architecture Synthesis' },
    })
    fireEvent.click(within(renameDialog).getByRole('button', { name: /Save Title/i }))
    await waitFor(() => {
      expect(reportService.renameReport).toHaveBeenCalledWith(
        'rep-1',
        'Renamed Architecture Synthesis',
      )
    })

    // Delete report
    const readerPanel = screen.getByRole('region', { name: 'Research report reader' })
    fireEvent.click(within(readerPanel).getByRole('button', { name: /Delete/i }))
    const confirmDialog = await screen.findByRole('dialog')
    fireEvent.click(within(confirmDialog).getByRole('button', { name: /Delete Report/i }))
    await waitFor(() => expect(reportService.deleteReport).toHaveBeenCalledWith('rep-1'))
  })
})
