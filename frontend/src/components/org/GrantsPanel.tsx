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
import { ROLES, ROLE_HINT, ROLE_LABEL } from '@/lib/roles'
import { toast } from '@/store/toast'
import type { Grant, GrantRole, ScopeType } from '@/types'


export function GrantsPanel({ scopeType, scopeId }: { scopeType: ScopeType; scopeId: string }) {
  const queryClient = useQueryClient()
  const scopeParam = { [`${scopeType}_id`]: scopeId } as any
  const { data: grants = [] } = useGrants(scopeParam)
  const { data: users = [] } = useScopedUsers(scopeParam)
  const { data: teams = [] } = useTeams()
  const [principalType, setPrincipalType] = useState<'user' | 'team'>('user')
  const [inviteEmail, setInviteEmail] = useState('')
  const [selectedTeamId, setSelectedTeamId] = useState('')
  const [inviteRole, setInviteRole] = useState<GrantRole>('reader')
  const [teamCanDownload, setTeamCanDownload] = useState(true)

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
    mutationFn: async () => api.post('/grants', { team_id: selectedTeamId, role: inviteRole, can_download: teamCanDownload, ...scopeParam }),
    onSuccess: () => {
      toast('Team granted access')
      setSelectedTeamId('')
      invalidateGrants()
    },
    onError: () => toast('Could not grant access — check your permissions.', 'destructive'),
  })

  const downloadMutation = useMutation({
    mutationFn: async ({ grant, canDownload }: { grant: Grant; canDownload: boolean }) =>
      api.patch(`/grants/${grant.id}`, { can_download: canDownload }),
    onSuccess: (_res, { canDownload }) => {
      toast(canDownload ? 'Downloading allowed' : 'Downloading switched off — files open as a preview with their name on it')
      invalidateGrants()
    },
    onError: () => toast('Could not change this — check your permissions.', 'destructive'),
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
          <div key={grant.id} className="flex items-center justify-between gap-3 px-3 py-2 rounded-md border border-border text-sm">
            <span className="min-w-0 truncate">
              {grant.team_id
                ? `${teamsById[grant.team_id]?.name ?? grant.team_id} (team)`
                : (usersById[grant.user_id ?? '']?.email ?? grant.user_id)}
            </span>
            <div className="flex items-center gap-2 shrink-0">
              <label
                className="flex items-center gap-1.5 text-xs whitespace-nowrap cursor-pointer"
                title="May take a copy of files. Without it, files open only as a preview with the person’s name on it."
              >
                <input
                  type="checkbox"
                  checked={grant.can_download ?? true}
                  disabled={downloadMutation.isPending}
                  onChange={(e) => downloadMutation.mutate({ grant, canDownload: e.target.checked })}
                />
                Can download
              </label>
              <Badge variant={ROLE_VARIANT[grant.role]} title={ROLE_HINT[grant.role]}>{ROLE_LABEL[grant.role]}</Badge>
              <button type="button" title="Remove access" aria-label="Remove access" onClick={() => revokeMutation.mutate(grant.id)} className="shrink-0 p-1 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10">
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
            'text-xs px-2.5 py-1 rounded font-medium border transition-colors',
            principalType === 'user'
              ? 'bg-primary border-primary text-white'
              : 'border-border text-muted-foreground hover:bg-accent hover:text-heading',
          )}
        >
          Person
        </button>
        <button
          type="button"
          onClick={() => setPrincipalType('team')}
          className={cn(
            'text-xs px-2.5 py-1 rounded font-medium border transition-colors',
            principalType === 'team'
              ? 'bg-primary border-primary text-white'
              : 'border-border text-muted-foreground hover:bg-accent hover:text-heading',
          )}
        >
          Team
        </button>
      </div>

      {principalType === 'user' && (
        <p className="text-xs text-muted-foreground">
          Invited people may download files. You can switch that off in the list above once the invitation is sent.
        </p>
      )}
      {principalType === 'user' ? (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            inviteMutation.mutate()
          }}
          className="flex flex-wrap sm:flex-nowrap gap-2"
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
              <option key={r} value={r} title={ROLE_HINT[r]}>
                {ROLE_LABEL[r]}
              </option>
            ))}
          </Select>
          <Button type="submit" loading={inviteMutation.isPending}>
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
          className="flex flex-wrap sm:flex-nowrap gap-2"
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
              <option key={r} value={r} title={ROLE_HINT[r]}>
                {ROLE_LABEL[r]}
              </option>
            ))}
          </Select>
          <Button type="submit" loading={teamGrantMutation.isPending}>
            <UserPlus className="w-3.5 h-3.5" /> Grant
          </Button>
          <label className="basis-full flex items-center gap-1.5 text-xs cursor-pointer">
            <input type="checkbox" checked={teamCanDownload} onChange={(e) => setTeamCanDownload(e.target.checked)} />
            Can download a copy of files
          </label>
        </form>
      )}
    </div>
  )
}
