import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Share2, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { useDocumentShares } from '@/hooks/useDocumentShares'
import { useTeams } from '@/hooks/useTeams'
import { UserPicker } from '@/components/shared/UserPicker'
import { Badge, ROLE_VARIANT } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'
import { cn } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { GrantRole, UserSearchResult } from '@/types'

const ROLES: GrantRole[] = ['viewer', 'uploader', 'editor', 'admin']

/** Direct, additive sharing of one document with a specific person or team —
 * a distinct feature from ShareLinkDialog's external anonymous token links.
 * Mirrors GrantsPanel's row-list-plus-trash idiom. */
export function DocumentSharePanel({ documentId }: { documentId: string }) {
  const queryClient = useQueryClient()
  const { data: shares = [] } = useDocumentShares(documentId)
  const { data: teams = [] } = useTeams()
  const [principalType, setPrincipalType] = useState<'user' | 'team'>('user')
  const [selectedTeamId, setSelectedTeamId] = useState('')
  const [role, setRole] = useState<GrantRole>('viewer')

  const teamsById = Object.fromEntries(teams.map((t) => [t.id, t]))

  function invalidate() {
    queryClient.invalidateQueries({ queryKey: ['document-shares', documentId] })
  }

  const shareWithUserMutation = useMutation({
    mutationFn: async (user: UserSearchResult) => api.post(`/documents/${documentId}/shares`, { user_id: user.id, role }),
    onSuccess: () => {
      toast('Document shared')
      invalidate()
    },
    onError: () => toast('Could not share — check your permissions, or they may already have access.', 'destructive'),
  })

  const shareWithTeamMutation = useMutation({
    mutationFn: async () => api.post(`/documents/${documentId}/shares`, { team_id: selectedTeamId, role }),
    onSuccess: () => {
      toast('Document shared with team')
      setSelectedTeamId('')
      invalidate()
    },
    onError: () => toast('Could not share — check your permissions, or the team may already have access.', 'destructive'),
  })

  const revokeMutation = useMutation({
    mutationFn: async (shareId: string) => api.delete(`/documents/${documentId}/shares/${shareId}`),
    onSuccess: () => {
      toast('Share revoked')
      invalidate()
    },
    onError: () => toast('Could not revoke share.', 'destructive'),
  })

  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        {shares.length === 0 && <p className="text-sm text-muted-foreground">Not shared with anyone directly.</p>}
        {shares.map((share) => (
          <div key={share.id} className="flex items-center justify-between px-3 py-2 rounded-md border border-border text-sm">
            <span>{share.team_id ? `${teamsById[share.team_id]?.name ?? share.team_id} (team)` : share.user_id}</span>
            <div className="flex items-center gap-2">
              <Badge variant={ROLE_VARIANT[share.role]}>{share.role}</Badge>
              <button onClick={() => revokeMutation.mutate(share.id)} className="text-muted-foreground hover:text-destructive">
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
        <div className="flex gap-2 items-start">
          <div className="flex-1">
            <UserPicker onSelect={(user) => shareWithUserMutation.mutate(user)} placeholder="Share with a person…" />
          </div>
          <Select value={role} onChange={(e) => setRole(e.target.value as GrantRole)} className="w-32">
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </Select>
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            shareWithTeamMutation.mutate()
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
          <Select value={role} onChange={(e) => setRole(e.target.value as GrantRole)} className="w-32">
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </Select>
          <Button type="submit" size="sm" loading={shareWithTeamMutation.isPending}>
            <Share2 className="w-3.5 h-3.5" /> Share
          </Button>
        </form>
      )}
    </div>
  )
}
