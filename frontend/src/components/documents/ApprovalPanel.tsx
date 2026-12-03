import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, ClipboardCheck, XCircle, Send } from 'lucide-react'
import api from '@/lib/api'
import { useAuthStore } from '@/store/auth'
import { useApprovals } from '@/hooks/useApprovals'
import { useScopedUsers } from '@/hooks/useGrants'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Textarea } from '@/components/ui/Input'
import { formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { Document } from '@/types'

const DECISION_VARIANT = { pending: 'warning', approved: 'success', rejected: 'destructive', cancelled: 'muted' } as const

export function ApprovalPanel({ document }: { document: Document }) {
  const user = useAuthStore((s) => s.user)
  const queryClient = useQueryClient()
  const scopeParam = document.department_id
    ? { department_id: document.department_id }
    : document.project_id
      ? { project_id: document.project_id }
      : { division_id: document.division_id! }

  const { data: requests = [] } = useApprovals(document.id)
  const { data: scopedUsers = [] } = useScopedUsers(scopeParam)
  const [selectedApprovers, setSelectedApprovers] = useState<string[]>([])
  const [comment, setComment] = useState('')

  const openRequest = requests.find((r) => r.status === 'pending')
  const myAssignment = openRequest?.assignments.find((a) => a.approver_user_id === user?.id)

  const submitMutation = useMutation({
    mutationFn: async () => api.post(`/documents/${document.id}/submit-for-approval`, { approver_user_ids: selectedApprovers }),
    onSuccess: () => {
      toast('Submitted for approval')
      setSelectedApprovers([])
      queryClient.invalidateQueries({ queryKey: ['approvals', document.id] })
      queryClient.invalidateQueries({ queryKey: ['document', document.id] })
    },
    onError: (err: any) => toast(err?.response?.data?.detail ?? 'Could not submit for approval', 'destructive'),
  })

  const decideMutation = useMutation({
    mutationFn: async (decision: 'approved' | 'rejected') =>
      api.post(`/documents/${document.id}/approval/${openRequest!.id}/decide`, { decision, comment: comment || null }),
    onSuccess: () => {
      toast('Decision recorded')
      setComment('')
      queryClient.invalidateQueries({ queryKey: ['approvals', document.id] })
      queryClient.invalidateQueries({ queryKey: ['document', document.id] })
    },
    onError: (err: any) => toast(err?.response?.data?.detail ?? 'Could not record decision', 'destructive'),
  })

  return (
    <Card className="mb-4">
      <CardHeader>
        <CardTitle>
          <ClipboardCheck className="w-4 h-4 text-muted-foreground" aria-hidden /> Approval
        </CardTitle>
        {!openRequest && document.status !== 'archived' && (
          <Button size="sm" onClick={() => submitMutation.mutate()} loading={submitMutation.isPending} disabled={selectedApprovers.length === 0}>
            <Send className="w-3.5 h-3.5" /> Submit for approval
          </Button>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {!openRequest && (
          <div>
            <div className="form-label">Approvers (all must approve)</div>
            <div className="flex flex-wrap gap-1.5">
              {scopedUsers.map((u) => {
                const selected = selectedApprovers.includes(u.id)
                return (
                  <button
                    key={u.id}
                    type="button"
                    onClick={() =>
                      setSelectedApprovers((prev) => (selected ? prev.filter((id) => id !== u.id) : [...prev, u.id]))
                    }
                    aria-pressed={selected}
                    className={`role-badge transition-colors ${selected ? 'role-badge--solid' : 'hover:border-primary hover:text-primary'}`}
                  >
                    {u.email}
                  </button>
                )
              })}
              {scopedUsers.length === 0 && <p className="text-xs text-muted-foreground">No other users with access to this scope yet.</p>}
            </div>
          </div>
        )}

        {openRequest && myAssignment && myAssignment.decision === 'pending' && (
          <div className="space-y-2 p-3 rounded-md border border-border border-l-[3px] border-l-primary bg-muted/40">
            <p className="font-semibold text-heading">You are an assigned approver for this request.</p>
            <Textarea placeholder="Comment (optional)" value={comment} onChange={(e) => setComment(e.target.value)} rows={2} />
            <div className="flex gap-2">
              <Button size="sm" onClick={() => decideMutation.mutate('approved')} loading={decideMutation.isPending}>
                <CheckCircle2 className="w-3.5 h-3.5" /> Approve
              </Button>
              <Button size="sm" variant="destructive" onClick={() => decideMutation.mutate('rejected')} loading={decideMutation.isPending}>
                <XCircle className="w-3.5 h-3.5" /> Reject
              </Button>
            </div>
          </div>
        )}

        {requests.length > 0 && (
          <div className="space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">History</p>
            {requests.map((r) => (
              <div key={r.id} className="text-xs border border-border rounded-md px-3 py-2 space-y-1">
                <div className="flex items-center justify-between">
                  <span>Requested {formatDateTime(r.requested_at)}</span>
                  <Badge dot variant={DECISION_VARIANT[r.status]}>
                    {r.status}
                  </Badge>
                </div>
                {r.assignments.map((a) => (
                  <div key={a.id} className="flex items-center justify-between pl-2 text-muted-foreground">
                    <span>{scopedUsers.find((u) => u.id === a.approver_user_id)?.email ?? a.approver_user_id}</span>
                    <span className="flex items-center gap-2">
                      <Badge dot variant={DECISION_VARIANT[a.decision]}>
                        {a.decision}
                      </Badge>
                      {a.comment && <span>— {a.comment}</span>}
                    </span>
                  </div>
                ))}
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
