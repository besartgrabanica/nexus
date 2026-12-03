import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Settings } from 'lucide-react'
import api from '@/lib/api'
import { isAdministrator } from '@/lib/roles'
import { useAuthStore } from '@/store/auth'
import { useTeams } from '@/hooks/useTeams'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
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
    <div>
      <PageHeader title="Teams" />

      {isAdministrator(user) && (
        <Card className="mb-4">
          <CardHeader>
            <CardTitle>
              <Plus className="w-4 h-4 text-muted-foreground" /> New team
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                createMutation.mutate()
              }}
              className="flex flex-wrap gap-2"
            >
              <Input
                placeholder="New team name…"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                required
                className="flex-1 min-w-[12rem] max-w-md"
              />
              <Button type="submit" loading={createMutation.isPending}>
                <Plus className="w-4 h-4" /> Create
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      <Card>
        {isLoading ? (
          <div className="empty-state">Loading…</div>
        ) : teams.length === 0 ? (
          <div className="empty-state">No teams yet.</div>
        ) : (
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Team</th>
                  <th>Description</th>
                  <th>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {teams.map((team) => (
                  <tr key={team.id}>
                    <td className="font-semibold text-heading">{team.name}</td>
                    <td className="text-muted-foreground">{team.description || '–'}</td>
                    <td className="text-right whitespace-nowrap">
                      <Button size="sm" variant="outline" onClick={() => setManaging(team)}>
                        <Settings className="w-3.5 h-3.5" /> Manage
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {managing && (
        <Dialog open onClose={() => setManaging(null)} title={managing.name} className="max-w-xl">
          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">Members</h3>
            <TeamMembersPanel teamId={managing.id} />
          </section>
        </Dialog>
      )}
    </div>
  )
}
