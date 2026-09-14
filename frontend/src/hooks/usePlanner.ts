import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { PlannerTask, PlannerTaskAssignee, ScopeRef } from '@/types'

function scopeParams(scope: ScopeRef | null) {
  return scope ? { [`${scope.type}_id`]: scope.id } : {}
}

/** Loads every task in a scope in one call — the single data source the
 * whole Planner page (To-Do, Calendar, Gantt, RACI tabs) needs, since
 * documents/assignees are eager-loaded on each task. */
export function usePlannerTasks(scope: ScopeRef | null) {
  return useQuery({
    queryKey: ['planner-tasks', scope],
    queryFn: async () => (await api.get<PlannerTask[]>('/planner/tasks', { params: scopeParams(scope) })).data,
    enabled: Boolean(scope),
  })
}

export function usePlannerTask(taskId: string | null | undefined) {
  return useQuery({
    queryKey: ['planner-task', taskId],
    queryFn: async () => (await api.get<PlannerTask>(`/planner/tasks/${taskId}`)).data,
    enabled: Boolean(taskId),
  })
}

export function usePlannerTaskAssignees(taskId: string | null | undefined) {
  return useQuery({
    queryKey: ['planner-task-assignees', taskId],
    queryFn: async () => (await api.get<PlannerTaskAssignee[]>(`/planner/tasks/${taskId}/assignees`)).data,
    enabled: Boolean(taskId),
  })
}
