import { useState } from 'react'
import { Link } from 'react-router-dom'
import api from '@/lib/api'
import { ArrowLeft, Loader2, Mail, MailCheck } from 'lucide-react'
import { AuthLayout } from '@/components/layout/AuthLayout'

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    try {
      await api.post('/auth/forgot-password', { email })
    } finally {
      setLoading(false)
      setSent(true)
    }
  }

  return (
    <AuthLayout>
      {sent ? (
        <div className="login-note mb-4 flex items-start gap-1.5">
          <MailCheck className="w-3.5 h-3.5 mt-0.5 shrink-0" aria-hidden />
          <span>
            If an account exists for that email, a link to set a new password has been sent. Check your spam folder if
            it does not arrive within a few minutes.
          </span>
        </div>
      ) : (
        <>
          <p className="login-intro mb-4">Enter your email. We will send you a link to set a new password.</p>
          <form onSubmit={handleSubmit}>
            <label className="field-label" htmlFor="forgot-email">
              Email
            </label>
            <input
              id="forgot-email"
              type="email"
              className="field-input"
              placeholder="Enter your email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="username"
              autoFocus
              required
            />
            <button type="submit" className="submit-button mt-6" disabled={loading}>
              {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Mail className="w-3.5 h-3.5" />}
              <span>Send reset link</span>
            </button>
          </form>
        </>
      )}
      <div className="text-center mt-4">
        <Link to="/login" className="login-link inline-flex items-center gap-1">
          <ArrowLeft className="w-3 h-3" /> Back to sign in
        </Link>
      </div>
    </AuthLayout>
  )
}
