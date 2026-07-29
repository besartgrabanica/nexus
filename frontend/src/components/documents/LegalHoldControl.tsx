import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Scale } from 'lucide-react'
import api from '@/lib/api'
import { useAuthStore } from '@/store/auth'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { Textarea } from '@/components/ui/Input'
import { toast } from '@/store/toast'
import type { Document } from '@/types'

export function LegalHoldControl({ document }: { document: Document }) {
  const user = useAuthStore((s) => s.user)
  const queryClient = useQueryClient()
  const [dialogOpen, setDialogOpen] = useState(false)
  const [reason, setReason] = useState('')

  const setHoldMutation = useMutation({
    mutationFn: async () => api.post(`/documents/${document.id}/legal-hold`, { reason }),
    onSuccess: () => {
      toast('Legal hold set — this document cannot be deleted while held')
      queryClient.invalidateQueries({ queryKey: ['document', document.id] })
      setReason('')
      setDialogOpen(false)
    },
    onError: () => toast('Could not set legal hold', 'destructive'),
  })

  const clearHoldMutation = useMutation({
    mutationFn: async () => api.delete(`/documents/${document.id}/legal-hold`),
    onSuccess: () => {
      toast('Legal hold cleared')
      queryClient.invalidateQueries({ queryKey: ['document', document.id] })
    },
    onError: () => toast('Could not clear legal hold', 'destructive'),
  })

  if (!user?.is_superadmin && !document.legal_hold) return null

  return (
    <div className="flex items-center gap-2">
      {document.legal_hold && (
        <Badge variant="destructive">
          <Scale className="w-3 h-3 mr-1 inline" /> Legal hold
        </Badge>
      )}
      {user?.is_superadmin && (
        <Button
          size="sm"
          variant="outline"
          onClick={() => (document.legal_hold ? clearHoldMutation.mutate() : setDialogOpen(true))}
          loading={clearHoldMutation.isPending}
        >
          {document.legal_hold ? 'Clear legal hold' : 'Set legal hold'}
        </Button>
      )}

      <Dialog open={dialogOpen} onClose={() => setDialogOpen(false)} title="Set legal hold">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            setHoldMutation.mutate()
          }}
          className="space-y-3"
        >
          <Textarea placeholder="Reason (required)" value={reason} onChange={(e) => setReason(e.target.value)} required rows={3} />
          <Button type="submit" className="w-full" loading={setHoldMutation.isPending} disabled={!reason.trim()}>
            Set legal hold
          </Button>
        </form>
      </Dialog>
    </div>
  )
}
