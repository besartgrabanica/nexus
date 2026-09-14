import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, Send } from 'lucide-react'
import api from '@/lib/api'
import { useDocuments } from '@/hooks/useDocuments'
import { usePlaneConnection, usePlannerTaskPlaneLink } from '@/hooks/usePlane'
import { PlannerAssigneesPanel, type LocalAssignee } from '@/components/planner/PlannerAssigneesPanel'
import { ScopePicker } from '@/components/org/ScopePicker'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { Input, Select, Textarea } from '@/components/ui/Input'
import { formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { PlannerTask, PlannerTaskStatus, ScopeRef } from '@/types'

const STATUSES: PlannerTaskStatus[] = ['not_started', 'in_progress', 'blocked', 'done', 'cancelled']
const TASK_TYPE_SUGGESTIONS = ['upload', 'create', 'review', 'revise', 'update']

function scopeFromTask(task: PlannerTask): ScopeRef | null {
  if (task.department_id) return { type: 'department', id: task.department_id }
  if (task.project_id) return { type: 'project', id: task.project_id }
  if (task.division_id) return { type: 'division', id: task.division_id }
  return null
}

function scopeFilters(scope: ScopeRef | null) {
  return scope ? { [`${scope.type}_id`]: scope.id } : {}
}

interface PlannerTaskDialogProps {
  open: boolean
  onClose: () => void
  /** When set, edits this task in place instead of creating a new one. */
  task?: PlannerTask | null
  /** Create-mode only: pre-fills the scope (e.g. the Planner page's currently selected scope). */
  defaultScope?: ScopeRef | null
  /** Create-mode only: creates this task as a subtask of the given parent. */
  parentTaskId?: string | null
}

/** Create/edit dialog for a Planner task — mirrors ThreadsPage's dialog shape
 * (inline mutation, local form state) but supports both modes in one
 * component, since Planner has no separate detail page. */
export function PlannerTaskDialog({ open, onClose, task = null, defaultScope = null, parentTaskId = null }: PlannerTaskDialogProps) {
  const queryClient = useQueryClient()
  const isEdit = task !== null

  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [taskType, setTaskType] = useState('')
  const [status, setStatus] = useState<PlannerTaskStatus>('not_started')
  const [scope, setScope] = useState<ScopeRef | null>(defaultScope)
  const [startDate, setStartDate] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [documentIds, setDocumentIds] = useState<string[]>([])
  const [localAssignees, setLocalAssignees] = useState<LocalAssignee[]>([])

  useEffect(() => {
    if (!open) return
    if (task) {
      setTitle(task.title)
      setDescription(task.description ?? '')
      setTaskType(task.task_type)
      setStatus(task.status)
      setScope(scopeFromTask(task))
      setStartDate(task.start_date ?? '')
      setDueDate(task.due_date ?? '')
    } else {
      setTitle('')
      setDescription('')
      setTaskType('')
      setStatus('not_started')
      setScope(defaultScope)
      setStartDate('')
      setDueDate('')
      setDocumentIds([])
      setLocalAssignees([])
    }
  }, [open, task, defaultScope])

  const { data: scopedDocuments = [] } = useDocuments(scopeFilters(scope))

  function invalidateTasks() {
    queryClient.invalidateQueries({ queryKey: ['planner-tasks'] })
    if (task) queryClient.invalidateQueries({ queryKey: ['planner-task', task.id] })
  }

  const createMutation = useMutation({
    mutationFn: async () =>
      api.post('/planner/tasks', {
        title,
        description: description || null,
        task_type: taskType,
        status,
        parent_task_id: parentTaskId,
        ...scopeFilters(scope),
        start_date: startDate || null,
        due_date: dueDate || null,
        document_ids: documentIds,
        assignees: localAssignees.map((a) => ({ user_id: a.user_id, team_id: a.team_id, raci_role: a.raci_role })),
      }),
    onSuccess: () => {
      toast('Task created')
      invalidateTasks()
      onClose()
    },
    onError: () => toast('Could not create task — check your access to the selected scope and documents.', 'destructive'),
  })

  const updateMutation = useMutation({
    mutationFn: async () =>
      api.patch(`/planner/tasks/${task!.id}`, {
        title,
        description: description || null,
        task_type: taskType,
        status,
        start_date: startDate || null,
        clear_start_date: !startDate,
        due_date: dueDate || null,
        clear_due_date: !dueDate,
      }),
    onSuccess: () => {
      toast('Task updated')
      invalidateTasks()
      onClose()
    },
    onError: () => toast('Could not update task.', 'destructive'),
  })

  const linkDocumentMutation = useMutation({
    mutationFn: async (documentId: string) => api.post(`/planner/tasks/${task!.id}/documents`, { document_id: documentId }),
    onSuccess: invalidateTasks,
    onError: () => toast('Could not link document — check your access to it.', 'destructive'),
  })

  const unlinkDocumentMutation = useMutation({
    mutationFn: async (taskDocumentId: string) => api.delete(`/planner/tasks/${task!.id}/documents/${taskDocumentId}`),
    onSuccess: invalidateTasks,
    onError: () => toast('Could not unlink document.', 'destructive'),
  })

  function toggleDocument(documentId: string, checked: boolean) {
    if (isEdit) {
      if (checked) {
        linkDocumentMutation.mutate(documentId)
      } else {
        const link = task!.documents.find((d) => d.document_id === documentId)
        if (link) unlinkDocumentMutation.mutate(link.id)
      }
    } else {
      setDocumentIds((ids) => (checked ? [...ids, documentId] : ids.filter((id) => id !== documentId)))
    }
  }

  const linkedDocumentIds = isEdit ? task!.documents.map((d) => d.document_id) : documentIds
  const pending = createMutation.isPending || updateMutation.isPending

  const { data: planeConnection } = usePlaneConnection()
  const { data: planeLink } = usePlannerTaskPlaneLink(task?.id)
  const pushToPlaneMutation = useMutation({
    mutationFn: async () => api.post(`/plane/planner/tasks/${task!.id}/push`),
    onSuccess: () => {
      toast(planeLink ? 'Updated in Plane' : 'Pushed to Plane')
      queryClient.invalidateQueries({ queryKey: ['planner-task-plane-link', task!.id] })
    },
    onError: () => toast('Could not push to Plane — check your connection and project.', 'destructive'),
  })

  return (
    <Dialog open={open} onClose={onClose} title={isEdit ? 'Edit task' : parentTaskId ? 'New subtask' : 'New task'} className="max-w-xl">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (isEdit) updateMutation.mutate()
          else createMutation.mutate()
        }}
        className="space-y-4"
      >
        <Input placeholder="Title" value={title} onChange={(e) => setTitle(e.target.value)} required />
        <Textarea placeholder="Description (optional)" value={description} onChange={(e) => setDescription(e.target.value)} rows={2} />

        <div className="grid grid-cols-2 gap-2">
          <div>
            <Input
              list="planner-task-type-suggestions"
              placeholder="Task type (e.g. review)"
              value={taskType}
              onChange={(e) => setTaskType(e.target.value)}
              required
            />
            <datalist id="planner-task-type-suggestions">
              {TASK_TYPE_SUGGESTIONS.map((t) => (
                <option key={t} value={t} />
              ))}
            </datalist>
          </div>
          <Select value={status} onChange={(e) => setStatus(e.target.value as PlannerTaskStatus)}>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s.replace('_', ' ')}
              </option>
            ))}
          </Select>
        </div>

        <div>
          <div className="text-xs font-bold uppercase text-muted-foreground mb-1.5">Scope</div>
          <ScopePicker value={scope} onChange={setScope} />
          {isEdit && <p className="text-xs text-muted-foreground mt-1">Scope can't be changed after a task is created.</p>}
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div>
            <div className="text-xs font-bold uppercase text-muted-foreground mb-1.5">Start date</div>
            <Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
          </div>
          <div>
            <div className="text-xs font-bold uppercase text-muted-foreground mb-1.5">Due date</div>
            <Input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
          </div>
        </div>

        <div>
          <div className="text-xs font-bold uppercase text-muted-foreground mb-1.5">Documents (optional)</div>
          <div className="max-h-40 overflow-auto rounded-md border border-border divide-y divide-border">
            {scopedDocuments.length === 0 && (
              <div className="px-3 py-2 text-sm text-muted-foreground">
                {scope ? 'No documents in this scope.' : 'Select a scope to see its documents.'}
              </div>
            )}
            {scopedDocuments.map((doc) => (
              <label key={doc.id} className="flex items-center gap-2 px-3 py-2 text-sm cursor-pointer hover:bg-accent">
                <input
                  type="checkbox"
                  checked={linkedDocumentIds.includes(doc.id)}
                  onChange={(e) => toggleDocument(doc.id, e.target.checked)}
                />
                {doc.title}
              </label>
            ))}
          </div>
        </div>

        <div>
          <div className="text-xs font-bold uppercase text-muted-foreground mb-1.5">Assignees / RACI</div>
          {isEdit ? (
            <PlannerAssigneesPanel taskId={task!.id} />
          ) : (
            <PlannerAssigneesPanel localAssignees={localAssignees} onLocalAssigneesChange={setLocalAssignees} />
          )}
        </div>

        {isEdit && planeConnection && (
          <div>
            <div className="text-xs font-bold uppercase text-muted-foreground mb-1.5">Plane</div>
            <div className="flex items-center justify-between px-3 py-2 rounded-md border border-border text-sm">
              {planeLink ? (
                <span className="flex items-center gap-1.5 text-muted-foreground">
                  Synced to Plane · {formatDateTime(planeLink.last_pushed_at)}
                  {planeLink.plane_issue_url && (
                    <a href={planeLink.plane_issue_url} target="_blank" rel="noreferrer" className="hover:text-foreground">
                      <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                  )}
                </span>
              ) : (
                <span className="text-muted-foreground">Not pushed to Plane yet.</span>
              )}
              <Button
                type="button"
                variant="outline"
                size="sm"
                loading={pushToPlaneMutation.isPending}
                onClick={() => pushToPlaneMutation.mutate()}
              >
                <Send className="w-3.5 h-3.5" /> {planeLink ? 'Push again' : 'Push to Plane'}
              </Button>
            </div>
          </div>
        )}

        <Button type="submit" loading={pending} disabled={!scope} className="w-full">
          {isEdit ? 'Save changes' : 'Create task'}
        </Button>
      </form>
    </Dialog>
  )
}
