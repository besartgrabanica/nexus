import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'

export interface CheckoutStatus {
  checked_out: boolean
  checked_out_by: string | null
  checked_out_by_email: string | null
  checked_out_at: string | null
  source: string | null
  is_mine: boolean
}

export function useCheckoutStatus(documentId: string | undefined) {
  return useQuery({
    queryKey: ['checkout-status', documentId],
    queryFn: async () => (await api.get<CheckoutStatus>(`/documents/${documentId}/checkout-status`)).data,
    enabled: Boolean(documentId),
  })
}
