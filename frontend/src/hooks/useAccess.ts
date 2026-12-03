import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import { apiStatus } from '@/lib/access'
import type { AccessKind, DocumentLink, ItemAccess, SharedItem } from '@/types'

/** Who can get into one folder, document or wiki page — and what the viewer
 * themselves may do there (`my_role`, `my_can_download`, `can_manage`). */
export function useItemAccess(kind: AccessKind, id: string | null | undefined, enabled = true) {
  return useQuery({
    queryKey: ['access', kind, id],
    queryFn: async () => (await api.get<ItemAccess>(`/access/${kind}/${id}`)).data,
    enabled: Boolean(id) && enabled,
    retry: (count, error) => ![403, 404].includes(apiStatus(error) ?? 0) && count < 2,
  })
}

/** Items given directly to me or to one of my teams. */
export function useSharedWithMe(enabled = true) {
  return useQuery({
    queryKey: ['shared-with-me'],
    queryFn: async () => (await api.get<SharedItem[]>('/access/shared-with-me')).data,
    enabled,
    staleTime: 30_000,
  })
}

/** The other places a document is shown in. */
export function useDocumentLinks(documentId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ['document-links', documentId],
    queryFn: async () => (await api.get<DocumentLink[]>(`/documents/${documentId}/links`)).data,
    enabled: Boolean(documentId) && enabled,
    retry: false,
  })
}
