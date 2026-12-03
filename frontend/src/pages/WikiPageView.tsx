import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  ArrowDown,
  ArrowUp,
  FileDown,
  FilePlus,
  FileText,
  FolderInput,
  History,
  MoreHorizontal,
  Pencil,
  RotateCcw,
  Trash2,
  Users,
} from 'lucide-react'
import api from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { Alert } from '@/components/ui/Alert'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/layout/PageHeader'
import { Dialog } from '@/components/ui/Dialog'
import { DropdownMenu, DropdownMenuItem } from '@/components/ui/DropdownMenu'
import { MovePageDialog } from '@/components/wiki/MovePageDialog'
import { WikiMarkdown } from '@/components/wiki/WikiMarkdown'
import { SelectionCommentButton, WikiComments } from '@/components/wiki/WikiComments'
import { WikiLabels } from '@/components/wiki/WikiLabels'
import { WikiWatchButton } from '@/components/wiki/WikiWatchButton'
import { fileErrorInfo } from '@/lib/wiki'
import { hasChildrenBlock, toggleTaskLine } from '@/lib/wikiBlocks'
import { WikiShell, newPagePath } from '@/components/wiki/WikiShell'
import { useInvalidateWiki, useWikiBacklinks, useWikiPage, useWikiPages, useWikiSpaces } from '@/hooks/useWiki'
import { apiErrorDetail, apiErrorStatus, extractHeadings, findSpace, scopeOfPage, spaceLabel, spacePath } from '@/lib/wiki'
import { cn, formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import { AccessDialog, RestrictedBadge } from '@/components/access/AccessPanel'
import { useItemAccess, useSharedWithMe } from '@/hooks/useAccess'
import { hasUnitGrant } from '@/lib/access'
import { isAdministrator, isAuditor } from '@/lib/roles'
import { useAuthStore } from '@/store/auth'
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
  const [accessOpen, setAccessOpen] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [commentAnchor, setCommentAnchor] = useState<string | null>(null)
  const contentRef = useRef<HTMLDivElement>(null)
  const queryClient = useQueryClient()
  useEffect(() => setCommentAnchor(null), [pageId])
  const currentUser = useAuthStore((s) => s.user)
  const { data: access } = useItemAccess('page', page?.id)
  // A trail that doesn't start at a space the person can browse (parents they
  // can't see are left out, or the page was given to them directly) starts
  // at "Shared with me" instead.
  const trailStart = page?.breadcrumb[0]
  const trailStartsBelowTop = Boolean(
    page && trailStart && (trailStart.id === page.id ? page.parent_page_id : pages.find((p) => p.id === trailStart.id)?.parent_page_id),
  )
  const unitMember = hasUnitGrant(currentUser, scope)
  const { data: sharedItems = [] } = useSharedWithMe(Boolean(page) && !unitMember)
  const sharedTrail =
    trailStartsBelowTop || (!unitMember && sharedItems.some((item) => item.kind === 'page' && item.id === trailStart?.id))

  const headings = useMemo(() => (page ? extractHeadings(page.content) : []), [page])
  // A page that lists its sub-pages itself doesn't need the automatic list below it.
  const listsOwnChildren = useMemo(() => (page ? hasChildrenBlock(page.content) : false), [page])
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

  // Ticking a task in the page saves the page like any other edit: one
  // changed character, on top of the revision the reader is looking at.
  const taskMutation = useMutation({
    mutationFn: async (line: number) => {
      const current = queryClient.getQueryData<WikiPage>(['wiki', 'page', pageId]) ?? page
      const content = current ? toggleTaskLine(current.content, line) : null
      if (!current || content === null) throw new Error('stale')
      const ticked = content.length === current.content.length && /\[[xX]\]/.test(content.split('\n')[line] ?? '')
      return (
        await api.put<WikiPage>(`/wiki/pages/${current.id}`, {
          title: current.title,
          content,
          base_revision: current.revision_number,
          change_note: ticked ? 'Ticked a task' : 'Reopened a task',
        })
      ).data
    },
    onSuccess: (saved) => {
      queryClient.setQueryData(['wiki', 'page', saved.id], saved)
      invalidateWiki()
    },
    onError: (err) => {
      const status = apiErrorStatus(err)
      if (status === 409 || status === undefined) {
        toast('This page was changed by someone else in the meantime. It has been reloaded — please tick the task again.', 'destructive')
      } else {
        toast(apiErrorDetail(err, 'Could not save the task'), 'destructive')
      }
      invalidateWiki()
    },
  })

  async function exportPdf() {
    if (!page || exporting) return
    setExporting(true)
    try {
      const response = await api.get(`/wiki/pages/${page.id}/export.pdf`, { responseType: 'blob' })
      const disposition: string | undefined = response.headers['content-disposition']
      const encoded = disposition?.match(/filename\*=(?:UTF-8'')?([^;]+)/i)?.[1]
      const plain = disposition?.match(/filename="?([^";]+)"?/i)?.[1]
      let filename = `${page.title}.pdf`
      try {
        filename = encoded ? decodeURIComponent(encoded) : (plain ?? filename)
      } catch {
        filename = plain ?? filename
      }
      const url = URL.createObjectURL(response.data)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      const info = await fileErrorInfo(err)
      toast(
        info.code === 'download_not_allowed'
          ? (info.message ?? 'You can read this page, but exporting it is not allowed for you.')
          : (info.message ?? 'Could not export the page — please try again.'),
        'destructive',
      )
      if (info.code === 'download_not_allowed') queryClient.invalidateQueries({ queryKey: ['access', 'page', page.id] })
    } finally {
      setExporting(false)
    }
  }

  const restoreMutation = useMutation({
    mutationFn: async () => (await api.post<WikiPage>(`/wiki/pages/${pageId}/restore`)).data,
    onSuccess: () => {
      toast('Page restored')
      invalidateWiki()
    },
    onError: (err) => toast(apiErrorDetail(err, 'Could not restore the page'), 'destructive'),
  })

  if (isLoading)
    return (
      <div className="text-sm text-muted-foreground">
        <PageHeader title="Wiki" />
        Loading…
      </div>
    )
  if (error || !page || !scope) {
    const forbidden = apiErrorStatus(error) === 403
    return (
      <div>
        <PageHeader title="Page not available" parents={[{ label: 'Wiki', to: '/wiki' }]} />
        <Card className="empty-state">
          {forbidden
            ? 'You don’t have access to this wiki page.'
            : 'This wiki page doesn’t exist, or it has been deleted.'}{' '}
          {forbidden && isAdministrator(currentUser) && pageId && (
            <>
              <Link to={`/access/page/${pageId}`} className="text-primary underline">
                Manage who has access
              </Link>{' '}
              ·{' '}
            </>
          )}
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
  // Exporting hands out a copy, so it follows the download right.
  const exportRefused = access ? !access.my_can_download : false

  return (
    <WikiShell scope={scope} activePageId={page.id}>
      <PageHeader
        title={
          page.restricted ? (
            <>
              {page.title} <RestrictedBadge kind="page" label className="ml-1.5" />
            </>
          ) : (
            page.title
          )
        }
        documentTitle={page.title}
        parents={[
          ...(sharedTrail
            ? [{ label: 'Shared with me', to: '/shared' }]
            : [
                { label: 'Wiki', to: '/wiki' },
                { label: space ? spaceLabel(space) : 'Space', to: spacePath(scope) },
              ]),
          ...page.breadcrumb.slice(0, -1).map((entry) => ({ label: entry.title, to: `/wiki/${entry.id}` })),
        ]}
        actions={
          <>
              {canWrite && (
                <Button onClick={() => navigate(`/wiki/${page.id}/edit`)}>
                  <Pencil className="w-4 h-4" /> Edit
                </Button>
              )}
              {!isDeleted && <WikiWatchButton pageId={page.id} />}
              <Button variant="outline" onClick={() => navigate(`/wiki/${page.id}/history`)}>
                <History className="w-4 h-4" /> History
              </Button>
              {(
                <DropdownMenu
                  trigger={
                    <Button variant="outline" size="icon" aria-label="More page actions">
                      <MoreHorizontal className="w-4 h-4" />
                    </Button>
                  }
                >
                  {access && (
                    <DropdownMenuItem onClick={() => setAccessOpen(true)}>
                      <Users className="w-4 h-4" /> {access.can_manage ? 'Manage access' : 'Who has access'}
                    </DropdownMenuItem>
                  )}
                  <DropdownMenuItem onClick={exportPdf} disabled={exportRefused || exporting}>
                    <FileDown className="w-4 h-4" /> {exporting ? 'Preparing the PDF…' : 'Export as PDF'}
                  </DropdownMenuItem>
                  {exportRefused && (
                    <p className="px-2.5 pb-1.5 -mt-0.5 max-w-[230px] text-xs text-muted-foreground whitespace-normal" data-testid="export-refused">
                      You can read this page, but taking a copy of it is not allowed for you.
                    </p>
                  )}
                  {canWrite && (
                  <>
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
                  </>
                  )}
                </DropdownMenu>
              )}
          </>
        }
      />
      <div className="flex gap-4 items-start">
        <div className="flex-1 min-w-0">
          {isDeleted && (
            <Alert variant="danger" className="mb-4">
              <div className="flex items-center justify-between gap-4 flex-wrap">
                <span>This page was deleted on {formatDateTime(page.deleted_at)}. It is hidden from readers.</span>
                <Button size="sm" variant="outline" onClick={() => restoreMutation.mutate()} loading={restoreMutation.isPending}>
                  <RotateCcw className="w-3.5 h-3.5" /> Restore
                </Button>
              </div>
            </Alert>
          )}
        <Card className="p-6">
        <article className="max-w-4xl">
          <div className="mb-5 pb-3 border-b border-border space-y-2">
            <WikiLabels page={page} scope={scope} canEdit={canWrite} />
            <p className="text-xs text-muted-foreground">
              Last edited by {page.updated_by} on {formatDateTime(page.updated_at)} · revision {page.revision_number}
            </p>
          </div>

          <div ref={contentRef} className="relative" data-testid="wiki-content">
            {page.content.trim() ? (
              <WikiMarkdown
                content={page.content}
                pageId={page.id}
                onToggleTask={canWrite ? (line) => taskMutation.mutate(line) : undefined}
                taskBusy={taskMutation.isPending}
              />
            ) : (
              <p className="text-sm text-muted-foreground italic">This page is empty.</p>
            )}
            {!isDeleted && !isAuditor(currentUser) && (
              <SelectionCommentButton containerRef={contentRef} onComment={setCommentAnchor} />
            )}
          </div>

          {children.length > 0 && !listsOwnChildren && (
            <section className="mt-10 pt-5 border-t border-border">
              <h2 className="text-xs font-semibold uppercase tracking-[0.04em] text-muted-foreground mb-2">Sub-pages</h2>
              <ul className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1">
                {children.map((child) => (
                  <li key={child.id}>
                    <Link to={`/wiki/${child.id}`} className="flex items-center gap-2 py-1 text-sm text-foreground hover:text-primary">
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
              <h2 className="text-xs font-semibold uppercase tracking-[0.04em] text-muted-foreground mb-2">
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
        </Card>

        <WikiComments
          key={page.id}
          pageId={page.id}
          pageDeleted={isDeleted}
          readOnly={isAuditor(currentUser)}
          anchorDraft={commentAnchor}
          onClearAnchor={() => setCommentAnchor(null)}
        />
        </div>

        {headings.length > 1 && (
          <aside
            className="hidden xl:block w-56 shrink-0 sticky top-[80px] max-h-[calc(100vh-104px)] overflow-y-auto bg-card border border-border rounded-xl shadow-card p-3"
            aria-label="On this page"
          >
            <h2 className="text-xs font-semibold uppercase tracking-[0.04em] text-muted-foreground mb-2">On this page</h2>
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

      <AccessDialog kind="page" id={page.id} name={page.title} open={accessOpen} onClose={() => setAccessOpen(false)} />

      <MovePageDialog page={page} open={moveOpen} onClose={() => setMoveOpen(false)} />

      <Dialog open={deleteOpen} onClose={() => setDeleteOpen(false)} title="Delete this page?">
        <p className="text-sm text-foreground">
          “{page.title}” will be hidden from everyone. Its content and history are kept, and an editor can restore it
          from “Deleted pages” in the sidebar.
        </p>
        {children.length > 0 && (
          <p className="mt-3 text-sm text-destructive">
            This page has {children.length} sub-page{children.length === 1 ? '' : 's'}. Move or delete them first.
          </p>
        )}
        <div className="mt-4 flex justify-end gap-2">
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
