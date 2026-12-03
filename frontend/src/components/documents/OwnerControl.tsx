import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { UserCog } from 'lucide-react'
import api from '@/lib/api'
import { UserPicker } from '@/components/shared/UserPicker'
import { Dialog } from '@/components/ui/Dialog'
import { toast } from '@/store/toast'
import type { Document, UserSearchResult } from '@/types'

export function OwnerControl({ document }: { document: Document }) {
  const queryClient = useQueryClient()
  const [dialogOpen, setDialogOpen] = useState(false)

  const reassignMutation = useMutation({
    mutationFn: async (user: UserSearchResult) => api.patch(`/documents/${document.id}`, { owner_id: user.id }),
    onSuccess: () => {
      toast('Owner updated')
      queryClient.invalidateQueries({ queryKey: ['document', document.id] })
      setDialogOpen(false)
    },
    // Visibility isn't gated client-side — the server enforces who may
    // reassign ownership (current owner or a Manager of the document).
    onError: () => toast('Could not update owner — check your permissions.', 'destructive'),
  })

  return (
    <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
      <span>
        Owner: <span className="text-foreground">{document.owner_email ?? 'unassigned'}</span>
      </span>
      <button onClick={() => setDialogOpen(true)} className="hover:text-heading" title="Change owner" aria-label="Change owner">
        <UserCog className="w-3.5 h-3.5" />
      </button>

      <Dialog open={dialogOpen} onClose={() => setDialogOpen(false)} title="Change document owner">
        <div className="space-y-3">
          <p className="text-muted-foreground">
            The owner always has full control over this document, regardless of any other access grants.
          </p>
          <UserPicker onSelect={(user) => reassignMutation.mutate(user)} placeholder="Search for the new owner…" />
        </div>
      </Dialog>
    </div>
  )
}
