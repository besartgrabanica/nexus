import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { ApprovalRequest } from '@/types'

export function useApprovals(documentId: string | undefined) {
  return useQuery({
    queryKey: ['approvals', documentId],
    queryFn: async () => (await api.get<ApprovalRequest[]>(`/documents/${documentId}/approvals`)).data,
    enabled: Boolean(documentId),
  })
}
