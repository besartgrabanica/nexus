import { isAdministrator, isAuditor } from '@/lib/roles'
import { useState } from 'react'
import { createPortal } from 'react-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Scale } from 'lucide-react'
import api from '@/lib/api'
import { useAuthStore } from '@/store/auth'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { DropdownMenuItem } from '@/components/ui/DropdownMenu'
import { Textarea } from '@/components/ui/Input'
import { toast } from '@/store/toast'
import type { Document } from '@/types'

/** Read-only status indicator, shown in the title/badges row regardless of
 * role — separate from LegalHoldControl (the Administrator/Auditor-only action, tucked
 * in the "More" menu) so a plain reader can still see hold status. */
export function LegalHoldBadge({ document }: { document: Document }) {
  if (!document.legal_hold) return null
  return (
    <Badge variant="destructive">
      <Scale className="w-3 h-3 mr-1 inline -mt-0.5" /> Legal hold
    </Badge>
  )
}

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

  if (!isAdministrator(user) && !isAuditor(user)) return null

  return (
    <>
      <DropdownMenuItem
        onClick={() => (document.legal_hold ? clearHoldMutation.mutate() : setDialogOpen(true))}
        disabled={clearHoldMutation.isPending}
      >
        <Scale className="w-3.5 h-3.5" /> {document.legal_hold ? 'Clear legal hold' : 'Set legal hold'}
      </DropdownMenuItem>

      {/* Portaled to <body> — this item lives inside a DropdownMenu, whose
          overlay (and everything in it) unmounts the instant any item is
          clicked. Without the portal, opening this dialog and closing the
          dropdown would happen in the same click, unmounting the dialog
          before it ever became visible. */}
      {createPortal(
        <Dialog open={dialogOpen} onClose={() => setDialogOpen(false)} title="Set legal hold">
          <form
            onSubmit={(e) => {
              e.preventDefault()
              setHoldMutation.mutate()
            }}
            className="space-y-3"
          >
            <p className="text-muted-foreground">
              A document on legal hold cannot be deleted or purged until the hold is cleared.
            </p>
            <Textarea placeholder="Reason (required)" value={reason} onChange={(e) => setReason(e.target.value)} required rows={3} />
            <Button type="submit" className="w-full" loading={setHoldMutation.isPending} disabled={!reason.trim()}>
              Set legal hold
            </Button>
          </form>
        </Dialog>,
        globalThis.document.body,
      )}
    </>
  )
}
