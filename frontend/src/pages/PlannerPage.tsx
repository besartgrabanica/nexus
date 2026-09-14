import { useState } from 'react'
import { Plus } from 'lucide-react'
import { usePlannerTasks } from '@/hooks/usePlanner'
import { PlannerTaskDialog } from '@/components/planner/PlannerTaskDialog'
import { TaskListView } from '@/components/planner/TaskListView'
import { ScopePicker } from '@/components/org/ScopePicker'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { usePlannerScopeStore } from '@/store/plannerScope'
import type { PlannerTask } from '@/types'

export function PlannerPage() {
  const scope = usePlannerScopeStore((s) => s.scope)
  const setScope = usePlannerScopeStore((s) => s.setScope)
  const { data: tasks = [], isLoading } = usePlannerTasks(scope)

  const [dialogOpen, setDialogOpen] = useState(false)
  const [editingTask, setEditingTask] = useState<PlannerTask | null>(null)
  const [parentTaskId, setParentTaskId] = useState<string | null>(null)

  function openCreate() {
    setEditingTask(null)
    setParentTaskId(null)
    setDialogOpen(true)
  }

  function openEdit(task: PlannerTask) {
    setEditingTask(task)
    setParentTaskId(null)
    setDialogOpen(true)
  }

  function openSubtask(parentId: string) {
    setEditingTask(null)
    setParentTaskId(parentId)
    setDialogOpen(true)
  }

  return (
    <div className="p-6 max-w-7xl">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">Planner</h1>
        <Button onClick={openCreate} disabled={!scope}>
          <Plus className="w-4 h-4" /> New task
        </Button>
      </div>

      <Card className="p-4 mb-4">
        <div className="text-xs font-bold uppercase text-muted-foreground mb-1.5">Scope</div>
        <div className="max-w-md">
          <ScopePicker value={scope} onChange={setScope} />
        </div>
      </Card>

      {!scope ? (
        <div className="p-8 text-center text-sm text-muted-foreground">Select a scope above to see its tasks.</div>
      ) : isLoading ? (
        <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
      ) : (
        <Card>
          <TaskListView tasks={tasks} onTaskClick={openEdit} onAddSubtask={openSubtask} />
        </Card>
      )}

      <PlannerTaskDialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        task={editingTask}
        defaultScope={scope}
        parentTaskId={parentTaskId}
      />
    </div>
  )
}
