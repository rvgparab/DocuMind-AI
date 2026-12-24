import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { DeleteConfirmModal } from '../components/documents/DeleteConfirmModal'
import { ChatMessageList } from '../components/workspace/ChatMessageList'
import { AuthContext } from '../context/authContextValue'
import { AppLayout } from '../layouts/AppLayout'
import { LandingPage } from '../pages/LandingPage'
import { LoginPage } from '../pages/LoginPage'

function ModalFocusHarness({ onCloseSpy }) {
  const [target, setTarget] = useState(null)
  return (
    <div>
      <button
        type="button"
        onClick={() => setTarget({ id: 'doc-9', original_name: 'Audit.pdf' })}
      >
        Open Delete Modal
      </button>
      <DeleteConfirmModal
        document={target}
        isDeleting={false}
        onCancel={() => {
          onCloseSpy()
          setTarget(null)
        }}
        onConfirm={vi.fn()}
      />
    </div>
  )
}

function renderWithRouter(ui, initialEntries = ['/dashboard']) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <AuthContext.Provider
        value={{
          user: { id: 'user-1', full_name: 'Alice', email: 'alice@example.com' },
          isAuthenticated: true,
          isInitializing: false,
          sessionExpiredMessage: '',
          clearSessionNotice: vi.fn(),
          login: vi.fn(),
          logout: vi.fn(),
        }}
      >
        {ui}
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

describe('Accessibility — Keyboard, Focus Management, ARIA & Reduced Motion', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('provides Skip to main content links pointing to #main-content across AppLayout, AuthLayout, and LandingPage', () => {
    const { unmount } = renderWithRouter(
      <AppLayout>
        <p>Dashboard body</p>
      </AppLayout>,
    )
    let skipLink = screen.getByRole('link', { name: 'Skip to main content' })
    expect(skipLink).toHaveAttribute('href', '#main-content')
    expect(document.getElementById('main-content')).toHaveAttribute('tabindex', '-1')
    unmount()

    const loginView = render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthContext.Provider
          value={{
            user: null,
            isAuthenticated: false,
            isInitializing: false,
            sessionExpiredMessage: '',
            clearSessionNotice: vi.fn(),
            login: vi.fn(),
          }}
        >
          <LoginPage />
        </AuthContext.Provider>
      </MemoryRouter>,
    )
    skipLink = screen.getByRole('link', { name: 'Skip to main content' })
    expect(skipLink).toHaveAttribute('href', '#main-content')
    expect(document.getElementById('main-content')).toHaveAttribute('tabindex', '-1')
    loginView.unmount()

    renderWithRouter(<LandingPage />, ['/'])
    skipLink = screen.getByRole('link', { name: 'Skip to main content' })
    expect(skipLink).toHaveAttribute('href', '#main-content')
    expect(document.getElementById('main-content')).toHaveAttribute('tabindex', '-1')
  })

  it('traps Tab/Shift+Tab inside modal, closes on Escape, and restores focus to the opener button', async () => {
    const onCloseSpy = vi.fn()
    render(<ModalFocusHarness onCloseSpy={onCloseSpy} />)

    const opener = screen.getByRole('button', { name: 'Open Delete Modal' })
    opener.focus()
    expect(opener).toHaveFocus()

    fireEvent.click(opener)
    const dialog = await screen.findByRole('dialog')
    const cancelBtn = within(dialog).getByRole('button', { name: 'Cancel' })
    const deleteBtn = within(dialog).getByRole('button', { name: 'Delete Document' })

    // Initial focus moves inside dialog via requestAnimationFrame.
    await waitFor(() => {
      expect(cancelBtn).toHaveFocus()
    })

    // Shift+Tab from first button wraps to last focusable element inside modal.
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    expect(deleteBtn).toHaveFocus()

    // Tab from last button wraps back to first focusable element inside modal.
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: false })
    expect(cancelBtn).toHaveFocus()

    // Escape closes modal and restores focus to the trigger button.
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(onCloseSpy).toHaveBeenCalledTimes(1)
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      expect(opener).toHaveFocus()
    })
  })

  it('supports accessible mobile navigation drawer with aria-expanded and Escape closing', async () => {
    renderWithRouter(
      <AppLayout>
        <p>Body</p>
      </AppLayout>,
    )

    const menuButton = screen.getByRole('button', { name: 'Open navigation menu' })
    expect(menuButton).toHaveAttribute('aria-expanded', 'false')
    expect(menuButton).toHaveAttribute('aria-controls', 'mobile-nav-drawer')

    menuButton.focus()
    fireEvent.click(menuButton)

    const drawer = await screen.findByRole('dialog', { name: 'Navigation menu' })
    expect(drawer).toHaveAttribute('aria-modal', 'true')
    expect(menuButton).toHaveAttribute('aria-expanded', 'true')

    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Navigation menu' })).not.toBeInTheDocument()
      expect(menuButton).toHaveAttribute('aria-expanded', 'false')
      expect(menuButton).toHaveFocus()
    })
  })

  it('announces live ARIA status regions and uses auto scroll when prefers-reduced-motion is enabled', () => {
    const scrollSpy = vi.fn()
    Element.prototype.scrollIntoView = scrollSpy

    // Verify prefers-reduced-motion: reduce switches scrollIntoView to behavior: 'auto'.
    window.matchMedia = vi.fn().mockImplementation((query) => ({
      matches: query === '(prefers-reduced-motion: reduce)',
      media: query,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }))

    const { rerender } = render(
      <ChatMessageList
        activeConversation={{ id: 'conv-1', title: 'Test' }}
        messages={[
          {
            message_id: 'm-1',
            role: 'USER',
            content: 'Hello',
            created_at: '2026-12-21T10:00:00Z',
          },
        ]}
        selectedMessageId={null}
        attachedDocsCount={1}
        isLoadingMessages={false}
        isAsking={true}
        messagesError=""
        onRetryMessages={vi.fn()}
        onSelectMessageCitations={vi.fn()}
        onSelectStarterPrompt={vi.fn()}
        onOpenCitationPdf={vi.fn()}
      />,
    )

    expect(scrollSpy).toHaveBeenCalledWith({
      behavior: 'auto',
      block: 'end',
    })

    const askingStatus = screen.getByRole('status')
    expect(askingStatus).toHaveAttribute('aria-live', 'polite')
    expect(askingStatus).toHaveTextContent(
      'Retrieving passages, generating grounded answer, and verifying citations...',
    )

    // When reduced motion is disabled, smooth scroll is restored.
    scrollSpy.mockClear()
    window.matchMedia = vi.fn().mockImplementation((query) => ({
      matches: false,
      media: query,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }))

    rerender(
      <ChatMessageList
        activeConversation={{ id: 'conv-1', title: 'Test' }}
        messages={[
          {
            message_id: 'm-1',
            role: 'USER',
            content: 'Hello',
            created_at: '2026-12-21T10:00:00Z',
          },
          {
            message_id: 'm-2',
            role: 'ASSISTANT',
            content: 'Hi there',
            citations: [],
            created_at: '2026-12-21T10:01:00Z',
          },
        ]}
        selectedMessageId="m-2"
        attachedDocsCount={1}
        isLoadingMessages={false}
        isAsking={false}
        messagesError=""
        onRetryMessages={vi.fn()}
        onSelectMessageCitations={vi.fn()}
        onSelectStarterPrompt={vi.fn()}
        onOpenCitationPdf={vi.fn()}
      />,
    )

    expect(scrollSpy).toHaveBeenCalledWith({
      behavior: 'smooth',
      block: 'end',
    })
  })
})
