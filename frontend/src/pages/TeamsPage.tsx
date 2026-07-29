import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Settings } from 'lucide-react'
import api from '@/lib/api'
import { useAuthStore } from '@/store/auth'
import { useTeams } from '@/hooks/useTeams'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Dialog } from '@/components/ui/Dialog'
import { TeamMembersPanel } from '@/components/org/TeamMembersPanel'
import { toast } from '@/store/toast'
import type { Team } from '@/types'

export function TeamsPage() {
  const user = useAuthStore((s) => s.user)
  const queryClient = useQueryClient()
  const { data: teams = [], isLoading } = useTeams()
  const [newName, setNewName] = useState('')
  const [managing, setManaging] = useState<Team | null>(null)

  const createMutation = useMutation({
    mutationFn: async () => api.post('/teams', { name: newName }),
    onSuccess: () => {
      toast('Team created')
      setNewName('')
      queryClient.invalidateQueries({ queryKey: ['teams'] })
    },
    onError: () => toast('Could not create team.', 'destructive'),
  })

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <h1 className="text-xl font-bold mb-6">Teams</h1>

      {user?.is_superadmin && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            createMutation.mutate()
          }}
          className="flex gap-2 mb-4"
        >
          <Input placeholder="New team name…" value={newName} onChange={(e) => setNewName(e.target.value)} required />
          <Button type="submit" loading={createMutation.isPending}>
            <Plus className="w-4 h-4" /> Create
          </Button>
        </form>
      )}

      <Card>
        {isLoading ? (
          <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
        ) : teams.length === 0 ? (
          <div className="p-8 text-center text-sm text-muted-foreground">No teams yet.</div>
        ) : (
          <ul>
            {teams.map((team) => (
              <li key={team.id} className="flex items-center justify-between px-5 py-3 border-b border-border last:border-0">
                <div>
                  <div className="font-medium text-sm">{team.name}</div>
                  {team.description && <div className="text-xs text-muted-foreground">{team.description}</div>}
                </div>
                <Button size="sm" variant="outline" onClick={() => setManaging(team)}>
                  <Settings className="w-3.5 h-3.5" /> Manage
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {managing && (
        <Dialog open onClose={() => setManaging(null)} title={managing.name} className="max-w-xl">
          <section>
            <h3 className="text-xs font-bold uppercase text-muted-foreground mb-2">Members</h3>
            <TeamMembersPanel teamId={managing.id} />
          </section>
        </Dialog>
      )}
    </div>
  )
}
