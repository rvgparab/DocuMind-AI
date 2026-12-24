import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../context/authContextValue'
import { WorkspacePage } from '../pages/WorkspacePage'
import { ApiError } from '../services/apiClient'
import { chatService } from '../services/chatService'
import { documentService } from '../services/documentService'

vi.mock('../services/chatService', () => ({
  chatService: {
    listConversations: vi.fn(),
    createConversation: vi.fn(),
    getConversation: vi.fn(),
    updateConversation: vi.fn(),
    deleteConversation: vi.fn(),
    attachDocuments: vi.fn(),
    detachDocument: vi.fn(),
    listMessages: vi.fn(),
    askQuestion: vi.fn(),
  },
}))

vi.mock('../services/documentService', () => ({
  documentService: {
    listDocuments: vi.fn(),
    getDocumentPages: vi.fn(),
    getDocumentFileUrl: vi.fn((id) => `/api/v1/documents/${id}/file`),
  },
}))

function deferred() {
  let resolve
  let reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

const COMPLETED_DOCS = [
  {
    id: 'doc-1',
    original_name: 'Policy_Handbook.pdf',
    page_count: 10,
    file_size: 4096,
    processing_status: 'COMPLETED',
    created_at: '2026-12-20T09:00:00Z',
  },
]

const CONVERSATIONS = [
  {
    id: 'conv-1',
    title: 'First Thread',
    document_ids: ['doc-1'],
    updated_at: '2026-12-21T10:00:00Z',
  },
  {
    id: 'conv-2',
    title: 'Second Thread',
    document_ids: ['doc-1'],
    updated_at: '2026-12-21T09:00:00Z',
  },
]

function renderWorkspace() {
  return render(
    <MemoryRouter initialEntries={['/workspace']}>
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
        <WorkspacePage />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

describe('WorkspacePage — Conversations, Citations & Stale Request Safety', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    documentService.listDocuments.mockResolvedValue({
      items: COMPLETED_DOCS,
      total: 1,
      page: 1,
      page_size: 50,
      total_pages: 1,
    })
    documentService.getDocumentPages.mockResolvedValue([])
    chatService.listConversations.mockResolvedValue({
      items: CONVERSATIONS,
      total: 2,
      page: 1,
      page_size: 25,
      total_pages: 1,
    })
  })

  it('prevents stale conversation responses from overwriting the active thread during fast switching', async () => {
    const conv1Detail = deferred()
    const conv1Msgs = deferred()

    chatService.getConversation.mockImplementation((id) => {
      if (id === 'conv-1') return conv1Detail.promise
      return Promise.resolve({
        id: 'conv-2',
        title: 'Second Thread',
        attached_documents: COMPLETED_DOCS,
      })
    })
    chatService.listMessages.mockImplementation((id) => {
      if (id === 'conv-1') return conv1Msgs.promise
      return Promise.resolve({
        items: [
          {
            message_id: 'msg-2',
            conversation_id: 'conv-2',
            role: 'ASSISTANT',
            content: 'Fresh answer from Second Thread.',
            insufficient_evidence: false,
            citations: [],
            created_at: '2026-12-21T09:05:00Z',
          },
        ],
        total: 1,
        page: 1,
        page_size: 50,
        total_pages: 1,
      })
    })

    renderWorkspace()

    expect(await screen.findByRole('button', { name: /^First Thread/i })).toBeInTheDocument()
    await waitFor(() => expect(chatService.getConversation).toHaveBeenCalledTimes(1))
    const firstSignal = chatService.getConversation.mock.calls[0][1]?.signal
    expect(firstSignal).toBeDefined()

    // Switch immediately to Second Thread while First Thread requests are still in flight.
    fireEvent.click(screen.getByRole('button', { name: /^Second Thread/i }))
    expect(firstSignal.aborted).toBe(true)
    expect(await screen.findByText('Fresh answer from Second Thread.')).toBeInTheDocument()

    // Late resolution of conv-1 must NOT overwrite conv-2's active conversation messages.
    conv1Detail.resolve({
      id: 'conv-1',
      title: 'First Thread',
      attached_documents: [],
    })
    conv1Msgs.resolve({
      items: [
        {
          message_id: 'msg-stale',
          conversation_id: 'conv-1',
          role: 'ASSISTANT',
          content: 'STALE LEAKED MESSAGE FROM CONV 1',
          insufficient_evidence: false,
          citations: [],
          created_at: '2026-12-21T10:05:00Z',
        },
      ],
      total: 1,
      page: 1,
      page_size: 50,
      total_pages: 1,
    })

    await waitFor(() => {
      expect(screen.getByText('Fresh answer from Second Thread.')).toBeInTheDocument()
    })
    expect(screen.queryByText('STALE LEAKED MESSAGE FROM CONV 1')).not.toBeInTheDocument()
  })

  it('renders citations, SOURCE_DELETED redaction, insufficient evidence, and citation inspection', async () => {
    chatService.getConversation.mockResolvedValue({
      id: 'conv-1',
      title: 'First Thread',
      attached_documents: COMPLETED_DOCS,
    })
    chatService.listMessages.mockResolvedValue({
      items: [
        {
          message_id: 'msg-a1',
          conversation_id: 'conv-1',
          role: 'ASSISTANT',
          content: 'Annual leave is 20 days per year.',
          insufficient_evidence: false,
          citations: [
            {
              citation_id: 'cit-1',
              document_id: 'doc-1',
              document_name: 'Policy_Handbook.pdf',
              page_number: 4,
              quoted_text: 'Full-time staff receive 20 days of annual leave.',
              verification_status: 'VERIFIED',
              source_available: true,
            },
            {
              citation_id: 'cit-2',
              document_id: null,
              document_name: 'Removed_Memo.pdf',
              page_number: 2,
              quoted_text: null,
              verification_status: 'SOURCE_DELETED',
              source_available: false,
            },
          ],
          created_at: '2026-12-21T10:01:00Z',
        },
        {
          message_id: 'msg-a2',
          conversation_id: 'conv-1',
          role: 'ASSISTANT',
          content: 'I could not find revenue projections in the attached files.',
          insufficient_evidence: true,
          citations: [],
          created_at: '2026-12-21T10:02:00Z',
        },
      ],
      total: 2,
      page: 1,
      page_size: 50,
      total_pages: 1,
    })

    renderWorkspace()

    // Latest message (insufficient_evidence) is auto-selected initially.
    expect(await screen.findByText('Insufficient supporting evidence')).toBeInTheDocument()
    expect(screen.getByText('No verified citations')).toBeInTheDocument()

    // Inspect sources on msg-a1 using accessible button instead of non-semantic card click.
    const inspectBtn = screen.getByRole('button', { name: 'Inspect sources (2)' })
    fireEvent.click(inspectBtn)
    expect(screen.getByRole('button', { name: 'Viewing sources' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )

    expect(
      await screen.findByText(/Full-time staff receive 20 days of annual leave\./),
    ).toBeInTheDocument()
    expect(screen.getByText('VERIFIED')).toBeInTheDocument()
    expect(screen.getByText('SOURCE_DELETED')).toBeInTheDocument()
    expect(
      screen.getByText(/Source document deleted\. Original passage and PDF preview are no longer available\./),
    ).toBeInTheDocument()

    // Open PDF Page 4 opens the DocumentPreviewModal for Policy_Handbook.pdf.
    fireEvent.click(screen.getByRole('button', { name: /Open PDF Page 4/i }))
    const modal = await screen.findByRole('dialog')
    expect(within(modal).getByText('Policy_Handbook.pdf')).toBeInTheDocument()
  })

  it('validates question input, submits grounded questions, and handles 429 cooldown and error retry states', async () => {
    chatService.getConversation.mockResolvedValue({
      id: 'conv-1',
      title: 'First Thread',
      attached_documents: COMPLETED_DOCS,
    })
    chatService.listMessages.mockRejectedValueOnce(new Error('Messages temporarily unavailable'))
    chatService.listMessages.mockResolvedValueOnce({
      items: [],
      total: 0,
      page: 1,
      page_size: 50,
      total_pages: 0,
    })

    renderWorkspace()

    // Message error state offers Try Again button.
    expect(await screen.findByText('Messages temporarily unavailable')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }))

    expect(await screen.findByText('Ask grounded questions about your PDFs')).toBeInTheDocument()

    // Whitespace-only input keeps Ask button disabled.
    const textarea = screen.getByLabelText('Ask a question about selected documents')
    const askButton = screen.getByRole('button', { name: 'Send question' })
    fireEvent.change(textarea, { target: { value: '   ' } })
    expect(askButton).toBeDisabled()

    // Successful question appends turns and clears input.
    chatService.askQuestion.mockResolvedValueOnce({
      conversation_id: 'conv-1',
      user_message_id: 'u-1',
      message_id: 'a-1',
      answer: 'The policy mandates MFA for all accounts.',
      insufficient_evidence: false,
      model_name: 'qwen2.5:1.5b',
      citations: [],
    })

    fireEvent.change(textarea, { target: { value: 'What does it say about MFA?' } })
    expect(askButton).toBeEnabled()
    fireEvent.click(askButton)

    expect(await screen.findByText('The policy mandates MFA for all accounts.')).toBeInTheDocument()
    expect(textarea).toHaveValue('')

    // HTTP 429 triggers cooldown on QuestionInput.
    chatService.askQuestion.mockRejectedValueOnce(
      new ApiError('Too many requests. Please wait 9 second(s) before trying again.', {
        status: 429,
        errorCode: 'RATE_LIMIT_EXCEEDED',
        retryAfterSeconds: 9,
      }),
    )
    fireEvent.change(textarea, { target: { value: 'Follow-up question' } })
    fireEvent.click(askButton)

    expect(
      await screen.findByText(
        'Too many requests. Please wait 9 second(s) before trying again.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Send question' })).toHaveTextContent('Wait 9s')
    expect(screen.getByRole('button', { name: 'Send question' })).toBeDisabled()
  })
})
