import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { DocumentMetadataValue, MetadataFieldDefinition } from '@/types'

export function useMetadataFields(params: { department_id?: string; project_id?: string; division_id?: string }) {
  return useQuery({
    queryKey: ['metadata-fields', params],
    queryFn: async () => (await api.get<MetadataFieldDefinition[]>('/metadata-fields', { params })).data,
    enabled: Boolean(params.department_id || params.project_id || params.division_id),
  })
}

export function useDocumentMetadata(documentId: string | undefined) {
  return useQuery({
    queryKey: ['document-metadata', documentId],
    queryFn: async () => (await api.get<DocumentMetadataValue[]>(`/documents/${documentId}/metadata`)).data,
    enabled: Boolean(documentId),
  })
}
