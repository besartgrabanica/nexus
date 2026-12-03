import { PageHeader } from '@/components/layout/PageHeader'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Bell, BellOff, BookOpen, FileText, Folder as FolderIcon } from 'lucide-react'
import { useWikiWatches } from '@/hooks/useWiki'
import { formatDate } from '@/lib/utils'
import api from '@/lib/api'
import { useMySubscriptions } from '@/hooks/useSubscriptions'
import { useDocument } from '@/hooks/useDocuments'
import { useFolder } from '@/hooks/useFolders'
import { Card, CardHeader, CardTitle } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { toast } from '@/store/toast'
import type { Subscription } from '@/types'

function SubscriptionLabel({ sub }: { sub: Subscription }) {
  const { data: document } = useDocument(sub.document_id ?? undefined)
  const { data: folder } = useFolder(sub.folder_id)

  if (sub.document_id) {
    return (
      <span className="flex items-center gap-1.5">
        <FileText className="w-3.5 h-3.5 text-muted-foreground" />
        <Link to={`/documents/${sub.document_id}`} className="font-semibold text-heading hover:text-primary hover:underline">
          {document?.title ?? 'Loading…'}
        </Link>
      </span>
    )
  }
  return (
    <span className="flex items-center gap-1.5">
      <FolderIcon className="w-3.5 h-3.5 text-muted-foreground" />
      {folder?.name ?? 'Loading…'} <span className="text-muted-foreground text-xs">(folder)</span>
    </span>
  )
}

export function SubscriptionsPage() {
  const queryClient = useQueryClient()
  const { data: subscriptions = [], isLoading } = useMySubscriptions()

  const unsubscribeMutation = useMutation({
    mutationFn: async (id: string) => api.delete(`/subscriptions/${id}`),
    onSuccess: () => {
      toast('Unsubscribed')
      queryClient.invalidateQueries({ queryKey: ['subscriptions'] })
    },
    onError: () => toast('Could not unsubscribe', 'destructive'),
  })

  return (
    <div>
      <PageHeader title="My subscriptions" />
      <p className="page-lead">You are notified when a document, folder or wiki page you watch changes.</p>
      <h2 className="text-xs font-semibold uppercase tracking-[0.04em] text-muted-foreground mb-2">Documents and folders</h2>
      <Card>
        {isLoading ? (
          <div className="empty-state">Loading…</div>
        ) : subscriptions.length === 0 ? (
          <div className="empty-state">
            <Bell className="w-8 h-8 mx-auto mb-2 opacity-60" aria-hidden />
            You're not watching anything yet — use the Watch button on a document or folder.
          </div>
        ) : (
          <ul>
            {subscriptions.map((sub) => (
              <li key={sub.id} className="flex items-center justify-between gap-3 px-3 py-2.5 border-b border-border last:border-0 hover:bg-muted last:rounded-b-xl first:rounded-t-xl">
                <div className="min-w-0">
                  <SubscriptionLabel sub={sub} />
                </div>
                <Button size="sm" variant="outline" onClick={() => unsubscribeMutation.mutate(sub.id)} loading={unsubscribeMutation.isPending}>
                  <BellOff className="w-3.5 h-3.5" /> Unsubscribe
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <WatchedWikiPages />
    </div>
  )
}

/** "Pages I watch": the wiki pages the person asked to be told about. */
function WatchedWikiPages() {
  const queryClient = useQueryClient()
  const { data: watches = [], isLoading } = useWikiWatches()

  const stopMutation = useMutation({
    mutationFn: async (pageId: string) => api.delete(`/wiki/pages/${pageId}/watch`),
    onSuccess: () => {
      toast('Stopped watching the page')
      queryClient.invalidateQueries({ queryKey: ['wiki', 'watches'] })
      queryClient.invalidateQueries({ queryKey: ['wiki', 'watch'] })
    },
    onError: () => toast('Could not stop watching the page', 'destructive'),
  })

  return (
    <section className="mt-6" data-testid="watched-pages">
      <Card>
        <CardHeader>
          <CardTitle>
            <BookOpen className="w-4 h-4 text-muted-foreground" aria-hidden /> Wiki pages I watch
          </CardTitle>
          <span className="text-xs font-normal text-muted-foreground">Notifications arrive by e-mail</span>
        </CardHeader>
        {isLoading ? (
          <div className="empty-state">Loading…</div>
        ) : watches.length === 0 ? (
          <div className="empty-state">You're not watching any wiki page yet — use the Watch button on a page.</div>
        ) : (
          <ul>
            {watches.map((watch) => (
              <li
                key={watch.page.id}
                className="flex items-center justify-between gap-3 px-3 py-2.5 border-b border-border last:border-0 hover:bg-muted last:rounded-b-xl"
              >
                <div className="min-w-0 flex items-center gap-2 flex-wrap">
                  <FileText className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
                  <Link to={`/wiki/${watch.page.id}`} className="font-semibold text-heading hover:text-primary hover:underline truncate">
                    {watch.page.title}
                  </Link>
                  {watch.include_subpages && <span className="tag-chip tag-chip--accent">and its sub-pages</span>}
                  <span className="text-xs text-muted-foreground">since {formatDate(watch.created_at)}</span>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => stopMutation.mutate(watch.page.id)}
                  loading={stopMutation.isPending && stopMutation.variables === watch.page.id}
                >
                  <BellOff className="w-3.5 h-3.5" /> Stop watching
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </section>
  )
}
