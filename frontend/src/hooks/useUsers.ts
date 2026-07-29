import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { UserSearchResult } from '@/types'

export function useUserSearch(q: string) {
  return useQuery({
    queryKey: ['user-search', q],
    queryFn: async () => (await api.get<UserSearchResult[]>('/users/search', { params: { q } })).data,
    enabled: q.trim().length >= 2,
  })
}
