import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { DocumentShare } from '@/types'

export function useDocumentShares(documentId: string | undefined) {
  return useQuery({
    queryKey: ['document-shares', documentId],
    queryFn: async () => (await api.get<DocumentShare[]>(`/documents/${documentId}/shares`)).data,
    enabled: Boolean(documentId),
  })
}
