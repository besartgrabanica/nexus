import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { Document, DocumentSearchResult, DocumentVersion } from '@/types'

export interface DocumentFilters {
  doc_type?: string
  tag?: string
  status?: string
  q?: string
  department_id?: string
  project_id?: string
  division_id?: string
}

export function useDocuments(filters: DocumentFilters) {
  return useQuery({
    queryKey: ['documents', filters],
    queryFn: async () => (await api.get<Document[]>('/documents', { params: filters })).data,
  })
}

export function useDocument(id: string | undefined) {
  return useQuery({
    queryKey: ['document', id],
    queryFn: async () => (await api.get<Document>(`/documents/${id}`)).data,
    enabled: Boolean(id),
    // "No access" and "not found" are answers, not glitches worth retrying.
    retry: (count, error: any) => ![403, 404].includes(error?.response?.status) && count < 2,
  })
}

export function useDocumentVersions(id: string | undefined) {
  return useQuery({
    queryKey: ['document-versions', id],
    queryFn: async () => (await api.get<DocumentVersion[]>(`/documents/${id}/versions`)).data,
    enabled: Boolean(id),
  })
}

export function useDocumentSearch(q: string) {
  return useQuery({
    queryKey: ['document-search', q],
    queryFn: async () => (await api.get<DocumentSearchResult[]>('/documents/search', { params: { q } })).data,
    enabled: q.trim().length > 0,
  })
}
