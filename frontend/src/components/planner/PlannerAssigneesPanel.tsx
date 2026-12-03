import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { usePlannerTaskAssignees } from '@/hooks/usePlanner'
import { useTeams } from '@/hooks/useTeams'
import { UserPicker } from '@/components/shared/UserPicker'
import { Badge, RACI_VARIANT } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'
import { cn } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { RaciRole, UserSearchResult } from '@/types'

const RACI_ROLES: RaciRole[] = ['responsible', 'accountable', 'consulted', 'informed']

/** A not-yet-created task's pending assignee — same shape the create payload
 * needs (user_id XOR team_id + raci_role), plus a display label since there's
 * no PlannerTaskAssignee row (and therefore no user_email/team_name) yet. */
export interface LocalAssignee {
  user_id: string | null
  team_id: string | null
  raci_role: RaciRole
  label: string
}

interface PlannerAssigneesPanelProps {
  /** Edit mode: assignees are read/written live against the API. */
  taskId?: string
  /** Create mode: assignees live only in the parent dialog's state until the
   * task itself is created, then get submitted embedded in the payload. */
  localAssignees?: LocalAssignee[]
  onLocalAssigneesChange?: (assignees: LocalAssignee[]) => void
}

/** "Assigned to" and "RACI" are the same table — this panel just lets you add
 * more people/teams with the other three roles beyond the default Responsible.
 * Near-verbatim structure of DocumentSharePanel (row list, person/team pill
 * toggle, UserPicker or team Select), extended with dual live/local modes so
 * the same UI works both for an existing task and mid-creation. */
export function PlannerAssigneesPanel({ taskId, localAssignees = [], onLocalAssigneesChange }: PlannerAssigneesPanelProps) {
  const queryClient = useQueryClient()
  const { data: liveAssignees = [] } = usePlannerTaskAssignees(taskId)
  const { data: teams = [] } = useTeams()
  const [principalType, setPrincipalType] = useState<'user' | 'team'>('user')
  const [selectedTeamId, setSelectedTeamId] = useState('')
  const [raciRole, setRaciRole] = useState<RaciRole>('responsible')

  const teamsById = Object.fromEntries(teams.map((t) => [t.id, t]))
  const live = Boolean(taskId)

  function invalidate() {
    queryClient.invalidateQueries({ queryKey: ['planner-task-assignees', taskId] })
    queryClient.invalidateQueries({ queryKey: ['planner-task', taskId] })
    queryClient.invalidateQueries({ queryKey: ['planner-tasks'] })
  }

  const addMutation = useMutation({
    mutationFn: async (payload: { user_id?: string; team_id?: string; raci_role: RaciRole }) =>
      api.post(`/planner/tasks/${taskId}/assignees`, payload),
    onSuccess: () => {
      invalidate()
    },
    onError: () => toast('Could not add assignee — they may already be assigned.', 'destructive'),
  })

  const removeMutation = useMutation({
    mutationFn: async (assigneeId: string) => api.delete(`/planner/tasks/${taskId}/assignees/${assigneeId}`),
    onSuccess: () => {
      invalidate()
    },
    onError: () => toast('Could not remove assignee.', 'destructive'),
  })

  function addLocal(next: LocalAssignee) {
    const exists = localAssignees.some((a) => a.user_id === next.user_id && a.team_id === next.team_id)
    if (exists) {
      toast('Already assigned.', 'destructive')
      return
    }
    onLocalAssigneesChange?.([...localAssignees, next])
  }

  function removeLocal(index: number) {
    onLocalAssigneesChange?.(localAssignees.filter((_, i) => i !== index))
  }

  function addUser(user: UserSearchResult) {
    if (live) {
      addMutation.mutate({ user_id: user.id, raci_role: raciRole })
    } else {
      addLocal({ user_id: user.id, team_id: null, raci_role: raciRole, label: user.full_name || user.email })
    }
  }

  function addTeam() {
    if (!selectedTeamId) return
    const team = teamsById[selectedTeamId]
    if (live) {
      addMutation.mutate({ team_id: selectedTeamId, raci_role: raciRole })
    } else {
      addLocal({ user_id: null, team_id: selectedTeamId, raci_role: raciRole, label: team?.name ?? selectedTeamId })
    }
    setSelectedTeamId('')
  }

  return (
    <div className="space-y-3">
      <div className="space-y-1.5">
        {live &&
          liveAssignees.map((assignee) => (
            <div key={assignee.id} className="flex items-center justify-between gap-3 px-3 py-2 rounded-md border border-border text-sm">
              <span>{assignee.team_id ? `${assignee.team_name ?? assignee.team_id} (team)` : assignee.user_email}</span>
              <div className="flex items-center gap-2">
                <Badge variant={RACI_VARIANT[assignee.raci_role]}>{assignee.raci_role}</Badge>
                <button onClick={() => removeMutation.mutate(assignee.id)} className="shrink-0 p-1 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        {!live &&
          localAssignees.map((assignee, index) => (
            <div key={`${assignee.user_id ?? assignee.team_id}`} className="flex items-center justify-between gap-3 px-3 py-2 rounded-md border border-border text-sm">
              <span>{assignee.team_id ? `${assignee.label} (team)` : assignee.label}</span>
              <div className="flex items-center gap-2">
                <Badge variant={RACI_VARIANT[assignee.raci_role]}>{assignee.raci_role}</Badge>
                <button type="button" onClick={() => removeLocal(index)} className="shrink-0 p-1 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        {(live ? liveAssignees.length === 0 : localAssignees.length === 0) && (
          <p className="text-sm text-muted-foreground">No one assigned yet.</p>
        )}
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

      {principalType === 'user' ? (
        <div className="flex gap-2 items-start">
          <div className="flex-1">
            <UserPicker onSelect={addUser} placeholder="Assign a person…" />
          </div>
          <Select value={raciRole} onChange={(e) => setRaciRole(e.target.value as RaciRole)} className="w-36">
            {RACI_ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </Select>
        </div>
      ) : (
        <div className="flex gap-2">
          <Select value={selectedTeamId} onChange={(e) => setSelectedTeamId(e.target.value)}>
            <option value="">Select a team…</option>
            {teams.map((team) => (
              <option key={team.id} value={team.id}>
                {team.name}
              </option>
            ))}
          </Select>
          <Select value={raciRole} onChange={(e) => setRaciRole(e.target.value as RaciRole)} className="w-36">
            {RACI_ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </Select>
          <Button type="button" size="sm" disabled={!selectedTeamId} onClick={addTeam}>
            Add
          </Button>
        </div>
      )}
    </div>
  )
}
