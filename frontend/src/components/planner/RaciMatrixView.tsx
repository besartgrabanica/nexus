import { useMemo } from 'react'
import { Badge, RACI_VARIANT } from '@/components/ui/Badge'
import type { PlannerTask, RaciRole } from '@/types'

interface Principal {
  key: string
  label: string
  isTeam: boolean
}

function principalsFromTasks(tasks: PlannerTask[]): Principal[] {
  const byKey = new Map<string, Principal>()
  for (const task of tasks) {
    for (const assignee of task.assignees) {
      const key = assignee.user_id ?? assignee.team_id!
      if (!byKey.has(key)) {
        byKey.set(key, {
          key,
          label: assignee.team_id ? assignee.team_name ?? 'Team' : assignee.user_email ?? 'Unknown',
          isTeam: Boolean(assignee.team_id),
        })
      }
    }
  }
  return Array.from(byKey.values()).sort((a, b) => a.label.localeCompare(b.label))
}

interface RaciMatrixViewProps {
  tasks: PlannerTask[]
  onTaskClick: (task: PlannerTask) => void
}

/** Rows = tasks in the current scope, columns = every distinct principal
 * (person or team) that has a RACI role on at least one of them, deduped
 * across the whole task list — no separate backend endpoint needed, since
 * GET /planner/tasks already returns every task's assignees eager-loaded. */
export function RaciMatrixView({ tasks, onTaskClick }: RaciMatrixViewProps) {
  const principals = useMemo(() => principalsFromTasks(tasks), [tasks])

  if (tasks.length === 0) {
    return <div className="p-8 text-center text-sm text-muted-foreground">No tasks yet in this scope.</div>
  }
  if (principals.length === 0) {
    return <div className="p-8 text-center text-sm text-muted-foreground">No one has been assigned a RACI role yet.</div>
  }

  return (
    <div className="overflow-x-auto">
      <table className="text-sm border-collapse">
        <thead>
          <tr>
            <th className="text-left px-3 py-2 border-b border-r border-border sticky left-0 bg-card">Task</th>
            {principals.map((p) => (
              <th key={p.key} className="px-3 py-2 border-b border-border text-xs font-bold uppercase text-muted-foreground whitespace-nowrap">
                {p.label}
                {p.isTeam && <span className="block font-normal normal-case text-muted-foreground/70">(team)</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tasks.map((task) => {
            const roleByPrincipal = new Map<string, RaciRole>()
            for (const assignee of task.assignees) {
              roleByPrincipal.set(assignee.user_id ?? assignee.team_id!, assignee.raci_role)
            }
            return (
              <tr key={task.id} className="border-b border-border last:border-0">
                <td className="px-3 py-2 border-r border-border sticky left-0 bg-card">
                  <button onClick={() => onTaskClick(task)} className="hover:underline text-left">
                    {task.title}
                  </button>
                </td>
                {principals.map((p) => {
                  const role = roleByPrincipal.get(p.key)
                  return (
                    <td key={p.key} className="px-3 py-2 text-center">
                      {role ? <Badge variant={RACI_VARIANT[role]}>{role[0].toUpperCase()}</Badge> : <span className="text-muted-foreground/30">—</span>}
                    </td>
                  )
                })}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
