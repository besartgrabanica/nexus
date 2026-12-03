import { useQuery, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import { scopeParams } from '@/lib/wiki'
import type {
  ScopeRef,
  WikiCommentThread,
  WikiDiff,
  WikiDocumentPageRef,
  WikiEmbedRef,
  WikiEmbedResolved,
  WikiLabelCount,
  WikiPage,
  WikiPageNode,
  WikiRevision,
  WikiRevisionDetail,
  WikiSearchResult,
  WikiSpace,
  WikiTemplate,
  WikiTemplateSummary,
  WikiWatchedPage,
  WikiWatchStatus,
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

/** Pages carrying one label — in one space, or (no scope) everywhere the person can read. */
export function useWikiPagesByLabel(label: string | null, scope: ScopeRef | null) {
  return useQuery({
    queryKey: ['wiki', 'pages', 'label', label, scope],
    queryFn: async () =>
      (await api.get<WikiPageNode[]>('/wiki/pages', { params: { label, ...(scope ? scopeParams(scope) : {}) } })).data,
    enabled: Boolean(label),
  })
}

/** Readable direct sub-pages, in tree order (the `{{children}}` block). */
export function useWikiChildren(pageId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ['wiki', 'children', pageId],
    queryFn: async () => (await api.get<WikiPageNode[]>(`/wiki/pages/${pageId}/children`)).data,
    enabled: Boolean(pageId) && enabled,
    retry: false,
  })
}

/** The labels in use in one space, for type-ahead and the space's label filter. */
export function useWikiLabels(scope: ScopeRef | null, enabled = true) {
  return useQuery({
    queryKey: ['wiki', 'labels', scope],
    queryFn: async () => (await api.get<WikiLabelCount[]>('/wiki/labels', { params: scopeParams(scope as ScopeRef) })).data,
    enabled: Boolean(scope) && enabled,
    retry: false,
  })
}

export const wikiCommentsKey = (pageId: string | undefined) => ['wiki', 'comments', pageId]

export function useWikiComments(pageId: string | undefined) {
  return useQuery({
    queryKey: wikiCommentsKey(pageId),
    queryFn: async () =>
      (await api.get<WikiCommentThread[]>(`/wiki/pages/${pageId}/comments`, { params: { state: 'all' } })).data,
    enabled: Boolean(pageId),
  })
}

/** Company-wide templates, plus one space's own when `scope` is given.
 * `scope === undefined` waits (the space isn't known yet). */
export function useWikiTemplates(scope: ScopeRef | null | undefined, enabled = true) {
  return useQuery({
    queryKey: ['wiki', 'templates', scope ?? null],
    queryFn: async () =>
      (await api.get<WikiTemplateSummary[]>('/wiki/templates', { params: scope ? scopeParams(scope) : {} })).data,
    enabled: scope !== undefined && enabled,
    retry: false,
  })
}

export function useWikiTemplate(templateId: string | null | undefined) {
  return useQuery({
    queryKey: ['wiki', 'template', templateId],
    queryFn: async () => (await api.get<WikiTemplate>(`/wiki/templates/${templateId}`)).data,
    enabled: Boolean(templateId),
    retry: false,
  })
}

export const wikiWatchKey = (pageId: string | undefined) => ['wiki', 'watch', pageId]

export function useWikiWatch(pageId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: wikiWatchKey(pageId),
    queryFn: async () => (await api.get<WikiWatchStatus>(`/wiki/pages/${pageId}/watch`)).data,
    enabled: Boolean(pageId) && enabled,
    retry: false,
  })
}

export function useWikiWatches() {
  return useQuery({
    queryKey: ['wiki', 'watches'],
    queryFn: async () => (await api.get<WikiWatchedPage[]>('/wiki/watches')).data,
  })
}

/** Everything a page embeds, answered in one request. The key is the list of
 * references, so typing elsewhere in the editor doesn't ask again. */
export function useWikiEmbeds(refs: WikiEmbedRef[]) {
  const key = refs.map((r) => `${r.document_id}@${r.version_number ?? ''}`).join(',')
  return useQuery({
    queryKey: ['wiki', 'embeds', key],
    queryFn: async () => (await api.post<WikiEmbedResolved[]>('/wiki/embeds/resolve', { items: refs })).data,
    enabled: refs.length > 0,
    staleTime: 30_000,
    placeholderData: (previous) => previous,
  })
}

/** Wiki pages that embed or link to a document. */
export function useDocumentWikiPages(documentId: string | undefined) {
  return useQuery({
    queryKey: ['wiki', 'document-pages', documentId],
    queryFn: async () => (await api.get<WikiDocumentPageRef[]>(`/documents/${documentId}/wiki-pages`)).data,
    enabled: Boolean(documentId),
    retry: false,
  })
}
