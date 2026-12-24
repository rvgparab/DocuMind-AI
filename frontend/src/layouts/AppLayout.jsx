import {
  Compass,
  FileBarChart2,
  FileText,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from 'lucide-react'
import { useCallback, useRef, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import documindLogo from '../assets/documind-logo.svg'
import { AmbientBackdrop } from '../components/ui/AmbientBackdrop'
import { Button } from '../components/ui/Button'
import { useAuth } from '../hooks/useAuth'
import { useDialogA11y } from '../hooks/useDialogA11y'

const NAV_ITEMS = [
  { label: 'Dashboard', to: '/dashboard', icon: LayoutDashboard },
  { label: 'My Documents', to: '/documents', icon: FileText },
  { label: 'Collections', to: '/collections', icon: FolderKanban },
  { label: 'AI Workspace', to: '/workspace', icon: MessageSquareText },
  { label: 'Research Reports', to: '/reports', icon: FileBarChart2 },
  { label: 'About & Guide', to: '/about', icon: Compass },
]

const PAGE_TITLES = {
  '/dashboard': 'Dashboard',
  '/documents': 'My Documents',
  '/collections': 'Collections',
  '/workspace': 'AI Workspace',
  '/reports': 'Research Reports',
  '/about': 'About & Guide',
}

export function AppLayout({ children }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [isLoggingOut, setIsLoggingOut] = useState(false)
  const mobileDrawerRef = useRef(null)

  const closeMobileMenu = useCallback(() => {
    setMobileMenuOpen(false)
  }, [])

  useDialogA11y({
    isOpen: mobileMenuOpen,
    containerRef: mobileDrawerRef,
    onClose: closeMobileMenu,
  })

  const headerTitle = PAGE_TITLES[location.pathname] || 'Workspace'

  async function handleLogout() {
    setIsLoggingOut(true)
    try {
      await logout()
      navigate('/login', { replace: true })
    } finally {
      setIsLoggingOut(false)
    }
  }

  function renderNavLinks(collapsed = false) {
    return (
      <nav aria-label="Primary navigation" className="flex-1 space-y-1.5 px-3 py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon

          return (
            <NavLink
              key={item.label}
              to={item.to}
              onClick={() => setMobileMenuOpen(false)}
              title={collapsed ? item.label : undefined}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all duration-150 ${
                  isActive
                    ? 'border border-cyan-400/30 bg-gradient-to-r from-indigo-500/20 to-cyan-500/10 text-cyan-200 shadow-[0_0_24px_-10px_rgba(34,211,238,0.65)]'
                    : 'border border-transparent text-slate-400 hover:border-slate-800 hover:bg-slate-900/60 hover:text-slate-100'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              {!collapsed && <span>{item.label}</span>}
            </NavLink>
          )
        })}
      </nav>
    )
  }

  return (
    <div className="relative flex min-h-screen bg-[#050816] text-slate-100">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-xl focus:border focus:border-cyan-400 focus:bg-slate-950 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-cyan-200 focus:shadow-lg"
      >
        Skip to main content
      </a>
      <AmbientBackdrop />

      {/* Desktop sidebar */}
      <aside
        className={`relative z-20 hidden flex-col border-r border-slate-800/80 bg-slate-950/65 backdrop-blur-md transition-all duration-200 md:flex ${
          sidebarCollapsed ? 'w-18' : 'w-64'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800/80 px-4">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="rounded-lg border border-indigo-400/30 bg-indigo-500/15 p-1 shadow-[0_0_18px_-6px_rgba(99,102,241,0.8)]">
              <img src={documindLogo} alt="DocuMind AI logo" className="h-6 w-6 shrink-0" />
            </div>
            {!sidebarCollapsed && (
              <span className="truncate text-sm font-semibold tracking-tight text-white">
                DocuMind <span className="text-cyan-400">AI</span>
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={() => setSidebarCollapsed((prev) => !prev)}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-slate-800/80 hover:text-cyan-300 cursor-pointer"
          >
            {sidebarCollapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>
        </div>

        {renderNavLinks(sidebarCollapsed)}

        <div className="border-t border-slate-800/80 p-3">
          <Button
            variant="ghost"
            size="sm"
            onClick={handleLogout}
            isLoading={isLoggingOut}
            className="w-full justify-start text-slate-400 hover:bg-rose-950/40 hover:text-rose-300"
          >
            <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
            {!sidebarCollapsed && <span>Sign out</span>}
          </Button>
        </div>
      </aside>

      {/* Mobile drawer */}
      {mobileMenuOpen && (
        <div
          id="mobile-nav-drawer"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
          className="fixed inset-0 z-40 flex md:hidden"
        >
          <div
            className="fixed inset-0 bg-slate-950/75 backdrop-blur-xs"
            onClick={closeMobileMenu}
            aria-hidden="true"
          />
          <aside
            ref={mobileDrawerRef}
            tabIndex={-1}
            className="relative z-50 flex w-68 flex-col border-r border-slate-800 bg-[#080d1f] shadow-2xl focus:outline-none"
          >
            <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
              <div className="flex items-center gap-2.5">
                <div className="rounded-lg border border-indigo-400/30 bg-indigo-500/15 p-1">
                  <img src={documindLogo} alt="DocuMind AI logo" className="h-6 w-6" />
                </div>
                <span className="text-sm font-semibold text-white">
                  DocuMind <span className="text-cyan-400">AI</span>
                </span>
              </div>
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderNavLinks(false)}
            <div className="border-t border-slate-800 p-3">
              <Button
                variant="ghost"
                size="sm"
                onClick={handleLogout}
                isLoading={isLoggingOut}
                className="w-full justify-start text-slate-400 hover:bg-rose-950/40 hover:text-rose-300"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
                <span>Sign out</span>
              </Button>
            </div>
          </aside>
        </div>
      )}

      {/* Main content area */}
      <div className="relative z-10 flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-slate-800/80 bg-slate-950/55 px-4 backdrop-blur-md sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={mobileMenuOpen}
              aria-controls="mobile-nav-drawer"
              className="rounded-lg p-1.5 text-slate-300 hover:bg-slate-800/80 md:hidden cursor-pointer"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2.5">
              <span className="hidden h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_10px_rgba(34,211,238,0.9)] sm:inline-block" />
              <h1 className="text-base font-semibold tracking-tight text-white">{headerTitle}</h1>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden text-right sm:block">
              <p className="text-sm font-medium text-slate-100">{user?.full_name}</p>
              <p className="text-xs text-slate-400">{user?.email}</p>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={handleLogout}
              isLoading={isLoggingOut}
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Sign out</span>
            </Button>
          </div>
        </header>

        <main id="main-content" tabIndex={-1} className="animate-fade-up flex-1 p-4 focus:outline-none sm:p-6 lg:p-8">
          {children}
        </main>
      </div>
    </div>
  )
}
