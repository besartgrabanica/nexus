import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { Department, Division, Project } from '@/types'

export function useDepartments() {
  return useQuery({
    queryKey: ['departments'],
    queryFn: async () => (await api.get<Department[]>('/departments')).data,
  })
}

export function useProjects() {
  return useQuery({
    queryKey: ['projects'],
    queryFn: async () => (await api.get<Project[]>('/projects')).data,
  })
}

export function useDivisions(params: { department_id?: string; project_id?: string }) {
  return useQuery({
    queryKey: ['divisions', params],
    queryFn: async () => (await api.get<Division[]>('/divisions', { params })).data,
    enabled: Boolean(params.department_id || params.project_id),
  })
}
