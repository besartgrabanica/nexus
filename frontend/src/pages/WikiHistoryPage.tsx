import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { ArrowLeft, RotateCcw } from 'lucide-react'
import { PageHeader } from '@/components/layout/PageHeader'
import api from '@/lib/api'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { WikiMarkdown } from '@/components/wiki/WikiMarkdown'
import { WikiShell } from '@/components/wiki/WikiShell'
import { useInvalidateWiki, useWikiDiff, useWikiPage, useWikiRevision, useWikiRevisions } from '@/hooks/useWiki'
import { apiErrorDetail, scopeOfPage } from '@/lib/wiki'
import { cn, formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { WikiDiff, WikiPage } from '@/types'

function DiffView({ diff }: { diff: WikiDiff }) {
  const changed = diff.lines.some((line) => line.op !== 'equal')
  const titleChanged = diff.from_title !== null && diff.from_title !== diff.to_title
  return (
    <div>
      {titleChanged && (
        <p className="px-4 py-2.5 text-sm text-foreground border-b border-border">
          Title changed from <span className="line-through text-muted-foreground">{diff.from_title}</span> to{' '}
          <span className="font-semibold text-heading">{diff.to_title}</span>
        </p>
      )}
      {!changed ? (
        <p className="empty-state">
          {titleChanged ? 'The content is unchanged in this revision.' : 'No changes in this revision.'}
        </p>
      ) : (
        <div className="font-mono text-xs leading-relaxed text-foreground overflow-x-auto py-2">
          {diff.lines.map((line, i) => (
            <div
              key={i}
              className={cn(
                'flex whitespace-pre-wrap break-words px-3',
                line.op === 'add' && 'bg-success/10',
                line.op === 'remove' && 'bg-destructive/10',
              )}
            >
              {/* The +/− marker carries the meaning; colour only reinforces it. */}
              <span
                className={cn(
                  'w-5 shrink-0 select-none font-bold',
                  line.op === 'add' ? 'text-success' : line.op === 'remove' ? 'text-destructive' : 'text-transparent',
                )}
                aria-label={line.op === 'add' ? 'added' : line.op === 'remove' ? 'removed' : undefined}
              >
                {line.op === 'add' ? '+' : line.op === 'remove' ? '−' : ' '}
              </span>
              <span className={cn('flex-1 min-w-0', line.op === 'remove' && 'text-muted-foreground')}>
                {line.text || ' '}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export function WikiHistoryPage() {
  const { pageId } = useParams<{ pageId: string }>()
  const navigate = useNavigate()
  const invalidateWiki = useInvalidateWiki()
  const { data: page, isLoading, error } = useWikiPage(pageId)
  const { data: revisions = [] } = useWikiRevisions(pageId)
  const [selected, setSelected] = useState<number | null>(null)
  const [view, setView] = useState<'changes' | 'content'>('changes')

  // Default to the newest revision; keep a valid selection as the list updates.
  useEffect(() => {
    if (revisions.length === 0) return
    if (selected === null || !revisions.some((r) => r.revision_number === selected)) {
      setSelected(revisions[0].revision_number)
    }
  }, [revisions, selected])

  const { data: diff, isLoading: diffLoading } = useWikiDiff(pageId, view === 'changes' ? selected : null)
  const { data: revision, isLoading: revisionLoading } = useWikiRevision(pageId, view === 'content' ? selected : null)

  const restoreMutation = useMutation({
    mutationFn: async () =>
      (
        await api.post<WikiPage>(`/wiki/pages/${pageId}/revisions/${selected}/restore`, {
          base_revision: page?.revision_number,
        })
      ).data,
    onSuccess: (restored) => {
      toast(`Restored revision ${selected} as revision ${restored.revision_number}`)
      invalidateWiki()
      navigate(`/wiki/${restored.id}`)
    },
    onError: (err) => {
      invalidateWiki()
      toast(apiErrorDetail(err, 'Could not restore this revision'), 'destructive')
    },
  })

  if (isLoading)
    return (
      <div className="text-sm text-muted-foreground">
        <PageHeader title="History" parents={[{ label: 'Wiki', to: '/wiki' }]} />
        Loading…
      </div>
    )
  if (error || !page) {
    return (
      <div>
        <PageHeader title="History" parents={[{ label: 'Wiki', to: '/wiki' }]} />
        <Card className="empty-state">
          This wiki page doesn’t exist or you don’t have access to it.{' '}
          <Link to="/wiki" className="text-primary underline">
            Back to the wiki
          </Link>
        </Card>
      </div>
    )
  }

  const isCurrent = selected === page.revision_number
  const canRestore = page.can_edit && !page.deleted_at && selected !== null && !isCurrent

  return (
    <WikiShell scope={scopeOfPage(page)} activePageId={page.id}>
      <PageHeader
        title="History"
        documentTitle={`History of ${page.title}`}
        parents={[
          { label: 'Wiki', to: '/wiki' },
          { label: page.title, to: `/wiki/${page.id}` },
        ]}
        actions={
          <Button variant="outline" onClick={() => navigate(`/wiki/${page.id}`)}>
            <ArrowLeft className="w-4 h-4" /> Back to page
          </Button>
        }
      />
      <div>
        <div className="flex flex-col xl:flex-row gap-4 items-start">
          <Card className="w-full xl:w-72 shrink-0 max-h-64 xl:max-h-[calc(100vh-104px)] overflow-y-auto">
            <ul>
              {revisions.map((r) => (
                <li key={r.revision_number} className="border-b border-border last:border-b-0">
                  <button
                    type="button"
                    onClick={() => setSelected(r.revision_number)}
                    aria-current={r.revision_number === selected}
                    className={cn(
                      'w-full text-left px-4 py-2.5 hover:bg-muted',
                      r.revision_number === selected && 'bg-primary-light shadow-[inset_2px_0_0_var(--primary)] hover:bg-primary-light',
                    )}
                  >
                    <div className="flex items-center gap-2 text-sm font-semibold text-heading">
                      Revision {r.revision_number}
                      {r.revision_number === page.revision_number && <Badge variant="success" dot>
                          Current
                        </Badge>}
                    </div>
                    <div className="text-xs text-muted-foreground">{formatDateTime(r.created_at)}</div>
                    <div className="text-xs text-muted-foreground truncate">{r.created_by}</div>
                    {r.change_note && <div className="mt-1 text-xs italic text-foreground line-clamp-2">{r.change_note}</div>}
                  </button>
                </li>
              ))}
            </ul>
          </Card>

          <Card className="flex-1 min-w-0 w-full">
            <div className="flex items-center justify-between gap-3 flex-wrap px-4 py-2.5 border-b border-topbar-border">
              <div className="flex rounded-md border border-border overflow-hidden text-xs">
                {(
                  [
                    ['changes', 'Changes'],
                    ['content', 'Full page'],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setView(key)}
                    aria-pressed={view === key}
                    className={cn(
                      'px-3 py-1 font-medium border-l border-border first:border-l-0',
                      view === key ? 'bg-primary text-white' : 'bg-card text-muted-foreground hover:bg-accent hover:text-heading',
                    )}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <span className="text-xs text-muted-foreground flex-1 min-w-0 truncate">
                {view === 'changes' && diff
                  ? diff.from_revision === null
                    ? 'First revision of this page'
                    : `Revision ${diff.from_revision} → ${diff.to_revision}`
                  : selected !== null
                    ? `Revision ${selected}`
                    : ''}
              </span>
              {canRestore && (
                <Button size="sm" variant="outline" onClick={() => restoreMutation.mutate()} loading={restoreMutation.isPending}>
                  <RotateCcw className="w-3.5 h-3.5" /> Restore this revision
                </Button>
              )}
            </div>

            {view === 'changes' ? (
              diffLoading || !diff ? (
                <p className="empty-state">Loading…</p>
              ) : (
                <DiffView diff={diff} />
              )
            ) : revisionLoading || !revision ? (
              <p className="empty-state">Loading…</p>
            ) : (
              <div className="p-6">
                <h2 className="text-xl font-bold mb-4 break-words">{revision.title}</h2>
                {revision.content.trim() ? (
                  <WikiMarkdown content={revision.content} />
                ) : (
                  <p className="text-sm text-muted-foreground italic">This revision is empty.</p>
                )}
              </div>
            )}
          </Card>
        </div>
      </div>
    </WikiShell>
  )
}
