import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Trash2, UserPlus } from 'lucide-react'
import api from '@/lib/api'
import { useGrants, useScopedUsers } from '@/hooks/useGrants'
import { useTeams } from '@/hooks/useTeams'
import { Badge, ROLE_VARIANT } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Input, Select } from '@/components/ui/Input'
import { cn } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { GrantRole, ScopeType } from '@/types'

const ROLES: GrantRole[] = ['viewer', 'uploader', 'editor', 'admin']

export function GrantsPanel({ scopeType, scopeId }: { scopeType: ScopeType; scopeId: string }) {
  const queryClient = useQueryClient()
  const scopeParam = { [`${scopeType}_id`]: scopeId } as any
  const { data: grants = [] } = useGrants(scopeParam)
  const { data: users = [] } = useScopedUsers(scopeParam)
  const { data: teams = [] } = useTeams()
  const [principalType, setPrincipalType] = useState<'user' | 'team'>('user')
  const [inviteEmail, setInviteEmail] = useState('')
  const [selectedTeamId, setSelectedTeamId] = useState('')
  const [inviteRole, setInviteRole] = useState<GrantRole>('viewer')

  const usersById = Object.fromEntries(users.map((u) => [u.id, u]))
  const teamsById = Object.fromEntries(teams.map((t) => [t.id, t]))

  function invalidateGrants() {
    queryClient.invalidateQueries({ queryKey: ['grants', scopeParam] })
  }

  const inviteMutation = useMutation({
    mutationFn: async () => api.post('/invitations', { email: inviteEmail, role: inviteRole, ...scopeParam }),
    onSuccess: () => {
      toast(`Invitation sent to ${inviteEmail}`)
      setInviteEmail('')
      invalidateGrants()
    },
    onError: () => toast('Could not send invitation — check your permissions.', 'destructive'),
  })

  const teamGrantMutation = useMutation({
    mutationFn: async () => api.post('/grants', { team_id: selectedTeamId, role: inviteRole, ...scopeParam }),
    onSuccess: () => {
      toast('Team granted access')
      setSelectedTeamId('')
      invalidateGrants()
    },
    onError: () => toast('Could not grant access — check your permissions.', 'destructive'),
  })

  const revokeMutation = useMutation({
    mutationFn: async (grantId: string) => api.delete(`/grants/${grantId}`),
    onSuccess: () => {
      toast('Access revoked')
      invalidateGrants()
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
            <span>
              {grant.team_id
                ? `${teamsById[grant.team_id]?.name ?? grant.team_id} (team)`
                : (usersById[grant.user_id ?? '']?.email ?? grant.user_id)}
            </span>
            <div className="flex items-center gap-2">
              <Badge variant={ROLE_VARIANT[grant.role]}>{grant.role}</Badge>
              <button onClick={() => revokeMutation.mutate(grant.id)} className="text-muted-foreground hover:text-destructive">
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        ))}
      </div>

      <div className="flex gap-1">
        <button
          type="button"
          onClick={() => setPrincipalType('user')}
          className={cn(
            'text-xs px-2 py-1 rounded-md font-medium',
            principalType === 'user' ? 'bg-primary text-white' : 'text-muted-foreground hover:bg-accent',
          )}
        >
          Person
        </button>
        <button
          type="button"
          onClick={() => setPrincipalType('team')}
          className={cn(
            'text-xs px-2 py-1 rounded-md font-medium',
            principalType === 'team' ? 'bg-primary text-white' : 'text-muted-foreground hover:bg-accent',
          )}
        >
          Team
        </button>
      </div>

      {principalType === 'user' ? (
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
      ) : (
        // Teams don't go through the invitation flow — there's no "team
        // accepts an invite" concept, so this posts to /grants directly.
        <form
          onSubmit={(e) => {
            e.preventDefault()
            teamGrantMutation.mutate()
          }}
          className="flex gap-2"
        >
          <Select value={selectedTeamId} onChange={(e) => setSelectedTeamId(e.target.value)} required>
            <option value="">Select a team…</option>
            {teams.map((team) => (
              <option key={team.id} value={team.id}>
                {team.name}
              </option>
            ))}
          </Select>
          <Select value={inviteRole} onChange={(e) => setInviteRole(e.target.value as GrantRole)} className="w-32">
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </Select>
          <Button type="submit" size="sm" loading={teamGrantMutation.isPending}>
            <UserPlus className="w-3.5 h-3.5" /> Grant
          </Button>
        </form>
      )}
    </div>
  )
}
