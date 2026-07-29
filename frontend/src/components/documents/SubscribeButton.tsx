import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Bell, BellOff } from 'lucide-react'
import api from '@/lib/api'
import { useMySubscriptions } from '@/hooks/useSubscriptions'
import { Button } from '@/components/ui/Button'
import { toast } from '@/store/toast'

export function SubscribeButton({ documentId, folderId }: { documentId?: string; folderId?: string }) {
  const queryClient = useQueryClient()
  const { data: subscriptions = [] } = useMySubscriptions()
  const existing = subscriptions.find((s) => (documentId ? s.document_id === documentId : s.folder_id === folderId))

  const subscribeMutation = useMutation({
    mutationFn: async () => api.post('/subscriptions', documentId ? { document_id: documentId } : { folder_id: folderId }),
    onSuccess: () => {
      toast('Subscribed — you will be notified of changes')
      queryClient.invalidateQueries({ queryKey: ['subscriptions'] })
    },
    onError: () => toast('Could not subscribe', 'destructive'),
  })

  const unsubscribeMutation = useMutation({
    mutationFn: async () => api.delete(`/subscriptions/${existing!.id}`),
    onSuccess: () => {
      toast('Unsubscribed')
      queryClient.invalidateQueries({ queryKey: ['subscriptions'] })
    },
    onError: () => toast('Could not unsubscribe', 'destructive'),
  })

  return (
    <Button
      size="sm"
      variant="outline"
      onClick={() => (existing ? unsubscribeMutation.mutate() : subscribeMutation.mutate())}
      loading={subscribeMutation.isPending || unsubscribeMutation.isPending}
    >
      {existing ? <BellOff className="w-3.5 h-3.5" /> : <Bell className="w-3.5 h-3.5" />}
      {existing ? 'Unsubscribe' : 'Watch'}
    </Button>
  )
}
