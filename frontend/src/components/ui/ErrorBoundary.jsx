import { AlertTriangle, Home, RotateCcw } from 'lucide-react'
import { Component } from 'react'
import { Button } from './Button'

export class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false }
  }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  componentDidCatch(error) {
    // Log only in local dev console without rendering internal error stacks in the DOM.
    if (import.meta.env.DEV) {
      console.error('ErrorBoundary caught unexpected UI error:', error?.name || 'Error')
    }
  }

  handleReset = () => {
    this.setState({ hasError: false })
    if (typeof this.props.onReset === 'function') {
      this.props.onReset()
    }
  }

  handleReload = () => {
    if (typeof window !== 'undefined') {
      window.location.reload()
    }
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children
    }

    const {
      title = 'Something went wrong',
      description = 'An unexpected interface error occurred. Your documents and session remain safe.',
      showHomeLink = true,
    } = this.props

    return (
      <div
        role="alert"
        className="flex min-h-[60vh] items-center justify-center px-4 py-12 text-slate-100"
      >
        <div className="glass-panel-elevated animate-fade-up w-full max-w-md rounded-2xl p-7 text-center">
          <div className="mx-auto inline-flex rounded-2xl border border-rose-500/35 bg-rose-500/15 p-3 text-rose-400">
            <AlertTriangle className="h-6 w-6" aria-hidden="true" />
          </div>
          <h2 className="mt-4 text-lg font-semibold text-white">{title}</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-300">{description}</p>

          <div className="mt-6 flex flex-wrap items-center justify-center gap-2.5">
            <Button variant="primary" size="sm" onClick={this.handleReset}>
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Try Again</span>
            </Button>
            <Button variant="secondary" size="sm" onClick={this.handleReload}>
              Reload Page
            </Button>
            {showHomeLink && (
              <a href="/">
                <Button variant="ghost" size="sm">
                  <Home className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Home</span>
                </Button>
              </a>
            )}
          </div>
        </div>
      </div>
    )
  }
}
