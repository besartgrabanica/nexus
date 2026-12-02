import { useQuery, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import { scopeParams } from '@/lib/wiki'
import type {
  ScopeRef,
  WikiDiff,
  WikiPage,
  WikiPageNode,
  WikiRevision,
  WikiRevisionDetail,
  WikiSearchResult,
  WikiSpace,
} from '@/types'

export function useWikiSpaces() {
  return useQuery({
    queryKey: ['wiki', 'spaces'],
    queryFn: async () => (await api.get<WikiSpace[]>('/wiki/spaces')).data,
  })
}

/** Every live page in one space, flat — the tree is built client-side. */
export function useWikiPages(scope: ScopeRef | null) {
  return useQuery({
    queryKey: ['wiki', 'pages', scope],
    queryFn: async () => (await api.get<WikiPageNode[]>('/wiki/pages', { params: scopeParams(scope as ScopeRef) })).data,
    enabled: Boolean(scope),
  })
}

export function useAllWikiPages(enabled: boolean) {
  return useQuery({
    queryKey: ['wiki', 'pages', 'all'],
    queryFn: async () => (await api.get<WikiPageNode[]>('/wiki/pages')).data,
    enabled,
  })
}

export function useRecentWikiPages(limit = 10) {
  return useQuery({
    queryKey: ['wiki', 'recent', limit],
    queryFn: async () => (await api.get<WikiPageNode[]>('/wiki/pages/recent', { params: { limit } })).data,
  })
}

export function useDeletedWikiPages(scope: ScopeRef | null, enabled: boolean) {
  return useQuery({
    queryKey: ['wiki', 'deleted', scope],
    queryFn: async () =>
      (await api.get<WikiPageNode[]>('/wiki/pages/deleted', { params: scopeParams(scope as ScopeRef) })).data,
    enabled: Boolean(scope) && enabled,
  })
}

export function useWikiPage(pageId: string | undefined) {
  return useQuery({
    queryKey: ['wiki', 'page', pageId],
    queryFn: async () => (await api.get<WikiPage>(`/wiki/pages/${pageId}`)).data,
    enabled: Boolean(pageId),
    retry: false,
  })
}

export function useWikiBacklinks(pageId: string | undefined) {
  return useQuery({
    queryKey: ['wiki', 'backlinks', pageId],
    queryFn: async () => (await api.get<WikiPageNode[]>(`/wiki/pages/${pageId}/backlinks`)).data,
    enabled: Boolean(pageId),
  })
}

export function useWikiSearch(q: string) {
  return useQuery({
    queryKey: ['wiki', 'search', q],
    queryFn: async () => (await api.get<WikiSearchResult[]>('/wiki/search', { params: { q } })).data,
    enabled: q.trim().length > 0,
  })
}

export function useWikiRevisions(pageId: string | undefined) {
  return useQuery({
    queryKey: ['wiki', 'revisions', pageId],
    queryFn: async () => (await api.get<WikiRevision[]>(`/wiki/pages/${pageId}/revisions`)).data,
    enabled: Boolean(pageId),
  })
}

export function useWikiRevision(pageId: string | undefined, revisionNumber: number | null) {
  return useQuery({
    queryKey: ['wiki', 'revision', pageId, revisionNumber],
    queryFn: async () =>
      (await api.get<WikiRevisionDetail>(`/wiki/pages/${pageId}/revisions/${revisionNumber}`)).data,
    enabled: Boolean(pageId) && revisionNumber !== null,
  })
}

export function useWikiDiff(pageId: string | undefined, revisionNumber: number | null) {
  return useQuery({
    queryKey: ['wiki', 'diff', pageId, revisionNumber],
    queryFn: async () => (await api.get<WikiDiff>(`/wiki/pages/${pageId}/revisions/${revisionNumber}/diff`)).data,
    enabled: Boolean(pageId) && revisionNumber !== null,
  })
}

/** Every wiki query hangs off the ['wiki'] key, so one call refreshes the
 * tree, page, history, backlinks, recents and counts after any write. */
export function useInvalidateWiki() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: ['wiki'] })
}
