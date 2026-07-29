import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { BellOff, FileText, Folder as FolderIcon } from 'lucide-react'
import api from '@/lib/api'
import { useMySubscriptions } from '@/hooks/useSubscriptions'
import { useDocument } from '@/hooks/useDocuments'
import { useFolder } from '@/hooks/useFolders'
import { Card } from '@/components/ui/Card'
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
        <Link to={`/documents/${sub.document_id}`} className="text-primary hover:underline">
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
    <div className="p-6 max-w-3xl mx-auto">
      <h1 className="text-xl font-bold mb-6">My subscriptions</h1>
      <Card>
        {isLoading ? (
          <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
        ) : subscriptions.length === 0 ? (
          <div className="p-8 text-center text-sm text-muted-foreground">
            You're not watching anything yet — use the Watch button on a document or folder.
          </div>
        ) : (
          <ul>
            {subscriptions.map((sub) => (
              <li key={sub.id} className="flex items-center justify-between px-5 py-3 border-b border-border last:border-0">
                <div className="text-sm">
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
    </div>
  )
}
