import { BookOpen, FolderKanban, MessageSquareText, RefreshCw } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { DocumentPreviewModal } from '../components/documents/DocumentPreviewModal'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { ChatMessageList } from '../components/workspace/ChatMessageList'
import { CitationsPanel } from '../components/workspace/CitationsPanel'
import { ConversationSidebar } from '../components/workspace/ConversationSidebar'
import { DocumentSelectorPanel } from '../components/workspace/DocumentSelectorPanel'
import { QuestionInput } from '../components/workspace/QuestionInput'
import { useRateLimitCooldown } from '../hooks/useRateLimitCooldown'
import { AppLayout } from '../layouts/AppLayout'
import { chatService } from '../services/chatService'
import { collectionService } from '../services/collectionService'
import { documentService } from '../services/documentService'

const CONVERSATIONS_PAGE_SIZE = 25
const COMPLETED_DOCS_PAGE_SIZE = 50
const MESSAGES_PAGE_SIZE = 50

function mergeUniqueById(existing, incoming, key = 'id') {
  const seen = new Set(existing.map((item) => item[key]))
  const additions = incoming.filter((item) => !seen.has(item[key]))
  return [...existing, ...additions]
}

export function WorkspacePage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedDocId = searchParams.get('documentId') || ''
  const requestedCollectionId = searchParams.get('collectionId') || ''

  const [loadedCollection, setLoadedCollection] = useState(null)

  const [conversations, setConversations] = useState([])
  const [conversationsPage, setConversationsPage] = useState(1)
  const [conversationsTotalPages, setConversationsTotalPages] = useState(0)
  const [isLoadingConversations, setIsLoadingConversations] = useState(true)
  const [isLoadingMoreConversations, setIsLoadingMoreConversations] = useState(false)
  const [conversationsError, setConversationsError] = useState('')
  const [activeConversationId, setActiveConversationId] = useState(null)

  const [completedDocuments, setCompletedDocuments] = useState([])
  const [docsPage, setDocsPage] = useState(1)
  const [docsTotalPages, setDocsTotalPages] = useState(0)
  const [isLoadingDocs, setIsLoadingDocs] = useState(true)
  const [isLoadingMoreDocs, setIsLoadingMoreDocs] = useState(false)

  const [attachedDocuments, setAttachedDocuments] = useState([])
  const [messages, setMessages] = useState([])
  const [oldestLoadedMessagePage, setOldestLoadedMessagePage] = useState(1)
  const [isLoadingMessages, setIsLoadingMessages] = useState(false)
  const [isLoadingOlderMessages, setIsLoadingOlderMessages] = useState(false)
  const [messagesError, setMessagesError] = useState('')
  const [selectedMessageId, setSelectedMessageId] = useState(null)

  const [questionText, setQuestionText] = useState('')
  const [isCreatingConversation, setIsCreatingConversation] = useState(false)
  const [isMutatingConversation, setIsMutatingConversation] = useState(false)
  const [isUpdatingScope, setIsUpdatingScope] = useState(false)
  const [isAsking, setIsAsking] = useState(false)
  const [actionError, setActionError] = useState('')
  const { secondsRemaining: askCooldownSeconds, triggerCooldown: triggerAskCooldown } =
    useRateLimitCooldown()

  const [mobilePane, setMobilePane] = useState('chat')
  const [previewState, setPreviewState] = useState({ document: null, initialPage: null })

  const conversationsReqIdRef = useRef(0)
  const docsReqIdRef = useRef(0)
  const workspaceReqIdRef = useRef(0)
  const activeConversationIdRef = useRef(null)
  const workspaceAbortRef = useRef(null)

  useEffect(() => {
    activeConversationIdRef.current = activeConversationId
  }, [activeConversationId])

  const activeConversation = useMemo(
    () => conversations.find((c) => c.id === activeConversationId) || null,
    [conversations, activeConversationId],
  )

  const attachedDocumentIds = useMemo(
    () => attachedDocuments.map((doc) => doc.id),
    [attachedDocuments],
  )

  const selectedMessage = useMemo(() => {
    if (!messages.length) return null
    if (selectedMessageId) {
      const explicit = messages.find(
        (m) => m.message_id === selectedMessageId && m.role === 'ASSISTANT',
      )
      if (explicit) return explicit
    }
    for (let idx = messages.length - 1; idx >= 0; idx -= 1) {
      if (messages[idx].role === 'ASSISTANT') {
        return messages[idx]
      }
    }
    return null
  }, [messages, selectedMessageId])

  const selectConversation = useCallback((nextId) => {
    setActiveConversationId((prevId) => {
      if (prevId !== nextId) {
        setAttachedDocuments([])
        setMessages([])
        setSelectedMessageId(null)
        setOldestLoadedMessagePage(1)
        setMessagesError('')
        setIsLoadingMessages(Boolean(nextId))
      }
      return nextId
    })
  }, [])

  const loadCompletedDocuments = useCallback(async ({ page = 1, append = false, signal } = {}) => {
    const reqId = ++docsReqIdRef.current
    if (append) {
      setIsLoadingMoreDocs(true)
    } else {
      setIsLoadingDocs(true)
    }

    try {
      const result = await documentService.listDocuments({
        page,
        pageSize: COMPLETED_DOCS_PAGE_SIZE,
        status: 'COMPLETED',
        signal,
      })
      if (reqId !== docsReqIdRef.current) {
        return
      }
      const items = result?.items || []
      setCompletedDocuments((prev) => (append ? mergeUniqueById(prev, items, 'id') : items))
      setDocsPage(result?.page ?? page)
      setDocsTotalPages(result?.total_pages ?? 0)
    } catch (err) {
      if (err?.name === 'AbortError' || reqId !== docsReqIdRef.current) {
        return
      }
      if (!append) {
        setCompletedDocuments([])
      }
    } finally {
      if (reqId === docsReqIdRef.current) {
        setIsLoadingDocs(false)
        setIsLoadingMoreDocs(false)
      }
    }
  }, [])

  const loadConversations = useCallback(async ({ page = 1, append = false, signal } = {}) => {
    const reqId = ++conversationsReqIdRef.current
    if (append) {
      setIsLoadingMoreConversations(true)
    } else {
      setIsLoadingConversations(true)
      setConversationsError('')
    }

    try {
      const result = await chatService.listConversations({
        page,
        pageSize: CONVERSATIONS_PAGE_SIZE,
        signal,
      })
      if (reqId !== conversationsReqIdRef.current) {
        return
      }
      const items = result?.items || []
      setConversations((prev) => (append ? mergeUniqueById(prev, items, 'id') : items))
      setConversationsPage(result?.page ?? page)
      setConversationsTotalPages(result?.total_pages ?? 0)
      setConversationsError('')

      if (!append) {
        setActiveConversationId((prevId) => {
          if (prevId && items.some((c) => c.id === prevId)) {
            return prevId
          }
          const nextId = items[0]?.id || null
          if (nextId !== prevId) {
            setAttachedDocuments([])
            setMessages([])
            setSelectedMessageId(null)
            setOldestLoadedMessagePage(1)
            setMessagesError('')
            setIsLoadingMessages(Boolean(nextId))
          }
          return nextId
        })
      }
    } catch (err) {
      if (err?.name === 'AbortError' || reqId !== conversationsReqIdRef.current) {
        return
      }
      if (!append) {
        setConversationsError(err.message || 'Unable to load conversations.')
      } else {
        setActionError(err.message || 'Unable to load additional conversations.')
      }
    } finally {
      if (reqId === conversationsReqIdRef.current) {
        setIsLoadingConversations(false)
        setIsLoadingMoreConversations(false)
      }
    }
  }, [])

  const loadConversationWorkspace = useCallback(async (conversationId) => {
    if (workspaceAbortRef.current) {
      workspaceAbortRef.current.abort()
      workspaceAbortRef.current = null
    }

    if (!conversationId) {
      setAttachedDocuments([])
      setMessages([])
      setSelectedMessageId(null)
      setOldestLoadedMessagePage(1)
      setMessagesError('')
      setIsLoadingMessages(false)
      return
    }

    const controller = new AbortController()
    workspaceAbortRef.current = controller
    const reqId = ++workspaceReqIdRef.current

    try {
      const [detail, firstPage] = await Promise.all([
        chatService.getConversation(conversationId, { signal: controller.signal }),
        chatService.listMessages(conversationId, {
          page: 1,
          pageSize: MESSAGES_PAGE_SIZE,
          signal: controller.signal,
        }),
      ])

      if (
        controller.signal.aborted ||
        reqId !== workspaceReqIdRef.current ||
        conversationId !== activeConversationIdRef.current
      ) {
        return
      }

      let activePageData = firstPage
      let loadedPageNumber = firstPage?.page ?? 1
      const totalMessagePages = firstPage?.total_pages ?? 0

      // Backend orders messages chronologically (oldest first), so load the newest page initially.
      if (totalMessagePages > 1) {
        activePageData = await chatService.listMessages(conversationId, {
          page: totalMessagePages,
          pageSize: MESSAGES_PAGE_SIZE,
          signal: controller.signal,
        })
        if (
          controller.signal.aborted ||
          reqId !== workspaceReqIdRef.current ||
          conversationId !== activeConversationIdRef.current
        ) {
          return
        }
        loadedPageNumber = activePageData?.page ?? totalMessagePages
      }

      const loadedMessages = activePageData?.items || []
      setAttachedDocuments(detail?.attached_documents || [])
      setMessages(loadedMessages)
      setOldestLoadedMessagePage(loadedPageNumber)

      let latestAssistantId = null
      for (let idx = loadedMessages.length - 1; idx >= 0; idx -= 1) {
        if (loadedMessages[idx].role === 'ASSISTANT') {
          latestAssistantId = loadedMessages[idx].message_id
          break
        }
      }
      setSelectedMessageId(latestAssistantId)
      setMessagesError('')
    } catch (err) {
      if (
        err?.name === 'AbortError' ||
        reqId !== workspaceReqIdRef.current ||
        conversationId !== activeConversationIdRef.current
      ) {
        return
      }
      setMessagesError(err.message || 'Unable to load conversation messages.')
    } finally {
      if (reqId === workspaceReqIdRef.current) {
        setIsLoadingMessages(false)
      }
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    Promise.resolve().then(() => {
      if (!active) return
      loadConversations({ page: 1, append: false, signal: controller.signal })
      loadCompletedDocuments({ page: 1, append: false, signal: controller.signal })
    })
    return () => {
      active = false
      controller.abort()
    }
  }, [loadConversations, loadCompletedDocuments])

  useEffect(() => {
    if (!requestedCollectionId) {
      return undefined
    }
    const controller = new AbortController()
    let active = true
    collectionService
      .getCollection(requestedCollectionId, { signal: controller.signal })
      .then((data) => {
        if (active) {
          setLoadedCollection(data)
        }
      })
      .catch((err) => {
        if (active && err?.name !== 'AbortError') {
          setLoadedCollection(null)
        }
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [requestedCollectionId])

  const requestedCollection = useMemo(
    () =>
      requestedCollectionId && loadedCollection?.id === requestedCollectionId
        ? loadedCollection
        : null,
    [requestedCollectionId, loadedCollection],
  )

  useEffect(() => {
    let active = true
    Promise.resolve().then(() => {
      if (active) {
        loadConversationWorkspace(activeConversationId)
      }
    })
    return () => {
      active = false
      if (workspaceAbortRef.current) {
        workspaceAbortRef.current.abort()
      }
    }
  }, [activeConversationId, loadConversationWorkspace])

  async function handleLoadOlderMessages() {
    if (!activeConversationId || oldestLoadedMessagePage <= 1 || isLoadingOlderMessages) {
      return
    }
    const targetConversationId = activeConversationId
    const targetPage = oldestLoadedMessagePage - 1
    setIsLoadingOlderMessages(true)
    try {
      const olderData = await chatService.listMessages(targetConversationId, {
        page: targetPage,
        pageSize: MESSAGES_PAGE_SIZE,
      })
      if (targetConversationId !== activeConversationIdRef.current) {
        return
      }
      const olderItems = olderData?.items || []
      setMessages((prev) => mergeUniqueById(olderItems, prev, 'message_id'))
      setOldestLoadedMessagePage(targetPage)
    } catch (err) {
      setActionError(err.message || 'Unable to load earlier messages.')
    } finally {
      setIsLoadingOlderMessages(false)
    }
  }

  const requestedCollectionCompletedIds = useMemo(() => {
    if (!requestedCollection?.documents) return []
    return requestedCollection.documents
      .filter((doc) => doc.processing_status === 'COMPLETED')
      .map((doc) => doc.id)
  }, [requestedCollection])

  async function handleCreateConversation(title, initialDocumentIds = null) {
    setIsCreatingConversation(true)
    setActionError('')
    try {
      const preselected =
        initialDocumentIds !== null
          ? initialDocumentIds
          : requestedCollectionId && requestedCollectionCompletedIds.length > 0
            ? requestedCollectionCompletedIds
            : requestedDocId && completedDocuments.some((d) => d.id === requestedDocId)
              ? [requestedDocId]
              : []
      const created = await chatService.createConversation({
        title,
        documentIds: preselected,
      })
      if (requestedDocId || requestedCollectionId) {
        setSearchParams({}, { replace: true })
      }
      setConversations((prev) => [created, ...prev.filter((c) => c.id !== created.id)])
      selectConversation(created.id)
      setMobilePane('chat')
      return created
    } catch (err) {
      setActionError(err.message || 'Unable to create conversation.')
      return null
    } finally {
      setIsCreatingConversation(false)
    }
  }

  async function handleRenameConversation(conversationId, newTitle) {
    setIsMutatingConversation(true)
    setActionError('')
    try {
      const updated = await chatService.updateConversation(conversationId, {
        title: newTitle,
      })
      setConversations((prev) =>
        prev.map((c) =>
          c.id === conversationId
            ? {
                ...c,
                title: updated.title,
                updated_at: updated.updated_at,
              }
            : c,
        ),
      )
      return updated
    } catch (err) {
      setActionError(err.message || 'Unable to rename conversation.')
      return null
    } finally {
      setIsMutatingConversation(false)
    }
  }

  async function handleDeleteConversation(conversationId) {
    setIsMutatingConversation(true)
    setActionError('')
    try {
      await chatService.deleteConversation(conversationId)
      const remaining = conversations.filter((c) => c.id !== conversationId)
      setConversations(remaining)
      if (activeConversationId === conversationId) {
        const nextId = remaining[0]?.id || null
        selectConversation(nextId)
      }
    } catch (err) {
      setActionError(err.message || 'Unable to delete conversation.')
    } finally {
      setIsMutatingConversation(false)
    }
  }

  async function handleToggleDocument(documentId, shouldAttach) {
    if (!activeConversationId) return
    setIsUpdatingScope(true)
    setActionError('')
    try {
      const result = shouldAttach
        ? await chatService.attachDocuments(activeConversationId, [documentId])
        : await chatService.detachDocument(activeConversationId, documentId)

      const updatedDocs = result?.attached_documents || []
      const updatedIds = result?.document_ids || []
      setAttachedDocuments(updatedDocs)
      setConversations((prev) =>
        prev.map((c) =>
          c.id === activeConversationId ? { ...c, document_ids: updatedIds } : c,
        ),
      )
    } catch (err) {
      setActionError(err.message || 'Unable to update selected documents.')
    } finally {
      setIsUpdatingScope(false)
    }
  }

  async function handleDetachAll() {
    if (!activeConversationId) return
    setIsUpdatingScope(true)
    setActionError('')
    try {
      const updated = await chatService.updateConversation(activeConversationId, {
        documentIds: [],
      })
      setAttachedDocuments(updated?.attached_documents || [])
      setConversations((prev) =>
        prev.map((c) =>
          c.id === activeConversationId
            ? { ...c, document_ids: updated?.document_ids || [] }
            : c,
        ),
      )
    } catch (err) {
      setActionError(err.message || 'Unable to clear attached documents.')
    } finally {
      setIsUpdatingScope(false)
    }
  }

  async function handleAskQuestion(event) {
    event?.preventDefault?.()
    if (!activeConversationId || askCooldownSeconds > 0) return
    const targetConversationId = activeConversationId
    const trimmed = questionText.trim()
    if (!trimmed) return

    setIsAsking(true)
    setActionError('')
    try {
      const result = await chatService.askQuestion(targetConversationId, trimmed)
      const nowIso = new Date().toISOString()

      if (targetConversationId === activeConversationIdRef.current) {
        const userTurn = {
          message_id: result.user_message_id,
          conversation_id: result.conversation_id,
          role: 'USER',
          content: trimmed,
          insufficient_evidence: false,
          model_name: null,
          token_usage: null,
          citations: [],
          created_at: nowIso,
        }
        const assistantTurn = {
          message_id: result.message_id,
          conversation_id: result.conversation_id,
          role: 'ASSISTANT',
          content: result.answer,
          insufficient_evidence: Boolean(result.insufficient_evidence),
          model_name: result.model_name ?? null,
          token_usage: result.token_usage ?? null,
          citations: result.citations || [],
          created_at: nowIso,
        }

        setMessages((prev) => [...prev, userTurn, assistantTurn])
        setSelectedMessageId(assistantTurn.message_id)
        setQuestionText('')
      }

      setConversations((prev) => {
        const updatedList = prev.map((c) =>
          c.id === targetConversationId ? { ...c, updated_at: nowIso } : c,
        )
        updatedList.sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at))
        return updatedList
      })
    } catch (err) {
      if (err?.status === 429 && err.retryAfterSeconds) {
        triggerAskCooldown(err.retryAfterSeconds)
      }
      setActionError(err.message || 'Unable to generate an answer right now.')
    } finally {
      setIsAsking(false)
    }
  }

  async function handleOpenCitationPdf(citation) {
    if (
      !citation ||
      citation.verification_status === 'SOURCE_DELETED' ||
      !citation.source_available ||
      !citation.document_id
    ) {
      return
    }

    const existing =
      attachedDocuments.find((d) => d.id === citation.document_id) ||
      completedDocuments.find((d) => d.id === citation.document_id)

    if (existing) {
      setPreviewState({ document: existing, initialPage: citation.page_number })
      return
    }

    try {
      const fetched = await documentService.getDocument(citation.document_id)
      setPreviewState({ document: fetched, initialPage: citation.page_number })
    } catch (err) {
      setActionError(err.message || 'Unable to open the cited PDF document.')
    }
  }

  const requestedDoc = useMemo(
    () => completedDocuments.find((d) => d.id === requestedDocId) || null,
    [completedDocuments, requestedDocId],
  )

  return (
    <AppLayout>
      <div className="mx-auto flex min-h-[calc(100vh-8rem)] max-w-7xl flex-col gap-3 lg:h-[calc(100vh-7.5rem)]">
        {/* Top bar + Mobile pane tabs */}
        <div className="glass-panel flex flex-wrap items-center justify-between gap-2 rounded-2xl px-4 py-2.5">
          <div className="min-w-0">
            <h2 className="truncate text-base font-semibold text-white">
              {activeConversation ? activeConversation.title : 'AI Workspace'}
            </h2>
            <p className="text-xs text-slate-400">
              {activeConversation
                ? `${attachedDocuments.length} attached document(s) · Evidence-grounded Q&A`
                : 'Select or create a conversation to begin'}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {requestedCollection && requestedCollectionCompletedIds.length > 0 && (
              <Button
                size="sm"
                variant="primary"
                isLoading={isCreatingConversation}
                onClick={() =>
                  handleCreateConversation(
                    `Collection: ${requestedCollection.name}`,
                    requestedCollectionCompletedIds,
                  )
                }
              >
                <FolderKanban className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="max-w-52 truncate">
                  Chat about {requestedCollection.name} ({requestedCollectionCompletedIds.length})
                </span>
              </Button>
            )}

            {requestedDoc && (
              <Button
                size="sm"
                variant="primary"
                isLoading={isCreatingConversation}
                onClick={() =>
                  handleCreateConversation(`Review: ${requestedDoc.original_name}`, [
                    requestedDoc.id,
                  ])
                }
              >
                <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="max-w-44 truncate">
                  Chat about {requestedDoc.original_name}
                </span>
              </Button>
            )}

            <Button
              size="sm"
              variant="secondary"
              onClick={() => {
                setIsLoadingMessages(Boolean(activeConversationId))
                setMessagesError('')
                loadConversations({ page: 1, append: false })
                loadCompletedDocuments({ page: 1, append: false })
                if (activeConversationId) {
                  loadConversationWorkspace(activeConversationId)
                }
              }}
              aria-label="Refresh workspace"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Refresh</span>
            </Button>

            {/* Mobile pane switch */}
            <div
              role="tablist"
              aria-label="Workspace panels"
              className="flex items-center rounded-xl border border-slate-800 bg-slate-950/80 p-0.5 lg:hidden"
            >
              <button
                type="button"
                role="tab"
                aria-selected={mobilePane === 'sidebar'}
                onClick={() => setMobilePane('sidebar')}
                className={`inline-flex min-h-[36px] items-center gap-1 rounded-lg px-2.5 py-2 text-xs font-medium cursor-pointer ${
                  mobilePane === 'sidebar'
                    ? 'border border-cyan-400/30 bg-cyan-500/15 text-cyan-200'
                    : 'text-slate-400'
                }`}
              >
                <FolderKanban className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Threads</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mobilePane === 'chat'}
                onClick={() => setMobilePane('chat')}
                className={`inline-flex min-h-[36px] items-center gap-1 rounded-lg px-2.5 py-2 text-xs font-medium cursor-pointer ${
                  mobilePane === 'chat'
                    ? 'border border-cyan-400/30 bg-cyan-500/15 text-cyan-200'
                    : 'text-slate-400'
                }`}
              >
                <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Chat</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mobilePane === 'citations'}
                onClick={() => setMobilePane('citations')}
                className={`inline-flex min-h-[36px] items-center gap-1 rounded-lg px-2.5 py-2 text-xs font-medium cursor-pointer ${
                  mobilePane === 'citations'
                    ? 'border border-cyan-400/30 bg-cyan-500/15 text-cyan-200'
                    : 'text-slate-400'
                }`}
              >
                <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Sources ({selectedMessage?.citations?.length || 0})</span>
              </button>
            </div>
          </div>
        </div>

        {!activeConversation &&
          ((requestedCollection && requestedCollectionCompletedIds.length > 0) || requestedDoc) && (
            <div className="glass-panel-elevated flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-cyan-400/30 px-4 py-3">
              <div className="min-w-0">
                <p className="text-xs font-semibold text-cyan-200">
                  {requestedCollection
                    ? `Collection Ready: ${requestedCollection.name}`
                    : `Document Ready: ${requestedDoc.original_name}`}
                </p>
                <p className="text-xs text-slate-300">
                  {requestedCollection
                    ? `${requestedCollectionCompletedIds.length} completed PDF(s) ready to attach to a new conversation.`
                    : 'Start a focused conversation with this PDF pre-attached.'}
                </p>
              </div>
              <Button
                size="sm"
                variant="primary"
                isLoading={isCreatingConversation}
                onClick={() =>
                  requestedCollection
                    ? handleCreateConversation(
                        `Collection: ${requestedCollection.name}`,
                        requestedCollectionCompletedIds,
                      )
                    : handleCreateConversation(`Review: ${requestedDoc.original_name}`, [
                        requestedDoc.id,
                      ])
                }
              >
                <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Start AI Conversation</span>
              </Button>
            </div>
          )}

        {actionError && (
          <Alert variant="error">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>{actionError}</span>
              <button
                type="button"
                onClick={() => setActionError('')}
                className="text-xs font-semibold underline cursor-pointer"
              >
                Dismiss
              </button>
            </div>
          </Alert>
        )}

        {/* Main 3-column workspace */}
        <div className="glass-panel grid min-h-[60vh] flex-1 grid-cols-1 overflow-hidden rounded-2xl lg:min-h-0 lg:grid-cols-[16.5rem_1fr_19.5rem] xl:grid-cols-[18.5rem_1fr_22rem]">
          {/* Left: Conversations + Attached Documents */}
          <section
            aria-label="Conversations and documents"
            className={`${
              mobilePane === 'sidebar' ? 'flex' : 'hidden'
            } min-h-0 flex-col border-r border-slate-800/80 lg:flex`}
          >
            <div className="min-h-0 flex-1">
              <ConversationSidebar
                conversations={conversations}
                activeConversationId={activeConversationId}
                isLoading={isLoadingConversations}
                isLoadingMore={isLoadingMoreConversations}
                hasMoreConversations={conversationsPage < conversationsTotalPages}
                error={conversationsError}
                onSelectConversation={(id) => {
                  selectConversation(id)
                  setActionError('')
                  setMobilePane('chat')
                }}
                onCreateConversation={(title) => handleCreateConversation(title)}
                onRenameConversation={handleRenameConversation}
                onDeleteConversation={handleDeleteConversation}
                onLoadMoreConversations={() =>
                  loadConversations({ page: conversationsPage + 1, append: true })
                }
                onRetry={() => loadConversations({ page: 1, append: false })}
                isCreating={isCreatingConversation}
                isMutating={isMutatingConversation}
              />
            </div>

            <DocumentSelectorPanel
              completedDocuments={completedDocuments}
              attachedDocumentIds={attachedDocumentIds}
              hasActiveConversation={Boolean(activeConversation)}
              isLoadingDocs={isLoadingDocs}
              isLoadingMoreDocs={isLoadingMoreDocs}
              hasMoreDocs={docsPage < docsTotalPages}
              isUpdatingScope={isUpdatingScope}
              onToggleDocument={handleToggleDocument}
              onDetachAll={handleDetachAll}
              onLoadMoreDocs={() => loadCompletedDocuments({ page: docsPage + 1, append: true })}
              onPreviewDocument={(doc) =>
                setPreviewState({ document: doc, initialPage: null })
              }
            />
          </section>

          {/* Center: Chat Stream + Input */}
          <section
            aria-label="Conversation messages"
            className={`${
              mobilePane === 'chat' ? 'flex' : 'hidden'
            } min-h-0 flex-col bg-slate-950/30 lg:flex`}
          >
            <ChatMessageList
              activeConversation={activeConversation}
              messages={messages}
              selectedMessageId={selectedMessage?.message_id || null}
              attachedDocsCount={attachedDocuments.length}
              isLoadingMessages={isLoadingMessages}
              isLoadingOlderMessages={isLoadingOlderMessages}
              hasOlderMessages={oldestLoadedMessagePage > 1}
              isAsking={isAsking}
              messagesError={messagesError}
              onRetryMessages={() => {
                setIsLoadingMessages(true)
                setMessagesError('')
                loadConversationWorkspace(activeConversationId)
              }}
              onLoadOlderMessages={handleLoadOlderMessages}
              onSelectMessageCitations={(msgId) => {
                setSelectedMessageId(msgId)
                if (window.innerWidth < 1024) {
                  setMobilePane('citations')
                }
              }}
              onSelectStarterPrompt={(prompt) => setQuestionText(prompt)}
              onOpenCitationPdf={handleOpenCitationPdf}
            />

            <QuestionInput
              value={questionText}
              onChange={setQuestionText}
              onSubmit={handleAskQuestion}
              disabled={!activeConversation}
              isSubmitting={isAsking}
              hasAttachedDocs={attachedDocuments.length > 0}
              cooldownSeconds={askCooldownSeconds}
            />
          </section>

          {/* Right: Citations & Evidence */}
          <section
            aria-label="Citations and evidence"
            className={`${
              mobilePane === 'citations' ? 'flex' : 'hidden'
            } min-h-0 flex-col border-l border-slate-800/80 lg:flex`}
          >
            <CitationsPanel
              selectedMessage={selectedMessage}
              onOpenCitationPdf={handleOpenCitationPdf}
            />
          </section>
        </div>
      </div>

      <DocumentPreviewModal
        key={`${previewState.document?.id || 'closed'}-${previewState.initialPage || '0'}`}
        document={previewState.document}
        initialPage={previewState.initialPage}
        onClose={() => setPreviewState({ document: null, initialPage: null })}
      />
    </AppLayout>
  )
}
