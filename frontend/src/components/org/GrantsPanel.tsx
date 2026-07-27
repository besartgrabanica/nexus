import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Trash2, UserPlus } from 'lucide-react'
import api from '@/lib/api'
import { useGrants, useScopedUsers } from '@/hooks/useGrants'
import { Badge, ROLE_VARIANT } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Input, Select } from '@/components/ui/Input'
import { toast } from '@/store/toast'
import type { GrantRole, ScopeType } from '@/types'

const ROLES: GrantRole[] = ['viewer', 'uploader', 'editor', 'admin']

export function GrantsPanel({ scopeType, scopeId }: { scopeType: ScopeType; scopeId: string }) {
  const queryClient = useQueryClient()
  const scopeParam = { [`${scopeType}_id`]: scopeId } as any
  const { data: grants = [] } = useGrants(scopeParam)
  const { data: users = [] } = useScopedUsers(scopeParam)
  const [inviteEmail, setInviteEmail] = useState('')
  const [inviteRole, setInviteRole] = useState<GrantRole>('viewer')

  const usersById = Object.fromEntries(users.map((u) => [u.id, u]))

  const inviteMutation = useMutation({
    mutationFn: async () => api.post('/invitations', { email: inviteEmail, role: inviteRole, ...scopeParam }),
    onSuccess: () => {
      toast(`Invitation sent to ${inviteEmail}`)
      setInviteEmail('')
      queryClient.invalidateQueries({ queryKey: ['grants', scopeParam] })
    },
    onError: () => toast('Could not send invitation — check your permissions.', 'destructive'),
  })

  const revokeMutation = useMutation({
    mutationFn: async (grantId: string) => api.delete(`/grants/${grantId}`),
    onSuccess: () => {
      toast('Access revoked')
      queryClient.invalidateQueries({ queryKey: ['grants', scopeParam] })
      queryClient.invalidateQueries({ queryKey: ['users', scopeParam] })
    },
    onError: () => toast('Could not revoke access.', 'destructive'),
  })

  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        {grants.length === 0 && <p className="text-sm text-muted-foreground">No one has access here yet.</p>}
        {grants.map((grant) => (
          <div key={grant.id} className="flex items-center justify-between px-3 py-2 rounded-md border border-border text-sm">
            <span>{usersById[grant.user_id]?.email ?? grant.user_id}</span>
            <div className="flex items-center gap-2">
              <Badge variant={ROLE_VARIANT[grant.role]}>{grant.role}</Badge>
              <button onClick={() => revokeMutation.mutate(grant.id)} className="text-muted-foreground hover:text-destructive">
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault()
          inviteMutation.mutate()
        }}
        className="flex gap-2"
      >
        <Input
          type="email"
          placeholder="Invite by email…"
          value={inviteEmail}
          onChange={(e) => setInviteEmail(e.target.value)}
          required
        />
        <Select value={inviteRole} onChange={(e) => setInviteRole(e.target.value as GrantRole)} className="w-32">
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </Select>
        <Button type="submit" size="sm" loading={inviteMutation.isPending}>
          <UserPlus className="w-3.5 h-3.5" /> Invite
        </Button>
      </form>
    </div>
  )
}
