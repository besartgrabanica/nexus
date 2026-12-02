import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import {
  ArrowDown,
  ArrowUp,
  ChevronRight,
  FilePlus,
  FileText,
  FolderInput,
  History,
  MoreHorizontal,
  Pencil,
  RotateCcw,
  Trash2,
} from 'lucide-react'
import api from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Dialog } from '@/components/ui/Dialog'
import { DropdownMenu, DropdownMenuItem } from '@/components/ui/DropdownMenu'
import { MovePageDialog } from '@/components/wiki/MovePageDialog'
import { WikiMarkdown } from '@/components/wiki/WikiMarkdown'
import { WikiShell, newPagePath } from '@/components/wiki/WikiShell'
import { useInvalidateWiki, useWikiBacklinks, useWikiPage, useWikiPages, useWikiSpaces } from '@/hooks/useWiki'
import { apiErrorDetail, apiErrorStatus, extractHeadings, findSpace, scopeOfPage, spaceLabel, spacePath } from '@/lib/wiki'
import { cn, formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { WikiPage } from '@/types'

export function WikiPageView() {
  const { pageId } = useParams<{ pageId: string }>()
  const navigate = useNavigate()
  const invalidateWiki = useInvalidateWiki()
  const { data: page, isLoading, error } = useWikiPage(pageId)
  const scope = page ? scopeOfPage(page) : null
  const { data: spaces = [] } = useWikiSpaces()
  const { data: pages = [] } = useWikiPages(scope)
  const { data: backlinks = [] } = useWikiBacklinks(page?.id)
  const [moveOpen, setMoveOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)

  const headings = useMemo(() => (page ? extractHeadings(page.content) : []), [page])
  const children = useMemo(
    () => (page ? pages.filter((p) => p.parent_page_id === page.id).sort((a, b) => a.position - b.position) : []),
    [pages, page],
  )
  const siblings = useMemo(
    () =>
      page
        ? pages.filter((p) => (p.parent_page_id ?? null) === (page.parent_page_id ?? null)).sort((a, b) => a.position - b.position)
        : [],
    [pages, page],
  )
  const siblingIndex = page ? siblings.findIndex((p) => p.id === page.id) : -1

  const reorderMutation = useMutation({
    mutationFn: async (position: number) =>
      api.post(`/wiki/pages/${pageId}/move`, { parent_page_id: page?.parent_page_id ?? null, position }),
    onSuccess: () => invalidateWiki(),
    onError: (err) => toast(apiErrorDetail(err, 'Could not reorder the page'), 'destructive'),
  })

  const deleteMutation = useMutation({
    mutationFn: async () => api.delete(`/wiki/pages/${pageId}`),
    onSuccess: () => {
      toast('Page deleted — it can be restored from “Deleted pages”')
      invalidateWiki()
      setDeleteOpen(false)
      if (page?.parent_page_id) navigate(`/wiki/${page.parent_page_id}`)
      else if (scope) navigate(spacePath(scope))
    },
    onError: (err) => {
      setDeleteOpen(false)
      toast(apiErrorDetail(err, 'Could not delete the page'), 'destructive')
    },
  })

  const restoreMutation = useMutation({
    mutationFn: async () => (await api.post<WikiPage>(`/wiki/pages/${pageId}/restore`)).data,
    onSuccess: () => {
      toast('Page restored')
      invalidateWiki()
    },
    onError: (err) => toast(apiErrorDetail(err, 'Could not restore the page'), 'destructive'),
  })

  if (isLoading) return <div className="p-6 text-sm text-muted-foreground">Loading…</div>
  if (error || !page || !scope) {
    const forbidden = apiErrorStatus(error) === 403
    return (
      <div className="p-6">
        <Card className="p-8 text-center text-sm text-muted-foreground">
          {forbidden
            ? 'You don’t have access to this wiki page.'
            : 'This wiki page doesn’t exist, or it has been deleted.'}{' '}
          <Link to="/wiki" className="text-primary underline">
            Back to the wiki
          </Link>
        </Card>
      </div>
    )
  }

  const space = findSpace(spaces, scope)
  const isDeleted = Boolean(page.deleted_at)
  const canWrite = page.can_edit && !isDeleted

  return (
    <WikiShell scope={scope} activePageId={page.id}>
      <div className="p-6 flex gap-8 items-start">
        <article className="flex-1 min-w-0 max-w-4xl">
          <nav className="flex items-center flex-wrap gap-1 text-xs text-muted-foreground mb-3" aria-label="Breadcrumb">
            <Link to={spacePath(scope)} className="hover:text-foreground">
              {space ? spaceLabel(space) : 'Space'}
            </Link>
            {page.breadcrumb.slice(0, -1).map((entry) => (
              <span key={entry.id} className="flex items-center gap-1">
                <ChevronRight className="w-3 h-3" />
                <Link to={`/wiki/${entry.id}`} className="hover:text-foreground">
                  {entry.title}
                </Link>
              </span>
            ))}
          </nav>

          {isDeleted && (
            <div className="mb-4 flex items-center justify-between gap-4 rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm">
              <span>This page was deleted on {formatDateTime(page.deleted_at)}. It is hidden from readers.</span>
              <Button size="sm" variant="outline" onClick={() => restoreMutation.mutate()} loading={restoreMutation.isPending}>
                <RotateCcw className="w-3.5 h-3.5" /> Restore
              </Button>
            </div>
          )}

          <div className="flex items-start justify-between gap-4 mb-1">
            <h1 className="text-2xl font-bold leading-tight break-words min-w-0">{page.title}</h1>
            <div className="flex items-center gap-2 shrink-0">
              {canWrite && (
                <Button onClick={() => navigate(`/wiki/${page.id}/edit`)}>
                  <Pencil className="w-4 h-4" /> Edit
                </Button>
              )}
              <Button variant="outline" onClick={() => navigate(`/wiki/${page.id}/history`)}>
                <History className="w-4 h-4" /> History
              </Button>
              {canWrite && (
                <DropdownMenu
                  trigger={
                    <Button variant="outline" size="icon" aria-label="More page actions">
                      <MoreHorizontal className="w-4 h-4" />
                    </Button>
                  }
                >
                  <DropdownMenuItem onClick={() => navigate(newPagePath(scope, page.id))}>
                    <FilePlus className="w-4 h-4" /> Add sub-page
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => setMoveOpen(true)}>
                    <FolderInput className="w-4 h-4" /> Move…
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    onClick={() => reorderMutation.mutate(siblingIndex - 1)}
                    disabled={siblingIndex <= 0 || reorderMutation.isPending}
                  >
                    <ArrowUp className="w-4 h-4" /> Move up
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    onClick={() => reorderMutation.mutate(siblingIndex + 1)}
                    disabled={siblingIndex < 0 || siblingIndex >= siblings.length - 1 || reorderMutation.isPending}
                  >
                    <ArrowDown className="w-4 h-4" /> Move down
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => setDeleteOpen(true)} className="text-destructive">
                    <Trash2 className="w-4 h-4" /> Delete
                  </DropdownMenuItem>
                </DropdownMenu>
              )}
            </div>
          </div>
          <p className="text-xs text-muted-foreground mb-6">
            Last edited by {page.updated_by} on {formatDateTime(page.updated_at)} · revision {page.revision_number}
          </p>

          {page.content.trim() ? (
            <WikiMarkdown content={page.content} />
          ) : (
            <p className="text-sm text-muted-foreground italic">This page is empty.</p>
          )}

          {children.length > 0 && (
            <section className="mt-10 pt-5 border-t border-border">
              <h2 className="text-xs font-semibold uppercase tracking-widest text-muted-foreground/70 mb-2">Sub-pages</h2>
              <ul className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1">
                {children.map((child) => (
                  <li key={child.id}>
                    <Link to={`/wiki/${child.id}`} className="flex items-center gap-2 py-1 text-sm hover:text-primary">
                      <FileText className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
                      <span className="truncate">{child.title}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {backlinks.length > 0 && (
            <section className="mt-8 pt-5 border-t border-border">
              <h2 className="text-xs font-semibold uppercase tracking-widest text-muted-foreground/70 mb-2">
                Linked from
              </h2>
              <ul className="space-y-1">
                {backlinks.map((source) => (
                  <li key={source.id}>
                    <Link to={`/wiki/${source.id}`} className="text-sm text-primary hover:underline">
                      {source.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </article>

        {headings.length > 1 && (
          <aside className="hidden xl:block w-56 shrink-0 sticky top-6" aria-label="On this page">
            <h2 className="text-xs font-semibold uppercase tracking-widest text-muted-foreground/70 mb-2">On this page</h2>
            <ul className="border-l border-border">
              {headings.map((heading, i) => (
                <li key={`${heading.slug}-${i}`}>
                  <button
                    type="button"
                    onClick={() => document.getElementById(heading.slug)?.scrollIntoView({ behavior: 'smooth' })}
                    className={cn(
                      'block w-full text-left text-xs py-1 pr-2 text-muted-foreground hover:text-primary truncate',
                      heading.level === 1 ? 'pl-3' : heading.level === 2 ? 'pl-5' : 'pl-7',
                    )}
                    title={heading.text}
                  >
                    {heading.text}
                  </button>
                </li>
              ))}
            </ul>
          </aside>
        )}
      </div>

      <MovePageDialog page={page} open={moveOpen} onClose={() => setMoveOpen(false)} />

      <Dialog open={deleteOpen} onClose={() => setDeleteOpen(false)} title="Delete this page?">
        <p className="text-sm">
          “{page.title}” will be hidden from everyone. Its content and history are kept, and an editor can restore it
          from “Deleted pages” in the sidebar.
        </p>
        {children.length > 0 && (
          <p className="mt-3 text-sm text-destructive">
            This page has {children.length} sub-page{children.length === 1 ? '' : 's'}. Move or delete them first.
          </p>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setDeleteOpen(false)}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            onClick={() => deleteMutation.mutate()}
            loading={deleteMutation.isPending}
            disabled={children.length > 0}
          >
            Delete page
          </Button>
        </div>
      </Dialog>
    </WikiShell>
  )
}
