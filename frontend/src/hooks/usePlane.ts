import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { PlaneConnection, PlaneModule, PlaneProject, PlannerTaskPlaneLink } from '@/types'

export function usePlaneConnection() {
  return useQuery({
    queryKey: ['plane-connection'],
    queryFn: async () => (await api.get<PlaneConnection | null>('/plane/connection')).data,
  })
}

export function usePlaneProjects(enabled: boolean) {
  return useQuery({
    queryKey: ['plane-projects'],
    queryFn: async () => (await api.get<PlaneProject[]>('/plane/connection/projects')).data,
    enabled,
  })
}

export function usePlaneModules(enabled: boolean) {
  return useQuery({
    queryKey: ['plane-modules'],
    queryFn: async () => (await api.get<PlaneModule[]>('/plane/connection/modules')).data,
    enabled,
  })
}

export function usePlannerTaskPlaneLink(taskId: string | null | undefined) {
  return useQuery({
    queryKey: ['planner-task-plane-link', taskId],
    queryFn: async () => (await api.get<PlannerTaskPlaneLink | null>(`/plane/planner/tasks/${taskId}/link`)).data,
    enabled: Boolean(taskId),
  })
}
