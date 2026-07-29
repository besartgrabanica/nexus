import { useMutation } from '@tanstack/react-query'
import api from '@/lib/api'
import type { AiQueryResponse, ScopeRef } from '@/types'

export interface AiQueryRequest {
  question: string
  scope?: ScopeRef | null
}

export function useAiQuery() {
  return useMutation({
    mutationFn: async (payload: AiQueryRequest) => (await api.post<AiQueryResponse>('/ai/query', payload)).data,
  })
}
