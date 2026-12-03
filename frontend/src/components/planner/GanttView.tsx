import { useMemo } from 'react'
import { addDays, differenceInCalendarDays, eachDayOfInterval, format, isSameMonth, isToday, parseISO } from 'date-fns'
import { cn } from '@/lib/utils'
import type { PlannerTask } from '@/types'

const DAY_WIDTH = 32 // px — must match the w-8 used for each header/grid cell

interface GanttRow {
  task: PlannerTask
  depth: number
}

/** Only tasks with both start_date and due_date appear (undated/half-dated
 * tasks have nothing to draw a bar for). Subtasks nest under their parent
 * only when the parent is also fully dated and therefore also visible;
 * otherwise a dated subtask still surfaces at the top level rather than
 * silently disappearing. */
function buildRows(tasks: PlannerTask[]): GanttRow[] {
  const dated = tasks.filter((t) => t.start_date && t.due_date)
  const datedIds = new Set(dated.map((t) => t.id))
  const byParent = new Map<string | null, PlannerTask[]>()
  for (const t of dated) {
    const key = t.parent_task_id && datedIds.has(t.parent_task_id) ? t.parent_task_id : null
    if (!byParent.has(key)) byParent.set(key, [])
    byParent.get(key)!.push(t)
  }
  const rows: GanttRow[] = []
  const walk = (parentId: string | null, depth: number) => {
    for (const task of (byParent.get(parentId) ?? []).sort((a, b) => (a.start_date ?? '').localeCompare(b.start_date ?? ''))) {
      rows.push({ task, depth })
      walk(task.id, depth + 1)
    }
  }
  walk(null, 0)
  return rows
}

function statusBarClass(status: PlannerTask['status']): string {
  switch (status) {
    case 'done':
      return 'bg-success'
    case 'blocked':
      return 'bg-destructive'
    case 'in_progress':
      return 'bg-primary'
    case 'cancelled':
      return 'bg-muted-foreground/60'
    default:
      return 'bg-muted-foreground'
  }
}

interface GanttViewProps {
  tasks: PlannerTask[]
  onTaskClick: (task: PlannerTask) => void
}

/** Hand-rolled, read-only Gantt — no drag-resize, no dependency arrows, no
 * zoom (explicit v1 cuts; this app has zero chart dependencies and any
 * off-the-shelf Gantt package would ship its own clashing CSS for a
 * read-only view). Date range is the min start_date to max due_date across
 * all fully-dated visible tasks. */
export function GanttView({ tasks, onTaskClick }: GanttViewProps) {
  const rows = useMemo(() => buildRows(tasks), [tasks])

  const { rangeStart, days } = useMemo(() => {
    if (rows.length === 0) return { rangeStart: new Date(), days: [] as Date[] }
    const starts = rows.map((r) => parseISO(r.task.start_date!))
    const ends = rows.map((r) => parseISO(r.task.due_date!))
    const min = new Date(Math.min(...starts.map((d) => d.getTime())))
    const max = new Date(Math.max(...ends.map((d) => d.getTime())))
    return { rangeStart: min, days: eachDayOfInterval({ start: min, end: addDays(max, 1) }) }
  }, [rows])

  if (rows.length === 0) {
    return (
      <div className="empty-state">
        No tasks with both a start and due date yet — the Gantt chart only shows fully-scheduled tasks.
      </div>
    )
  }

  return (
    <div className="overflow-x-auto">
      <div style={{ width: days.length * DAY_WIDTH + 240 }}>
        <div className="flex border-b-2 border-border sticky top-0 bg-muted z-10">
          <div className="w-60 shrink-0" />
          {days.map((day) => (
            <div
              key={day.toISOString()}
              className={cn(
                'w-8 shrink-0 text-center text-[0.65rem] py-1 border-l border-border text-muted-foreground',
                isToday(day) && 'bg-primary text-white font-bold',
                !isSameMonth(day, rangeStart) && 'border-l-2',
              )}
            >
              {format(day, 'd')}
            </div>
          ))}
        </div>
        {rows.map(({ task, depth }) => {
          const offset = differenceInCalendarDays(parseISO(task.start_date!), rangeStart)
          const span = differenceInCalendarDays(parseISO(task.due_date!), parseISO(task.start_date!)) + 1
          return (
            <div key={task.id} className="flex items-center border-b border-border last:border-0 h-9 hover:bg-muted">
              <div className="w-60 shrink-0 pr-2 truncate text-sm" style={{ paddingLeft: `${depth * 16 + 8}px` }}>
                <button onClick={() => onTaskClick(task)} className="hover:underline truncate max-w-full font-medium text-heading">
                  {task.title}
                </button>
              </div>
              <div className="relative flex-1" style={{ width: days.length * DAY_WIDTH, height: '1.5rem' }}>
                <button
                  onClick={() => onTaskClick(task)}
                  className={cn('absolute top-0 h-6 rounded opacity-90 hover:opacity-100 flex items-center px-2', statusBarClass(task.status))}
                  style={{ left: offset * DAY_WIDTH, width: Math.max(span * DAY_WIDTH - 2, 8) }}
                  title={`${task.title} (${task.start_date} → ${task.due_date})`}
                >
                  <span className="text-[0.68rem] font-semibold text-white truncate">{task.title}</span>
                </button>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
