import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { Input } from '../components/ui/Input'
import { useAuth } from '../hooks/useAuth'
import { useRateLimitCooldown } from '../hooks/useRateLimitCooldown'
import { AuthLayout } from '../layouts/AuthLayout'

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const { secondsRemaining, isCoolingDown, triggerCooldown, clearCooldown } =
    useRateLimitCooldown()

  const [formValues, setFormValues] = useState({
    fullName: '',
    email: '',
    password: '',
    confirmPassword: '',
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
    const trimmedName = formValues.fullName.trim()
    const trimmedEmail = formValues.email.trim()
    const password = formValues.password

    if (!trimmedName) {
      errors.fullName = 'Full name is required'
    } else if (trimmedName.length < 2) {
      errors.fullName = 'Full name must be at least 2 characters'
    }

    if (!trimmedEmail) {
      errors.email = 'Email address is required'
    } else if (!EMAIL_REGEX.test(trimmedEmail)) {
      errors.email = 'Please enter a valid email address'
    }

    if (!password) {
      errors.password = 'Password is required'
    } else if (password.length < 8) {
      errors.password = 'Password must be at least 8 characters'
    } else if (!/[a-zA-Z]/.test(password) || !/\d/.test(password)) {
      errors.password = 'Password must include at least one letter and one number'
    }

    if (!formValues.confirmPassword) {
      errors.confirmPassword = 'Please confirm your password'
    } else if (formValues.confirmPassword !== password) {
      errors.confirmPassword = 'Passwords do not match'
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
    try {
      const createdUser = await register({
        fullName: formValues.fullName.trim(),
        email: formValues.email.trim(),
        password: formValues.password,
      })

      clearCooldown()
      navigate('/login', {
        replace: true,
        state: {
          email: createdUser?.email || formValues.email.trim(),
          registeredMessage: 'Account created successfully. Please sign in to continue.',
        },
      })
    } catch (error) {
      if (error?.status === 429 && error.retryAfterSeconds) {
        triggerCooldown(error.retryAfterSeconds)
      }
      setServerError(error.message || 'Unable to create your account. Please try again.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Set up your personal DocuMind AI research workspace."
    >
      <div className="space-y-5">
        {serverError && <Alert variant="error">{serverError}</Alert>}

        <form onSubmit={handleSubmit} noValidate className="space-y-4">
          <Input
            id="fullName"
            name="fullName"
            type="text"
            label="Full name"
            placeholder="Alex Morgan"
            autoComplete="name"
            value={formValues.fullName}
            onChange={handleChange}
            error={fieldErrors.fullName}
            required
          />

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
            placeholder="Create a strong password"
            autoComplete="new-password"
            hint="At least 8 characters, including a letter and a number."
            value={formValues.password}
            onChange={handleChange}
            error={fieldErrors.password}
            required
          />

          <Input
            id="confirmPassword"
            name="confirmPassword"
            type="password"
            label="Confirm password"
            placeholder="Re-enter your password"
            autoComplete="new-password"
            value={formValues.confirmPassword}
            onChange={handleChange}
            error={fieldErrors.confirmPassword}
            required
          />

          <Button
            type="submit"
            isLoading={isSubmitting}
            disabled={isSubmitting || isCoolingDown}
            className="w-full"
          >
            {isSubmitting
              ? 'Creating account...'
              : isCoolingDown
                ? `Wait ${secondsRemaining}s...`
                : 'Create Account'}
          </Button>
        </form>

        <div className="border-t border-slate-800/80 pt-4 text-center text-sm text-slate-400">
          Already have an account?{' '}
          <Link
            to="/login"
            className="font-medium text-cyan-300 hover:text-cyan-200 hover:underline"
          >
            Sign in
          </Link>
        </div>
      </div>
    </AuthLayout>
  )
}
