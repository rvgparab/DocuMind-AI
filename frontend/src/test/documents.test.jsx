import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../context/authContextValue'
import { DocumentsPage } from '../pages/DocumentsPage'
import { ApiError } from '../services/apiClient'
import { documentService } from '../services/documentService'

vi.mock('../services/documentService', () => ({
  documentService: {
    listDocuments: vi.fn(),
    uploadDocument: vi.fn(),
    deleteDocument: vi.fn(),
    getDocumentPages: vi.fn(),
    getDocumentFileUrl: vi.fn((id, opts = {}) => `/api/v1/documents/${id}/file${opts.download ? '?download=true' : ''}`),
  },
}))

const SAMPLE_DOCS = [
  {
    id: 'doc-1',
    original_name: 'Quarterly_Financial_Report.pdf',
    file_size: 204800,
    page_count: 12,
    processing_status: 'COMPLETED',
    processing_error: null,
    created_at: '2026-12-20T10:00:00Z',
  },
  {
    id: 'doc-2',
    original_name: 'Broken_Scan.pdf',
    file_size: 51200,
    page_count: null,
    processing_status: 'FAILED',
    processing_error: 'No selectable text detected in PDF.',
    created_at: '2026-12-21T11:30:00Z',
  },
]

function renderDocumentsPage() {
  return render(
    <MemoryRouter initialEntries={['/documents']}>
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
        <DocumentsPage />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

describe('DocumentsPage — List, Filtering, Pagination, Upload & Delete', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    documentService.listDocuments.mockResolvedValue({
      items: SAMPLE_DOCS,
      total: 2,
      page: 1,
      page_size: 20,
      total_pages: 1,
    })
    documentService.getDocumentPages.mockResolvedValue([])
  })

  it('renders document rows, statuses, processing errors, and supports status/search filtering', async () => {
    renderDocumentsPage()

    expect(await screen.findByText('Quarterly_Financial_Report.pdf')).toBeInTheDocument()
    expect(screen.getByText('Broken_Scan.pdf')).toBeInTheDocument()
    expect(screen.getByText('No selectable text detected in PDF.')).toBeInTheDocument()
    expect(screen.getByText('2 documents')).toBeInTheDocument()

    // Status filter triggers immediate API query with status='COMPLETED' and resets page to 1.
    fireEvent.change(screen.getByLabelText('Filter by processing status'), {
      target: { value: 'COMPLETED' },
    })
    await waitFor(() => {
      expect(documentService.listDocuments).toHaveBeenCalledWith(
        expect.objectContaining({
          page: 1,
          pageSize: 20,
          status: 'COMPLETED',
        }),
      )
    })

    // Search input debounces and passes trimmed query to listDocuments.
    fireEvent.change(screen.getByLabelText('Search documents by filename'), {
      target: { value: 'Quarterly' },
    })
    await waitFor(
      () => {
        expect(documentService.listDocuments).toHaveBeenCalledWith(
          expect.objectContaining({
            page: 1,
            search: 'Quarterly',
          }),
        )
      },
      { timeout: 1000 },
    )
  })

  it('navigates paginated document results via Next and Previous controls', async () => {
    documentService.listDocuments.mockImplementation(async ({ page = 1 }) => ({
      items: [
        {
          id: `doc-page-${page}`,
          original_name: `Document_Page_${page}.pdf`,
          file_size: 1024,
          page_count: 3,
          processing_status: 'COMPLETED',
          processing_error: null,
          created_at: '2026-12-20T10:00:00Z',
        },
      ],
      total: 40,
      page,
      page_size: 20,
      total_pages: 2,
    }))

    renderDocumentsPage()
    expect(await screen.findByText('Document_Page_1.pdf')).toBeInTheDocument()

    const paginationNav = screen.getByRole('navigation', { name: 'Documents pagination' })
    const prevBtn = within(paginationNav).getByRole('button', { name: /previous/i })
    const nextBtn = within(paginationNav).getByRole('button', { name: /next/i })
    expect(prevBtn).toBeDisabled()
    expect(nextBtn).toBeEnabled()

    fireEvent.click(nextBtn)
    expect(await screen.findByText('Document_Page_2.pdf')).toBeInTheDocument()
    await waitFor(() => {
      expect(within(paginationNav).getByRole('button', { name: /next/i })).toBeDisabled()
      expect(within(paginationNav).getByRole('button', { name: /previous/i })).toBeEnabled()
    })
  })

  it('validates client uploads, renders progress updates, and enforces 429 cooldown without auto-retrying', async () => {
    let resolveUpload
    documentService.uploadDocument.mockImplementation(
      (_file, onProgress) =>
        new Promise((resolve) => {
          onProgress(65)
          resolveUpload = resolve
        }),
    )

    renderDocumentsPage()
    await screen.findByText('Quarterly_Financial_Report.pdf')

    const fileInput = screen.getByLabelText('Choose PDF file to upload')

    // Reject non-PDF file locally without calling backend.
    const badFile = new File(['hello'], 'notes.txt', { type: 'text/plain' })
    fireEvent.change(fileInput, { target: { files: [badFile] } })
    expect(await screen.findByText('Only PDF files (.pdf) are supported.')).toBeInTheDocument()
    expect(documentService.uploadDocument).not.toHaveBeenCalled()

    // Upload valid PDF and observe live progress status region.
    const pdfFile = new File(['%PDF-1.4 content'], 'architecture.pdf', { type: 'application/pdf' })
    fireEvent.change(fileInput, { target: { files: [pdfFile] } })

    const uploadStatus = await screen.findByRole('status')
    expect(uploadStatus).toHaveAttribute('aria-live', 'polite')
    expect(uploadStatus).toHaveTextContent('Uploading PDF... 65%')

    resolveUpload({ id: 'doc-new' })
    expect(
      await screen.findByText(
        '"architecture.pdf" was uploaded and queued for sequential text extraction.',
      ),
    ).toBeInTheDocument()

    // Trigger HTTP 429 on next upload and confirm cooldown state disables dropzone + button.
    documentService.uploadDocument.mockRejectedValueOnce(
      new ApiError('Too many uploads. Please wait 15 second(s) before trying again.', {
        status: 429,
        errorCode: 'RATE_LIMIT_EXCEEDED',
        retryAfterSeconds: 15,
      }),
    )
    fireEvent.change(fileInput, { target: { files: [pdfFile] } })

    expect(
      await screen.findByText('Too many uploads. Please wait 15 second(s) before trying again.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /wait 15s/i })).toBeDisabled()
    expect(
      screen.getByRole('button', { name: 'Upload PDF file by dropping here or browsing' }),
    ).toHaveAttribute('aria-disabled', 'true')
  })

  it('supports keyboard activation on upload dropzone and safe delete confirmation workflow', async () => {
    documentService.deleteDocument.mockResolvedValue(undefined)

    renderDocumentsPage()
    await screen.findByText('Quarterly_Financial_Report.pdf')

    // Keyboard activation (Enter / Space) opens file chooser.
    const fileInput = screen.getByLabelText('Choose PDF file to upload')
    const inputClickSpy = vi.spyOn(fileInput, 'click')
    const dropzone = screen.getByRole('button', {
      name: 'Upload PDF file by dropping here or browsing',
    })
    fireEvent.keyDown(dropzone, { key: 'Enter' })
    fireEvent.keyDown(dropzone, { key: ' ' })
    expect(inputClickSpy).toHaveBeenCalledTimes(2)

    // Delete modal cancel & confirm flows.
    fireEvent.click(screen.getByRole('button', { name: 'Delete Broken_Scan.pdf' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Delete document?')).toBeInTheDocument()

    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(documentService.deleteDocument).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: 'Delete Broken_Scan.pdf' }))
    const confirmDialog = await screen.findByRole('dialog')
    fireEvent.click(within(confirmDialog).getByRole('button', { name: 'Delete Document' }))

    await waitFor(() => {
      expect(documentService.deleteDocument).toHaveBeenCalledWith('doc-2')
    })
  })
})
