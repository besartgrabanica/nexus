import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { ArrowLeft, ChevronDown, ChevronRight, LayoutTemplate, Plus, RotateCcw, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { useDeletedWikiPages, useInvalidateWiki, useWikiPages, useWikiSpaces } from '@/hooks/useWiki'
import { apiErrorDetail, buildTree, findSpace, spaceLabel, spacePath, templatesPath } from '@/lib/wiki'
import { useCanManageTemplates } from '@/hooks/useWikiTemplatesAccess'
import { useWikiTreeStore } from '@/store/wikiTree'
import { Button } from '@/components/ui/Button'
import { WikiTree } from '@/components/wiki/WikiTree'
import { formatDate } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { ScopeRef, WikiPage } from '@/types'

export function newPagePath(scope: ScopeRef, parentId?: string | null) {
  const params = new URLSearchParams({ type: scope.type, id: scope.id })
  if (parentId) params.set('parent', parentId)
  return `/wiki/new?${params.toString()}`
}

/** Two-pane wiki frame: the space's page tree on the left, the routed
 * page (view / edit / history) on the right. */
export function WikiShell({
  scope,
  activePageId,
  children,
}: {
  scope: ScopeRef | null
  activePageId?: string
  children: React.ReactNode
}) {
  const navigate = useNavigate()
  const invalidateWiki = useInvalidateWiki()
  const { data: spaces = [], isLoading: spacesLoading } = useWikiSpaces()
  const { data: pages = [], isLoading } = useWikiPages(scope)
  const space = findSpace(spaces, scope)
  // Someone who was only given single pages here doesn't have the space
  // itself: the sidebar then lists just those pages, under "Shared with me".
  const sharedOnly = Boolean(scope) && !spacesLoading && !space
  const canManageTemplates = useCanManageTemplates(scope)
  const canEdit = Boolean(space?.can_edit)
  const { data: deletedPages = [] } = useDeletedWikiPages(scope, canEdit)
  const [showDeleted, setShowDeleted] = useState(false)
  const expand = useWikiTreeStore((s) => s.expand)

  const tree = useMemo(() => buildTree(pages), [pages])

  // Make sure the open page is visible even if one of its ancestors was collapsed.
  useEffect(() => {
    if (!activePageId || pages.length === 0) return
    const byId = new Map(pages.map((p) => [p.id, p]))
    const ancestors: string[] = []
    let current = byId.get(activePageId)
    while (current?.parent_page_id && !ancestors.includes(current.parent_page_id)) {
      ancestors.push(current.parent_page_id)
      current = byId.get(current.parent_page_id)
    }
    if (ancestors.length) expand(ancestors)
  }, [activePageId, pages, expand])

  const restoreMutation = useMutation({
    mutationFn: async (pageId: string) => (await api.post<WikiPage>(`/wiki/pages/${pageId}/restore`)).data,
    onSuccess: (page) => {
      toast(`Restored "${page.title}"`)
      invalidateWiki()
      navigate(`/wiki/${page.id}`)
    },
    onError: (error) => toast(apiErrorDetail(error, 'Could not restore the page'), 'destructive'),
  })

  return (
    <div className="flex flex-col lg:flex-row gap-4 items-start">
      <aside className="w-full lg:w-64 shrink-0 bg-card border border-border rounded-xl shadow-card flex flex-col overflow-hidden max-h-72 lg:max-h-[calc(100vh-104px)] lg:sticky lg:top-[80px]">
        <div className="px-3 py-3 border-b border-topbar-border">
          <div className="flex items-center justify-between gap-2">
            <Link to="/wiki" className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-heading">
              <ArrowLeft className="w-3 h-3" /> All spaces
            </Link>
            {scope && canManageTemplates && (
              <Link to={templatesPath(scope)} className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-heading">
                <LayoutTemplate className="w-3 h-3" /> Templates
              </Link>
            )}
          </div>
          {scope && (
            <Link
              to={sharedOnly ? '/shared' : spacePath(scope)}
              className="block mt-1.5 font-semibold text-sm leading-snug text-heading hover:text-primary"
              data-testid="wiki-shell-title"
            >
              {space ? spaceLabel(space) : sharedOnly ? 'Shared with me' : 'Loading…'}
            </Link>
          )}
          {sharedOnly && <p className="mt-1 text-xs text-muted-foreground">The pages you were given here.</p>}
          {scope && canEdit && (
            <Button size="sm" variant="outline" className="mt-3 w-full" onClick={() => navigate(newPagePath(scope))}>
              <Plus className="w-3.5 h-3.5" /> New page
            </Button>
          )}
        </div>

        <nav className="flex-1 min-h-0 overflow-y-auto px-2 py-2" aria-label="Pages in this space">
          {isLoading ? (
            <p className="px-2 text-xs text-muted-foreground">Loading…</p>
          ) : tree.length === 0 ? (
            <p className="px-2 text-xs text-muted-foreground">{sharedOnly ? 'No pages to show.' : 'No pages in this space yet.'}</p>
          ) : (
            <WikiTree
              nodes={tree}
              activeId={activePageId}
              onAddChild={scope && canEdit ? (parentId) => navigate(newPagePath(scope, parentId)) : undefined}
            />
          )}
        </nav>

        {canEdit && deletedPages.length > 0 && (
          <div className="border-t border-topbar-border px-2 py-2">
            <button
              type="button"
              onClick={() => setShowDeleted((v) => !v)}
              className="flex items-center gap-1.5 w-full px-2 py-1 text-xs font-medium text-muted-foreground hover:text-heading"
            >
              {showDeleted ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
              <Trash2 className="w-3 h-3" /> Deleted pages ({deletedPages.length})
            </button>
            {showDeleted && (
              <ul className="mt-1 max-h-48 overflow-y-auto">
                {deletedPages.map((page) => (
                  <li key={page.id} className="flex items-center gap-1 px-2 py-1 text-xs">
                    <div className="flex-1 min-w-0">
                      <div className="truncate" title={page.title}>
                        {page.title}
                      </div>
                      <div className="text-muted-foreground">Deleted {formatDate(page.deleted_at)}</div>
                    </div>
                    <button
                      type="button"
                      onClick={() => restoreMutation.mutate(page.id)}
                      disabled={restoreMutation.isPending}
                      className="p-1 rounded text-muted-foreground hover:text-primary disabled:opacity-50"
                      title={`Restore "${page.title}"`}
                      aria-label={`Restore ${page.title}`}
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </aside>

      <div className="flex-1 min-w-0 w-full">{children}</div>
    </div>
  )
}
