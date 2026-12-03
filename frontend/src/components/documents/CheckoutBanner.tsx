import { Alert } from '@/components/ui/Alert'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Lock, LockOpen } from 'lucide-react'
import api from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { useCheckoutStatus } from '@/hooks/useCheckout'
import { formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'

export function CheckoutBanner({ documentId }: { documentId: string }) {
  const queryClient = useQueryClient()
  const { data: status } = useCheckoutStatus(documentId)

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['checkout-status', documentId] })

  const checkoutMutation = useMutation({
    mutationFn: async () => api.post(`/documents/${documentId}/checkout`),
    onSuccess: () => {
      toast('Checked out — you have exclusive edit access')
      invalidate()
    },
    onError: () => toast('Could not check out — someone else may already have it', 'destructive'),
  })

  const checkinMutation = useMutation({
    mutationFn: async () => api.post(`/documents/${documentId}/checkin`),
    onSuccess: () => {
      toast('Checked in')
      invalidate()
    },
    onError: () => toast('Could not check in', 'destructive'),
  })

  if (!status) return null

  if (!status.checked_out) {
    return (
      <Alert variant="info" className="mb-4 items-center">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <span>Not checked out — anyone with edit access can upload a new version.</span>
          <Button size="sm" variant="outline" onClick={() => checkoutMutation.mutate()} loading={checkoutMutation.isPending}>
            <Lock className="w-3.5 h-3.5" /> Check out
          </Button>
        </div>
      </Alert>
    )
  }

  return (
    <Alert variant="warning" className="mb-4 items-center">
      <div className="flex items-center justify-between gap-3 flex-wrap">
      <span>
        {status.is_mine ? (
          <>Checked out by you{status.checked_out_at && ` at ${formatDateTime(status.checked_out_at)}`}.</>
        ) : (
          <>
            Checked out by <span className="font-semibold text-heading">{status.checked_out_by_email}</span>
            {status.checked_out_at && ` at ${formatDateTime(status.checked_out_at)}`} — new versions are blocked until checked in.
          </>
        )}
      </span>
      {status.is_mine && (
        <Button size="sm" variant="outline" onClick={() => checkinMutation.mutate()} loading={checkinMutation.isPending}>
          <LockOpen className="w-3.5 h-3.5" /> Check in
        </Button>
      )}
      </div>
    </Alert>
  )
}
