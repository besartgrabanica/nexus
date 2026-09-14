import { useMemo, useState } from 'react'
import {
  addMonths,
  eachDayOfInterval,
  endOfMonth,
  endOfWeek,
  format,
  isSameMonth,
  isToday,
  startOfMonth,
  startOfWeek,
  subMonths,
} from 'date-fns'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { cn } from '@/lib/utils'
import type { PlannerTask } from '@/types'

const WEEKDAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

interface CalendarViewProps {
  tasks: PlannerTask[]
  onTaskClick: (task: PlannerTask) => void
}

/** Hand-rolled month grid — chips on the due_date cell only, no start→due
 * spanning bars (that needs correct handling across week-row boundaries,
 * an explicit v1 cut; GanttView is where date ranges are visualized). */
export function CalendarView({ tasks, onTaskClick }: CalendarViewProps) {
  const [month, setMonth] = useState(() => startOfMonth(new Date()))

  const days = useMemo(() => {
    const start = startOfWeek(startOfMonth(month), { weekStartsOn: 1 })
    const end = endOfWeek(endOfMonth(month), { weekStartsOn: 1 })
    return eachDayOfInterval({ start, end })
  }, [month])

  const tasksByDay = useMemo(() => {
    const map = new Map<string, PlannerTask[]>()
    for (const task of tasks) {
      if (!task.due_date) continue
      const key = task.due_date
      if (!map.has(key)) map.set(key, [])
      map.get(key)!.push(task)
    }
    return map
  }, [tasks])

  return (
    <div>
      <div className="flex items-center justify-between px-1 pb-3">
        <h3 className="font-semibold text-sm">{format(month, 'MMMM yyyy')}</h3>
        <div className="flex gap-1">
          <Button variant="outline" size="icon" onClick={() => setMonth((m) => subMonths(m, 1))}>
            <ChevronLeft className="w-4 h-4" />
          </Button>
          <Button variant="outline" size="sm" onClick={() => setMonth(startOfMonth(new Date()))}>
            Today
          </Button>
          <Button variant="outline" size="icon" onClick={() => setMonth((m) => addMonths(m, 1))}>
            <ChevronRight className="w-4 h-4" />
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-7 border-t border-l border-border">
        {WEEKDAY_LABELS.map((label) => (
          <div key={label} className="border-r border-b border-border px-2 py-1.5 text-xs font-bold uppercase text-muted-foreground">
            {label}
          </div>
        ))}
        {days.map((day) => {
          const key = format(day, 'yyyy-MM-dd')
          const dayTasks = tasksByDay.get(key) ?? []
          return (
            <div
              key={key}
              className={cn(
                'border-r border-b border-border min-h-24 p-1.5 align-top',
                !isSameMonth(day, month) && 'bg-muted/40',
              )}
            >
              <div className={cn('text-xs mb-1', isToday(day) ? 'font-bold text-primary' : 'text-muted-foreground')}>
                {format(day, 'd')}
              </div>
              <div className="space-y-1">
                {dayTasks.map((task) => (
                  <button
                    key={task.id}
                    onClick={() => onTaskClick(task)}
                    className="w-full text-left px-1.5 py-0.5 rounded bg-accent hover:bg-accent/70 text-xs truncate flex items-center gap-1"
                    title={task.title}
                  >
                    <span className={cn('w-1.5 h-1.5 rounded-full shrink-0', statusDotClass(task.status))} />
                    <span className="truncate">{task.title}</span>
                  </button>
                ))}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function statusDotClass(status: PlannerTask['status']): string {
  switch (status) {
    case 'done':
      return 'bg-success'
    case 'blocked':
      return 'bg-destructive'
    case 'in_progress':
      return 'bg-primary'
    default:
      return 'bg-muted-foreground'
  }
}
