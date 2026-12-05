import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import AuthPageLayout from './AuthPageLayout.jsx'

function SignupPage() {
  const { signup } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ full_name: '', email: '', password: '' })
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setSubmitting(true)
    try {
      await signup({ ...form, full_name: form.full_name.trim() })
      navigate('/', { replace: true })
    } catch (submitError) {
      setError(submitError.message)
      setFieldErrors(submitError.fieldErrors || {})
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthPageLayout
      subtitle="Create an account to access your MedOpsis workspace."
      title="Create your account"
    >
      {error && (
        <p
          aria-live="assertive"
          className="mb-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          role="alert"
        >
          {error}
        </p>
      )}
      <form className="space-y-5" onSubmit={handleSubmit}>
        <div>
          <label
            className="mb-2 block text-sm font-medium text-slate-700"
            htmlFor="signup-full-name"
          >
            Full name
          </label>
          <input
            autoComplete="name"
            className="min-h-12 w-full rounded-xl border border-slate-300 bg-white px-3.5 text-sm text-slate-900 outline-none placeholder:text-slate-400 focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
            id="signup-full-name"
            maxLength={255}
            onChange={(event) =>
              setForm((current) => ({ ...current, full_name: event.target.value }))
            }
            required
            value={form.full_name}
          />
          {fieldErrors.full_name && (
            <p className="mt-1.5 text-xs text-red-700">{fieldErrors.full_name}</p>
          )}
        </div>
        <div>
          <label
            className="mb-2 block text-sm font-medium text-slate-700"
            htmlFor="signup-email"
          >
            Email address
          </label>
          <input
            autoComplete="email"
            className="min-h-12 w-full rounded-xl border border-slate-300 bg-white px-3.5 text-sm text-slate-900 outline-none placeholder:text-slate-400 focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
            id="signup-email"
            onChange={(event) =>
              setForm((current) => ({ ...current, email: event.target.value }))
            }
            required
            type="email"
            value={form.email}
          />
          {fieldErrors.email && (
            <p className="mt-1.5 text-xs text-red-700">{fieldErrors.email}</p>
          )}
        </div>
        <div>
          <label
            className="mb-2 block text-sm font-medium text-slate-700"
            htmlFor="signup-password"
          >
            Password
          </label>
          <input
            autoComplete="new-password"
            className="min-h-12 w-full rounded-xl border border-slate-300 bg-white px-3.5 text-sm text-slate-900 outline-none placeholder:text-slate-400 focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
            id="signup-password"
            minLength={8}
            onChange={(event) =>
              setForm((current) => ({ ...current, password: event.target.value }))
            }
            required
            type="password"
            value={form.password}
          />
          <p className="mt-1.5 text-xs text-slate-500">At least 8 characters.</p>
          {fieldErrors.password && (
            <p className="mt-1.5 text-xs text-red-700">{fieldErrors.password}</p>
          )}
        </div>
        <button
          className="inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-teal-700 px-4 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-teal-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
          disabled={submitting}
          type="submit"
        >
          {submitting ? 'Creating account…' : 'Create account'}
        </button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-600">
        Already have an account?{' '}
        <Link className="font-semibold text-teal-800 hover:text-teal-900" to="/login">
          Sign in
        </Link>
      </p>
    </AuthPageLayout>
  )
}

export default SignupPage
