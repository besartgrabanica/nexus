import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { Subscription } from '@/types'

export function useMySubscriptions() {
  return useQuery({
    queryKey: ['subscriptions', 'mine'],
    queryFn: async () => (await api.get<Subscription[]>('/subscriptions/mine')).data,
  })
}
