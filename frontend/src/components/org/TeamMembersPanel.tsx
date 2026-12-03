import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { useTeamMembers } from '@/hooks/useTeams'
import { UserPicker } from '@/components/shared/UserPicker'
import { toast } from '@/store/toast'
import type { UserSearchResult } from '@/types'

export function TeamMembersPanel({ teamId }: { teamId: string }) {
  const queryClient = useQueryClient()
  const { data: members = [] } = useTeamMembers(teamId)

  const addMutation = useMutation({
    mutationFn: async (user: UserSearchResult) => api.post(`/teams/${teamId}/members`, { user_id: user.id }),
    onSuccess: () => {
      toast('Member added')
      queryClient.invalidateQueries({ queryKey: ['team-members', teamId] })
    },
    onError: () => toast('Could not add member.', 'destructive'),
  })

  const removeMutation = useMutation({
    mutationFn: async (userId: string) => api.delete(`/teams/${teamId}/members/${userId}`),
    onSuccess: () => {
      toast('Member removed')
      queryClient.invalidateQueries({ queryKey: ['team-members', teamId] })
    },
    onError: () => toast('Could not remove member.', 'destructive'),
  })

  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        {members.length === 0 && <p className="text-sm text-muted-foreground">No members yet.</p>}
        {members.map((member) => (
          <div key={member.id} className="flex items-center justify-between gap-3 px-3 py-2 rounded-md border border-border text-sm">
            <div>
              <div className="font-medium">{member.full_name}</div>
              <div className="text-xs text-muted-foreground">{member.email}</div>
            </div>
            <button onClick={() => removeMutation.mutate(member.user_id)} className="shrink-0 p-1 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10">
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
      </div>

      <UserPicker onSelect={(user) => addMutation.mutate(user)} placeholder="Add a member…" />
    </div>
  )
}
