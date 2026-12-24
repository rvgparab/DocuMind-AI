import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { Input } from '../components/ui/Input'
import { useAuth } from '../hooks/useAuth'
import { useRateLimitCooldown } from '../hooks/useRateLimitCooldown'
import { AuthLayout } from '../layouts/AuthLayout'

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function LoginPage() {
  const { login, sessionExpiredMessage, clearSessionNotice } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const { secondsRemaining, isCoolingDown, triggerCooldown, clearCooldown } =
    useRateLimitCooldown()

  const registeredMessage = location.state?.registeredMessage || ''
  const expiredMessage = location.state?.sessionExpiredMessage || sessionExpiredMessage || ''
  const redirectTarget = location.state?.from?.pathname || '/dashboard'

  const [formValues, setFormValues] = useState({
    email: location.state?.email || '',
    password: '',
  })
  const [fieldErrors, setFieldErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  function handleChange(event) {
    const { name, value } = event.target
    setFormValues((prev) => ({ ...prev, [name]: value }))
    setFieldErrors((prev) => ({ ...prev, [name]: '' }))
    setServerError('')
  }

  function validateForm() {
    const errors = {}
    const trimmedEmail = formValues.email.trim()

    if (!trimmedEmail) {
      errors.email = 'Email address is required'
    } else if (!EMAIL_REGEX.test(trimmedEmail)) {
      errors.email = 'Please enter a valid email address'
    }

    if (!formValues.password) {
      errors.password = 'Password is required'
    }

    setFieldErrors(errors)
    return Object.keys(errors).length === 0
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (!validateForm()) {
      return
    }

    setIsSubmitting(true)
    setServerError('')
    clearSessionNotice()
    try {
      await login({
        email: formValues.email.trim(),
        password: formValues.password,
      })
      clearCooldown()
      navigate(redirectTarget, { replace: true })
    } catch (error) {
      if (error?.status === 429 && error.retryAfterSeconds) {
        triggerCooldown(error.retryAfterSeconds)
      }
      setServerError(error.message || 'Unable to sign in. Please check your credentials.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Sign in to access your DocuMind AI workspace."
    >
      <div className="space-y-5">
        {registeredMessage && <Alert variant="success">{registeredMessage}</Alert>}
        {expiredMessage && !registeredMessage && <Alert variant="info">{expiredMessage}</Alert>}
        {serverError && <Alert variant="error">{serverError}</Alert>}

        <form onSubmit={handleSubmit} noValidate className="space-y-4">
          <Input
            id="email"
            name="email"
            type="email"
            label="Email address"
            placeholder="you@example.com"
            autoComplete="email"
            value={formValues.email}
            onChange={handleChange}
            error={fieldErrors.email}
            required
          />

          <Input
            id="password"
            name="password"
            type="password"
            label="Password"
            placeholder="Enter your password"
            autoComplete="current-password"
            value={formValues.password}
            onChange={handleChange}
            error={fieldErrors.password}
            required
          />

          <Button
            type="submit"
            isLoading={isSubmitting}
            disabled={isSubmitting || isCoolingDown}
            className="w-full"
          >
            {isSubmitting
              ? 'Signing in...'
              : isCoolingDown
                ? `Wait ${secondsRemaining}s...`
                : 'Sign In'}
          </Button>
        </form>

        <div className="border-t border-slate-800/80 pt-4 text-center text-sm text-slate-400">
          Don&apos;t have an account?{' '}
          <Link
            to="/register"
            className="font-medium text-cyan-300 hover:text-cyan-200 hover:underline"
          >
            Create an account
          </Link>
        </div>
      </div>
    </AuthLayout>
  )
}
