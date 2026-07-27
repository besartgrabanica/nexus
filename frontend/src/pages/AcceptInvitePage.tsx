import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Card, CardContent } from '@/components/ui/Card'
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
    <div className="min-h-screen flex items-center justify-center bg-background px-4">
      <Card className="w-full max-w-sm">
        <CardContent>
          <h1 className="text-xl font-bold mb-1">Join Nexus</h1>
          <p className="text-sm text-muted-foreground mb-4">
            You've been invited as <strong>{invitation?.role}</strong> for {invitation?.email}
          </p>
          <form onSubmit={handleSubmit} className="space-y-3">
            <Input placeholder="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
            <Input
              type="password"
              placeholder="Choose a password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
            />
            <Button type="submit" className="w-full" loading={loading}>
              Create account
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
