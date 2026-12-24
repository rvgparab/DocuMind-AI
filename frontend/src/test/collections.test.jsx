import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../context/authContextValue'
import { CollectionsPage } from '../pages/CollectionsPage'
import { collectionService } from '../services/collectionService'
import { documentService } from '../services/documentService'

vi.mock('../services/collectionService', () => ({
  collectionService: {
    listCollections: vi.fn(),
    createCollection: vi.fn(),
    getCollection: vi.fn(),
    updateCollection: vi.fn(),
    deleteCollection: vi.fn(),
    addDocument: vi.fn(),
    removeDocument: vi.fn(),
  },
}))

vi.mock('../services/documentService', () => ({
  documentService: {
    listDocuments: vi.fn(),
    getDocumentPages: vi.fn(),
    getDocumentFileUrl: vi.fn((id) => `/api/v1/documents/${id}/file`),
  },
}))

function LocationDisplay() {
  const loc = useLocation()
  return <div data-testid="location-probe">{`${loc.pathname}${loc.search}`}</div>
}

const SAMPLE_DOCS = [
  {
    id: 'doc-1',
    original_name: 'Architecture_Spec.pdf',
    file_size: 120400,
    page_count: 8,
    processing_status: 'COMPLETED',
    created_at: '2026-12-20T10:00:00Z',
  },
  {
    id: 'doc-2',
    original_name: 'Benchmark_Notes.pdf',
    file_size: 84000,
    page_count: 4,
    processing_status: 'COMPLETED',
    created_at: '2026-12-21T10:00:00Z',
  },
]

const SAMPLE_COLLECTIONS = [
  {
    id: 'col-1',
    name: 'System Architecture',
    description: 'Core architecture and SQLite plans',
    document_count: 1,
    created_at: '2026-12-20T09:00:00Z',
    updated_at: '2026-12-22T12:00:00Z',
  },
  {
    id: 'col-2',
    name: 'Alpha Benchmarks',
    description: '8 GB RAM benchmarks',
    document_count: 3,
    created_at: '2026-12-19T09:00:00Z',
    updated_at: '2026-12-21T12:00:00Z',
  },
]

