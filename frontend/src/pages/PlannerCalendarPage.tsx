import { useState } from 'react'
import { Plus } from 'lucide-react'
import { usePlannerTasks } from '@/hooks/usePlanner'
import { CalendarView } from '@/components/planner/CalendarView'
import { PlannerTaskDialog } from '@/components/planner/PlannerTaskDialog'
import { ScopePicker } from '@/components/org/ScopePicker'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/layout/PageHeader'
import { usePlannerScopeStore } from '@/store/plannerScope'
import type { PlannerTask } from '@/types'

export function PlannerCalendarPage() {
  const scope = usePlannerScopeStore((s) => s.scope)
  const setScope = usePlannerScopeStore((s) => s.setScope)
  const { data: tasks = [], isLoading } = usePlannerTasks(scope)

  const [dialogOpen, setDialogOpen] = useState(false)
  const [editingTask, setEditingTask] = useState<PlannerTask | null>(null)

  function openCreate() {
    setEditingTask(null)
    setDialogOpen(true)
  }

  function openEdit(task: PlannerTask) {
    setEditingTask(task)
    setDialogOpen(true)
  }

  return (
    <div>
      <PageHeader
        title="Calendar"
        parents={[{ label: 'Planner', to: '/planner' }]}
        actions={
          <Button onClick={openCreate} disabled={!scope}>
            <Plus className="w-4 h-4" /> New task
          </Button>
        }
      />

      <div className="filter-bar">
        <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Scope</span>
        <div className="w-full max-w-md">
          <ScopePicker value={scope} onChange={setScope} />
        </div>
      </div>

      {!scope ? (
        <Card className="empty-state">Select a scope above to see its tasks.</Card>
      ) : isLoading ? (
        <Card className="empty-state">Loading…</Card>
      ) : (
        <Card className="p-4">
          <CalendarView tasks={tasks} onTaskClick={openEdit} />
        </Card>
      )}

      <PlannerTaskDialog open={dialogOpen} onClose={() => setDialogOpen(false)} task={editingTask} defaultScope={scope} />
    </div>
  )
}
