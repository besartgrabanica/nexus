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
    return <div className="empty-state">No tasks yet in this scope.</div>
  }
  if (principals.length === 0) {
    return <div className="empty-state">No one has been assigned a RACI role yet.</div>
  }

  return (
    <div className="overflow-x-auto">
      <table className="data-table">
        <thead>
          <tr>
            <th className="sticky left-0 z-[1] border-r border-border">Task</th>
            {principals.map((p) => (
              <th key={p.key} className="!text-center">
                {p.label}
                {p.isTeam && <span className="block font-normal normal-case tracking-normal text-muted-foreground">(team)</span>}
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
              <tr key={task.id} className="group">
                <td className="border-r border-border sticky left-0 !bg-card group-hover:!bg-muted">
                  <button onClick={() => onTaskClick(task)} className="hover:underline text-left font-medium text-heading">
                    {task.title}
                  </button>
                </td>
                {principals.map((p) => {
                  const role = roleByPrincipal.get(p.key)
                  return (
                    <td key={p.key} className="text-center">
                      {role ? <Badge variant={RACI_VARIANT[role]}>{role[0].toUpperCase()}</Badge> : <span className="text-muted-foreground/40">–</span>}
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
