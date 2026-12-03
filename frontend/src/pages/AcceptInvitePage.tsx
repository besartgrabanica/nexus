import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import { Loader2, UserPlus } from 'lucide-react'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { toast } from '@/store/toast'
import { useAuthStore } from '@/store/auth'

export function AcceptInvitePage() {
  const { token } = useParams()
  const navigate = useNavigate()
  const login = useAuthStore((s) => s.login)
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)

  const { data: invitation, isLoading } = useQuery({
    queryKey: ['invitation', token],
    queryFn: async () => (await api.get(`/invitations/${token}`)).data,
  })

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    try {
      await api.post(`/invitations/${token}/accept`, { full_name: fullName, password })
      await login(invitation.email, password)
      toast('Welcome to Nexus!')
      navigate('/documents')
    } catch {
      toast('This invitation is invalid or has expired.', 'destructive')
    } finally {
      setLoading(false)
    }
  }

  if (isLoading) return null

  return (
    <AuthLayout>
      <h1 className="login-title">Join Nexus</h1>
      <p className="login-intro mb-4">
        You've been invited as <strong>{invitation?.role}</strong> for {invitation?.email}
      </p>
      <form onSubmit={handleSubmit}>
        <label className="field-label" htmlFor="invite-name">
          Full name
        </label>
        <input
          id="invite-name"
          className="field-input"
          placeholder="Enter your full name"
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          autoComplete="name"
          autoFocus
          required
        />
        <label className="field-label mt-4" htmlFor="invite-password">
          Password
        </label>
        <input
          id="invite-password"
          type="password"
          className="field-input"
          placeholder="Choose a password (at least 8 characters)"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="new-password"
          required
          minLength={8}
        />
        <button type="submit" className="submit-button mt-6" disabled={loading}>
          {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UserPlus className="w-3.5 h-3.5" />}
          <span>Create account</span>
        </button>
      </form>
    </AuthLayout>
  )
}
