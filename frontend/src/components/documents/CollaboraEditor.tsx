import { useEffect, useState } from 'react'
import api from '@/lib/api'
import { Dialog } from '@/components/ui/Dialog'

export function CollaboraEditor({ open, onClose, documentId }: { open: boolean; onClose: () => void; documentId: string }) {
  const [iframeSrc, setIframeSrc] = useState<string | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    if (!open) return
    setIframeSrc(null)
    setError(false)
    api
      .post<{ iframe_src: string }>(`/documents/${documentId}/collabora/session`)
      .then((res) => setIframeSrc(res.data.iframe_src))
      .catch(() => setError(true))
  }, [open, documentId])

  return (
    <Dialog open={open} onClose={onClose} title="Edit in Collabora Online" className="max-w-5xl">
      <div className="h-[75vh]">
        {error && <div className="p-6 text-sm text-destructive">Could not start an editing session — check your permissions.</div>}
        {!error && !iframeSrc && <div className="p-6 text-sm text-muted-foreground">Starting editor…</div>}
        {iframeSrc && (
          <iframe
            src={iframeSrc}
            className="w-full h-full border-0 rounded-md"
            allow="clipboard-read; clipboard-write"
            title="Collabora Online editor"
          />
        )}
      </div>
    </Dialog>
  )
}
