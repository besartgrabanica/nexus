import { Alert } from '@/components/ui/Alert'
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, Link2, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { Dialog } from '@/components/ui/Dialog'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { ShareLink, ShareLinkCreated } from '@/types'

export function ShareLinkDialog({ open, onClose, documentId }: { open: boolean; onClose: () => void; documentId: string }) {
  const queryClient = useQueryClient()
  const [expiresInDays, setExpiresInDays] = useState('')
  const [maxViews, setMaxViews] = useState('')
  const [password, setPassword] = useState('')
  const [justCreated, setJustCreated] = useState<ShareLinkCreated | null>(null)

  const { data: links = [] } = useQuery({
    queryKey: ['share-links', documentId],
    queryFn: async () => (await api.get<ShareLink[]>(`/documents/${documentId}/share-links`)).data,
    enabled: open,
  })

  const createMutation = useMutation({
    mutationFn: async () =>
      (
        await api.post<ShareLinkCreated>(`/documents/${documentId}/share-links`, {
          expires_in_days: expiresInDays ? Number(expiresInDays) : null,
          max_views: maxViews ? Number(maxViews) : null,
          password: password || null,
        })
      ).data,
    onSuccess: (created) => {
      setJustCreated(created)
      setExpiresInDays('')
      setMaxViews('')
      setPassword('')
      queryClient.invalidateQueries({ queryKey: ['share-links', documentId] })
    },
    onError: (err: any) => toast(err?.response?.data?.detail ?? 'Could not create share link', 'destructive'),
  })

  const revokeMutation = useMutation({
    mutationFn: async (linkId: string) => api.delete(`/documents/${documentId}/share-links/${linkId}`),
    onSuccess: () => {
      toast('Share link revoked')
      queryClient.invalidateQueries({ queryKey: ['share-links', documentId] })
    },
    onError: () => toast('Could not revoke share link', 'destructive'),
  })

  const shareUrl = justCreated ? `${window.location.origin}/share/${justCreated.token}` : null

  return (
    <Dialog open={open} onClose={onClose} title="Share externally" className="max-w-lg">
      <div className="space-y-4">
        {shareUrl && (
          <Alert variant="success">
            <p className="text-xs mb-2">
              Copy this link now — it won't be shown again. Anyone with this link can view the document until it expires or is revoked.
            </p>
            <div className="flex gap-2">
              <Input readOnly value={shareUrl} className="text-xs" />
              <Button
                variant="outline"
                title="Copy link"
                aria-label="Copy link"
                onClick={() => {
                  navigator.clipboard
                    .writeText(shareUrl)
                    .then(() => toast('Copied to clipboard'))
                    .catch(() => toast('Could not copy — select and copy the link manually', 'destructive'))
                }}
              >
                <Copy className="w-3.5 h-3.5" />
              </Button>
            </div>
          </Alert>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault()
            createMutation.mutate()
          }}
          className="grid sm:grid-cols-3 gap-2"
        >
          <Input type="number" placeholder="Expires (days)" value={expiresInDays} onChange={(e) => setExpiresInDays(e.target.value)} />
          <Input type="number" placeholder="Max views" value={maxViews} onChange={(e) => setMaxViews(e.target.value)} />
          <Input type="password" placeholder="Password (optional)" value={password} onChange={(e) => setPassword(e.target.value)} />
          <Button type="submit" className="sm:col-span-3" loading={createMutation.isPending}>
            <Link2 className="w-3.5 h-3.5" /> Create share link
          </Button>
        </form>

        <div className="space-y-1.5">
          {links.map((link) => (
            <div key={link.id} className="flex items-center justify-between gap-3 px-3 py-2 rounded-md border border-border text-xs">
              <div>
                <div>
                  {link.revoked_at ? 'Revoked' : `Expires ${formatDateTime(link.expires_at)}`}
                  {link.has_password && ' · password protected'}
                </div>
                <div className="text-muted-foreground">
                  {link.view_count} view{link.view_count === 1 ? '' : 's'}
                  {link.max_views != null && ` / ${link.max_views} max`}
                </div>
              </div>
              {!link.revoked_at && (
                <button
                  onClick={() => revokeMutation.mutate(link.id)}
                  className="text-muted-foreground hover:text-destructive"
                  title="Revoke"
                  aria-label="Revoke share link"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
    </Dialog>
  )
}
