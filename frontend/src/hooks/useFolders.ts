import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { Folder, FolderBreadcrumbEntry, ScopeRef } from '@/types'

function scopeParams(scope: ScopeRef | null) {
  return scope ? { [`${scope.type}_id`]: scope.id } : {}
}

export function useFolders(scope: ScopeRef | null, parentFolderId: string | null) {
  return useQuery({
    queryKey: ['folders', scope, parentFolderId],
    queryFn: async () =>
      (
        await api.get<Folder[]>('/folders', {
          params: { ...scopeParams(scope), ...(parentFolderId ? { parent_folder_id: parentFolderId } : { root_only: true }) },
        })
      ).data,
    enabled: Boolean(scope),
  })
}

/** Loads every folder in a scope in one call, for building the full tree client-side
 * (the scope-wide tree is small enough per org unit that this is simpler than
 * lazily fetching each level, and it's what FolderTree.tsx expects). */
export function useAllFoldersInScope(scope: ScopeRef | null) {
  return useQuery({
    queryKey: ['folders-all', scope],
    queryFn: async () => (await api.get<Folder[]>('/folders', { params: scopeParams(scope) })).data,
    enabled: Boolean(scope),
  })
}

export function useFolder(folderId: string | null | undefined) {
  return useQuery({
    queryKey: ['folder', folderId],
    queryFn: async () => (await api.get<Folder>(`/folders/${folderId}`)).data,
    enabled: Boolean(folderId),
    retry: (count, error: any) => ![403, 404].includes(error?.response?.status) && count < 2,
    staleTime: 30_000,
  })
}

export function useFolderBreadcrumb(folderId: string | null) {
  return useQuery({
    queryKey: ['folder-breadcrumb', folderId],
    queryFn: async () => (await api.get<FolderBreadcrumbEntry[]>(`/folders/${folderId}/breadcrumb`)).data,
    enabled: Boolean(folderId),
  })
}
