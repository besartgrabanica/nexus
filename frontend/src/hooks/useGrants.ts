import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { Grant, User } from '@/types'

type ScopeParam = { department_id: string } | { project_id: string } | { division_id: string }

export function useGrants(scope: ScopeParam) {
  return useQuery({
    queryKey: ['grants', scope],
    queryFn: async () => (await api.get<Grant[]>('/grants', { params: scope })).data,
  })
}

export function useScopedUsers(scope: ScopeParam) {
  return useQuery({
    queryKey: ['users', scope],
    queryFn: async () => (await api.get<User[]>('/users', { params: scope })).data,
  })
}
