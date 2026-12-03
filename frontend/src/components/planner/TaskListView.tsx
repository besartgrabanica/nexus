import { useMemo, useState } from 'react'
import { ChevronDown, ChevronRight, Plus } from 'lucide-react'
import { Badge, PLANNER_STATUS_VARIANT } from '@/components/ui/Badge'
import { formatDate } from '@/lib/utils'
import { cn } from '@/lib/utils'
import type { PlannerTask } from '@/types'

interface TreeNode {
  task: PlannerTask
  children: TreeNode[]
}

function buildTree(tasks: PlannerTask[]): TreeNode[] {
  const byParent = new Map<string | null, PlannerTask[]>()
  for (const t of tasks) {
    const key = t.parent_task_id
    if (!byParent.has(key)) byParent.set(key, [])
    byParent.get(key)!.push(t)
  }
  const build = (parentId: string | null): TreeNode[] =>
    (byParent.get(parentId) ?? [])
      .sort((a, b) => a.created_at.localeCompare(b.created_at))
      .map((task) => ({ task, children: build(task.id) }))
  return build(null)
}

function assigneeLabel(task: PlannerTask): string {
  if (task.assignees.length === 0) return 'Unassigned'
  return task.assignees.map((a) => a.team_id ? `${a.team_name ?? 'Team'}` : (a.user_email ?? 'Unknown')).join(', ')
}

interface TaskListViewProps {
  tasks: PlannerTask[]
  onTaskClick: (task: PlannerTask) => void
  onAddSubtask: (parentTaskId: string) => void
}

export function TaskListView({ tasks, onTaskClick, onAddSubtask }: TaskListViewProps) {
  const tree = useMemo(() => buildTree(tasks), [tasks])

  if (tasks.length === 0) {
    return <div className="empty-state">No tasks yet in this scope.</div>
  }

  return (
    <div className="text-sm overflow-x-auto">
      <div className="grid grid-cols-[minmax(12rem,1fr)_6rem_8rem_12rem_7rem] gap-3 px-3 py-2.5 text-xs font-semibold uppercase tracking-[0.04em] text-muted-foreground bg-muted border-b-2 border-border rounded-t-[9px] min-w-[46rem]">
        <div>Task</div>
        <div>Type</div>
        <div>Status</div>
        <div>Assignees</div>
        <div>Due</div>
      </div>
      {tree.map((node) => (
        <TaskRow key={node.task.id} node={node} depth={0} onTaskClick={onTaskClick} onAddSubtask={onAddSubtask} />
      ))}
    </div>
  )
}

function TaskRow({
  node,
  depth,
  onTaskClick,
  onAddSubtask,
}: {
  node: TreeNode
  depth: number
  onTaskClick: (task: PlannerTask) => void
  onAddSubtask: (parentTaskId: string) => void
}) {
  const [expanded, setExpanded] = useState(true)
  const hasChildren = node.children.length > 0

  return (
    <div>
      <div
        className="grid grid-cols-[minmax(12rem,1fr)_6rem_8rem_12rem_7rem] gap-3 px-3 py-2.5 border-b border-border hover:bg-muted items-center min-w-[46rem]"
      >
        <div className="flex items-center gap-1 min-w-0" style={{ paddingLeft: `${depth * 20}px` }}>
          <button
            onClick={() => setExpanded((v) => !v)}
            className={cn('w-4 h-4 flex items-center justify-center text-muted-foreground shrink-0', !hasChildren && 'invisible')}
          >
            {expanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
          </button>
          <button onClick={() => onTaskClick(node.task)} className="truncate text-left hover:underline font-semibold text-heading">
            {node.task.title}
          </button>
          <button
            onClick={() => onAddSubtask(node.task.id)}
            title="Add subtask"
            className="shrink-0 p-0.5 rounded text-muted-foreground hover:text-heading hover:bg-accent"
          >
            <Plus className="w-3.5 h-3.5" />
          </button>
        </div>
        <div className="text-muted-foreground text-xs capitalize">{node.task.task_type}</div>
        <div>
          <Badge dot variant={PLANNER_STATUS_VARIANT[node.task.status]}>{node.task.status.replace('_', ' ')}</Badge>
        </div>
        <div className="text-xs text-muted-foreground truncate max-w-[12rem]">{assigneeLabel(node.task)}</div>
        <div className="text-xs text-muted-foreground whitespace-nowrap tabular-nums">{formatDate(node.task.due_date)}</div>
      </div>
      {expanded &&
        node.children.map((child) => (
          <TaskRow key={child.task.id} node={child} depth={depth + 1} onTaskClick={onTaskClick} onAddSubtask={onAddSubtask} />
        ))}
    </div>
  )
}