function renderCollectionsPage(initialEntries = ['/collections']) {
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
        <LocationDisplay />
        <Routes>
          <Route path="/collections" element={<CollectionsPage />} />
          <Route path="/workspace" element={<div>Workspace Mock</div>} />
          <Route path="/reports" element={<div>Reports Mock</div>} />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

describe('CollectionsPage — CRUD, Membership, Sorting & Navigation', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    collectionService.listCollections.mockResolvedValue({
      items: SAMPLE_COLLECTIONS,
      total: 2,
      page: 1,
      page_size: 12,
      total_pages: 1,
    })
    collectionService.getCollection.mockImplementation(async (id) => ({
      id,
      name: id === 'col-1' ? 'System Architecture' : 'Alpha Benchmarks',
      description: 'Core architecture and SQLite plans',
      document_count: 1,
      documents: [SAMPLE_DOCS[0]],
      created_at: '2026-12-20T09:00:00Z',
      updated_at: '2026-12-22T12:00:00Z',
    }))
    documentService.listDocuments.mockResolvedValue({
      items: SAMPLE_DOCS,
      total: 2,
      page: 1,
      page_size: 100,
      total_pages: 1,
    })
    documentService.getDocumentPages.mockResolvedValue([])
  })

  it('restores Collections and Research Reports sidebar links without Phase 7 badges and renders collection details', async () => {
    renderCollectionsPage()

    expect(screen.getAllByRole('link', { name: 'Collections' }).length).toBeGreaterThan(0)
    expect(screen.getAllByRole('link', { name: 'Research Reports' }).length).toBeGreaterThan(0)
    expect(screen.queryByText(/Phase 7/i)).not.toBeInTheDocument()

    const directory = screen.getByRole('region', { name: 'Collections directory' })
    await waitFor(() => {
      expect(within(directory).getByText('System Architecture')).toBeInTheDocument()
      expect(screen.getByText('Architecture_Spec.pdf')).toBeInTheDocument()
    })

    // Sort by Name (A-Z) puts Alpha Benchmarks first in list
    fireEvent.change(screen.getByLabelText('Sort collections'), { target: { value: 'name' } })
    const items = within(directory).getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('Alpha Benchmarks')
  })

  it('creates, renames, adds/removes PDFs, navigates to Workspace/Reports, and safely deletes collections', async () => {
    collectionService.createCollection.mockResolvedValue({
      id: 'col-3',
      name: 'Security Specs',
      description: 'Cookie auth and CSRF notes',
      document_count: 1,
      documents: [SAMPLE_DOCS[1]],
      created_at: '2026-12-23T10:00:00Z',
      updated_at: '2026-12-23T10:00:00Z',
    })
    collectionService.addDocument.mockResolvedValue({
      collection_id: 'col-1',
      document_ids: ['doc-1', 'doc-2'],
      documents: SAMPLE_DOCS,
      document_count: 2,
    })
    collectionService.removeDocument.mockResolvedValue({
      collection_id: 'col-1',
      document_ids: ['doc-1'],
      documents: [SAMPLE_DOCS[0]],
      document_count: 1,
    })
    collectionService.updateCollection.mockResolvedValue({
      id: 'col-1',
      name: 'System Architecture v2',
      description: 'Updated description',
      document_count: 1,
      created_at: '2026-12-20T09:00:00Z',
      updated_at: '2026-12-23T11:00:00Z',
    })
    collectionService.deleteCollection.mockResolvedValue(undefined)

    renderCollectionsPage()
    await waitFor(() => expect(screen.getByText('Architecture_Spec.pdf')).toBeInTheDocument())

    // Create collection flow
    fireEvent.click(screen.getByRole('button', { name: /New Collection/i }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText(/Collection Name/i), {
      target: { value: 'Security Specs' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: /Create Collection/i }))
    await waitFor(() => {
      expect(collectionService.createCollection).toHaveBeenCalledWith({
        name: 'Security Specs',
        description: null,
        documentIds: [],
      })
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    // Open Add PDF picker
    fireEvent.click(screen.getByRole('button', { name: /Add PDF/i }))
    const pickerDialog = await screen.findByRole('dialog')
    await waitFor(() => expect(within(pickerDialog).getByText('Benchmark_Notes.pdf')).toBeInTheDocument())
    fireEvent.click(within(pickerDialog).getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(collectionService.addDocument).toHaveBeenCalled())
    fireEvent.click(within(pickerDialog).getByRole('button', { name: 'Done' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

    // Remove second document
    fireEvent.click(
      screen.getByRole('button', { name: 'Remove Benchmark_Notes.pdf from collection' }),
    )
    await waitFor(() => expect(collectionService.removeDocument).toHaveBeenCalled())

    // Rename active collection
    fireEvent.click(screen.getByRole('button', { name: /Rename/i }))
    const editDialog = await screen.findByRole('dialog')
    fireEvent.change(within(editDialog).getByLabelText(/Collection Name/i), {
      target: { value: 'System Architecture v2' },
    })
    fireEvent.click(within(editDialog).getByRole('button', { name: /Save Changes/i }))
    await waitFor(() => {
      expect(collectionService.updateCollection).toHaveBeenCalled()
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    // Delete active collection with confirmation
    const detailPanel = screen.getByRole('region', { name: 'Collection details' })
    fireEvent.click(within(detailPanel).getByRole('button', { name: /Delete/i }))
    const confirmDialog = await screen.findByRole('dialog')
    expect(confirmDialog).toHaveTextContent(/underlying PDF documents remain safely/i)
    fireEvent.click(within(confirmDialog).getByRole('button', { name: /Delete Collection/i }))
    await waitFor(() => {
      expect(collectionService.deleteCollection).toHaveBeenCalled()
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    // Navigate to Workspace via Ask AI CTA on collection detail
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Ask AI about this collection' })).toBeEnabled(),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Ask AI about this collection' }))
    await waitFor(() => {
      expect(screen.getByTestId('location-probe')).toHaveTextContent('/workspace?collectionId=')
    })
  })
})
