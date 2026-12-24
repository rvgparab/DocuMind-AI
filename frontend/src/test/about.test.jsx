import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../context/authContextValue'
import { AboutPage } from '../pages/AboutPage'

function LocationProbe() {
  const loc = useLocation()
  return <div data-testid="location-probe">{loc.pathname}</div>
}

function renderAboutPage(initialEntries = ['/about']) {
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
        <LocationProbe />
        <Routes>
          <Route path="/about" element={<AboutPage />} />
          <Route path="/documents" element={<div>Documents Screen</div>} />
          <Route path="/collections" element={<div>Collections Screen</div>} />
          <Route path="/workspace" element={<div>Workspace Screen</div>} />
          <Route path="/reports" element={<div>Reports Screen</div>} />
          <Route path="/dashboard" element={<div>Dashboard Screen</div>} />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

describe('AboutPage — Interactive Guide, Flowchart, Citations & Accessibility', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    Element.prototype.scrollIntoView = vi.fn()
  })

  it('adds About & Guide navigation link with active styling and renders all 6 page guides', () => {
    renderAboutPage()

    const guideLinks = screen.getAllByRole('link', { name: 'About & Guide' })
    expect(guideLinks.length).toBeGreaterThan(0)
    expect(guideLinks[0]).toHaveAttribute('href', '/about')
    expect(guideLinks[0]).toHaveAttribute('aria-current', 'page')
    expect(guideLinks[0].className).toContain('border-cyan-400/30')

    // Mobile drawer includes About & Guide with active styling
    fireEvent.click(screen.getByRole('button', { name: 'Open navigation menu' }))
    const mobileDrawer = screen.getByRole('dialog', { name: 'Navigation menu' })
    const mobileGuideLink = within(mobileDrawer).getByRole('link', { name: 'About & Guide' })
    expect(mobileGuideLink).toHaveAttribute('href', '/about')
    expect(mobileGuideLink).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('heading', { level: 1, name: 'About & Guide' })).toBeInTheDocument()

    const exploreSection = screen.getByRole('region', { name: 'Explore Every Page' })
    for (const title of [
      'Dashboard',
      'My Documents',
      'Collections',
      'AI Workspace',
      'Research Reports',
      'About & Guide',
    ]) {
      expect(within(exploreSection).getByRole('heading', { name: title })).toBeInTheDocument()
    }
  })

  it('renders the flowchart, all four citation statuses, accurate security/limitations, and TOC navigation', () => {
    window.matchMedia = vi.fn().mockImplementation((query) => ({
      matches: query === '(prefers-reduced-motion: reduce)',
      media: query,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }))

    renderAboutPage()

    // Section C Flowchart
    const flowchart = screen.getByRole('region', { name: 'Complete User Journey Flowchart' })
    expect(flowchart).toHaveTextContent(/Register \/ Login/i)
    expect(flowchart).toHaveTextContent(/Organise documents into Collections\? \(Optional\)/i)
    expect(flowchart).toHaveTextContent(/Path A · Interactive Q&A/i)
    expect(flowchart).toHaveTextContent(/Path B · Structured Synthesis/i)

    // Section D Citation statuses
    const citationSection = screen.getByRole('region', { name: 'Citation Verification Guide' })
    for (const status of ['VERIFIED', 'REVIEW_REQUIRED', 'FAILED', 'SOURCE_DELETED']) {
      expect(within(citationSection).getByText(status)).toBeInTheDocument()
    }

    // Section F & G honest privacy and unimplemented disclosure
    const privacySection = screen.getByRole('region', {
      name: /Implemented Privacy & Security Controls/i,
    })
    expect(within(privacySection).getByText(/HttpOnly/i)).toBeInTheDocument()
    expect(within(privacySection).getByText(/X-CSRF-Token/i)).toBeInTheDocument()

    const limitsSection = screen.getByRole('region', {
      name: /Current Limitations & Planned Capabilities/i,
    })
    expect(within(limitsSection).getByText(/Not Yet Implemented/i)).toBeInTheDocument()
    expect(
      within(limitsSection).getByText(/Tesseract OCR for scanned or image-only PDFs/i),
    ).toBeInTheDocument()

    // Clickable TOC respects prefers-reduced-motion
    const toc = screen.getByRole('navigation', { name: 'Guide table of contents' })
    fireEvent.click(within(toc).getByRole('link', { name: 'D. Citation Guide' }))
    expect(Element.prototype.scrollIntoView).toHaveBeenCalledWith({
      behavior: 'auto',
      block: 'start',
    })

    // Verify all 6 documented workspace routes are linked in the guide
    const allHrefs = screen.getAllByRole('link').map((el) => el.getAttribute('href'))
    for (const route of ['/dashboard', '/documents', '/collections', '/workspace', '/reports', '/about']) {
      expect(allHrefs).toContain(route)
    }

    // Start Here CTA navigates to /documents
    fireEvent.click(screen.getByRole('link', { name: /Start Here: Upload Your First PDF/i }))
    expect(screen.getByTestId('location-probe')).toHaveTextContent('/documents')
  })
})
