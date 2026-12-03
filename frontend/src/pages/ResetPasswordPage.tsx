import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import api from '@/lib/api'
import { ArrowLeft, Check, Loader2 } from 'lucide-react'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { toast } from '@/store/toast'

export function ResetPasswordPage() {
  const { token } = useParams()
  const navigate = useNavigate()
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    try {
      await api.post('/auth/reset-password', { token, new_password: password })
      toast('Password reset — you can now sign in.')
      navigate('/login')
    } catch {
      toast('This reset link is invalid or has expired.', 'destructive')
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout>
      <h1 className="login-title">Set a new password</h1>
      <form onSubmit={handleSubmit}>
        <label className="field-label" htmlFor="reset-password">
          New password
        </label>
        <input
          id="reset-password"
          type="password"
          className="field-input"
          placeholder="At least 8 characters"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="new-password"
          autoFocus
          required
          minLength={8}
        />
        <button type="submit" className="submit-button mt-6" disabled={loading}>
          {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
          <span>Reset password</span>
        </button>
      </form>
      <div className="text-center mt-4">
        <Link to="/login" className="login-link inline-flex items-center gap-1">
          <ArrowLeft className="w-3 h-3" /> Back to sign in
        </Link>
      </div>
    </AuthLayout>
  )
}
