import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ProtectedRoute } from '../components/auth/ProtectedRoute'
import { AuthProvider } from '../context/AuthContext'
import { LoginPage } from '../pages/LoginPage'
import { RegisterPage } from '../pages/RegisterPage'
import { ApiError, apiRequest } from '../services/apiClient'
import { authService } from '../services/authService'

vi.mock('../services/authService', () => ({
  authService: {
    getCurrentUser: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  },
}))

function LocationProbe() {
  const location = useLocation()
  return <div data-testid="location-display">{location.pathname}</div>
}

function renderWithAuth(initialEntries = ['/login']) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <AuthProvider>
        <LocationProbe />
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <div>Private Dashboard Content</div>
              </ProtectedRoute>
            }
          />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  )
}

describe('Authentication UI, Validation & Session Management', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    window.localStorage.clear()
    authService.getCurrentUser.mockRejectedValue(
      new ApiError('Not authenticated', { status: 401 }),
    )
  })

  it('validates login email and password before submitting and submits valid credentials', async () => {
    authService.login.mockResolvedValue({
      id: 'user-1',
      email: 'alice@example.com',
      full_name: 'Alice Researcher',
    })

    renderWithAuth(['/login'])
    await waitFor(() => expect(screen.getByRole('button', { name: /sign in/i })).toBeInTheDocument())

    // Empty submit shows both required validation errors.
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('Email address is required')).toBeInTheDocument()
    expect(screen.getByText('Password is required')).toBeInTheDocument()
    expect(authService.login).not.toHaveBeenCalled()

    // Invalid email format rejected client-side.
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: 'not-an-email' },
    })
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: 'Password123' },
    })
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('Please enter a valid email address')).toBeInTheDocument()
    expect(authService.login).not.toHaveBeenCalled()

    // Valid credentials sign in, redirect to /dashboard, and store zero tokens in localStorage.
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: 'alice@example.com' },
    })
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))

    await waitFor(() => {
      expect(authService.login).toHaveBeenCalledWith({
        email: 'alice@example.com',
        password: 'Password123',
      })
    })
    expect(await screen.findByText('Private Dashboard Content')).toBeInTheDocument()
    expect(screen.getByTestId('location-display')).toHaveTextContent('/dashboard')
    expect(window.localStorage.length).toBe(0)
  })

  it('toggles password visibility between masked password and plain text inputs', async () => {
    renderWithAuth(['/login'])
    const passwordInput = await screen.findByLabelText(/^password$/i)
    expect(passwordInput).toHaveAttribute('type', 'password')

    const showToggle = screen.getByRole('button', { name: 'Show password' })
    fireEvent.click(showToggle)
    expect(passwordInput).toHaveAttribute('type', 'text')
    expect(screen.getByRole('button', { name: 'Hide password' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Hide password' }))
    expect(passwordInput).toHaveAttribute('type', 'password')
  })

  it('validates registration fields including password strength and confirmation match', async () => {
    authService.register.mockResolvedValue({
      id: 'user-2',
      email: 'bob@example.com',
      full_name: 'Bob Analyst',
    })

    renderWithAuth(['/register'])
    const submitBtn = await screen.findByRole('button', { name: /create account/i })

    fireEvent.change(screen.getByLabelText(/full name/i), { target: { value: 'B' } })
    fireEvent.change(screen.getByLabelText(/email address/i), { target: { value: 'bad' } })
    fireEvent.change(screen.getByLabelText(/^password$/i), { target: { value: 'short' } })
    fireEvent.change(screen.getByLabelText(/confirm password/i), {
      target: { value: 'different' },
    })
    fireEvent.click(submitBtn)

    expect(await screen.findByText('Full name must be at least 2 characters')).toBeInTheDocument()
    expect(screen.getByText('Please enter a valid email address')).toBeInTheDocument()
    expect(screen.getByText('Password must be at least 8 characters')).toBeInTheDocument()
    expect(screen.getByText('Passwords do not match')).toBeInTheDocument()

    // Letters-only 8+ chars fails number requirement.
    fireEvent.change(screen.getByLabelText(/^password$/i), { target: { value: 'onlyletters' } })
    fireEvent.click(submitBtn)
    expect(
      await screen.findByText('Password must include at least one letter and one number'),
    ).toBeInTheDocument()
    expect(authService.register).not.toHaveBeenCalled()

    // Valid registration redirects to /login with registered banner.
    fireEvent.change(screen.getByLabelText(/full name/i), { target: { value: 'Bob Analyst' } })
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: 'bob@example.com' },
    })
    fireEvent.change(screen.getByLabelText(/^password$/i), { target: { value: 'StrongPass1' } })
    fireEvent.change(screen.getByLabelText(/confirm password/i), {
      target: { value: 'StrongPass1' },
    })
    fireEvent.click(submitBtn)

    await waitFor(() => {
      expect(authService.register).toHaveBeenCalledWith({
        fullName: 'Bob Analyst',
        email: 'bob@example.com',
        password: 'StrongPass1',
      })
    })
    expect(
      await screen.findByText('Account created successfully. Please sign in to continue.'),
    ).toBeInTheDocument()
    expect(screen.getByTestId('location-display')).toHaveTextContent('/login')
  })

  it('shows initialization spinner while hydrating and redirects unauthenticated users from protected routes', async () => {
    let resolveSession
    authService.getCurrentUser.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveSession = resolve
        }),
    )

    renderWithAuth(['/dashboard'])
    const statusRegion = screen.getByRole('status')
    expect(statusRegion).toHaveTextContent('Checking your session...')

    resolveSession(null)
    await waitFor(() => {
      expect(screen.getByTestId('location-display')).toHaveTextContent('/login')
    })
    expect(screen.queryByText('Private Dashboard Content')).not.toBeInTheDocument()
  })

  it('synchronizes HTTP 401 session expiry once without redirect loops or localStorage tokens', async () => {
    authService.getCurrentUser.mockResolvedValue({
      id: 'user-1',
      email: 'alice@example.com',
      full_name: 'Alice Researcher',
    })

    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            success: false,
            error_code: 'UNAUTHORIZED',
            message: 'Session expired',
          }),
          {
            status: 401,
            headers: { 'Content-Type': 'application/json' },
          },
        ),
      ),
    )

    renderWithAuth(['/dashboard'])
    expect(await screen.findByText('Private Dashboard Content')).toBeInTheDocument()

    // Trigger two 401 responses on a protected API path; auth state clears once and redirects cleanly.
    await act(async () => {
      await expect(apiRequest('/documents')).rejects.toThrow('Session expired')
      await expect(apiRequest('/conversations')).rejects.toThrow('Session expired')
    })

    expect(fetchSpy).toHaveBeenCalledTimes(2)
    expect(fetchSpy.mock.calls[0][1]).toMatchObject({ credentials: 'include' })

    const notices = await screen.findAllByText(
      'Your session expired or was signed out. Please sign in again to continue.',
    )
    expect(notices).toHaveLength(1)
    expect(screen.getByTestId('location-display')).toHaveTextContent('/login')
    expect(window.localStorage.length).toBe(0)
  })

  it('applies HTTP 429 rate-limit cooldown on login without retrying automatically', async () => {
    authService.login.mockRejectedValue(
      new ApiError('Too many requests. Please wait 5 second(s) before trying again.', {
        status: 429,
        errorCode: 'RATE_LIMIT_EXCEEDED',
        retryAfterSeconds: 5,
      }),
    )

    renderWithAuth(['/login'])
    fireEvent.change(await screen.findByLabelText(/email address/i), {
      target: { value: 'alice@example.com' },
    })
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: 'Password123' },
    })
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))

    expect(
      await screen.findByText(
        'Too many requests. Please wait 5 second(s) before trying again.',
      ),
    ).toBeInTheDocument()
    const cooldownButton = screen.getByRole('button', { name: /wait 5s/i })
    expect(cooldownButton).toBeDisabled()
    expect(authService.login).toHaveBeenCalledTimes(1)
  })
})
