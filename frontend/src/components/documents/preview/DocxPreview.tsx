import { useEffect, useRef, useState } from 'react'
import { renderAsync } from 'docx-preview'
import { fetchVersionArrayBuffer } from '@/lib/preview'

export function DocxPreview({ documentId, versionId }: { documentId: string; versionId: string }) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [error, setError] = useState(false)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setError(false)
    setLoading(true)
    let cancelled = false

    fetchVersionArrayBuffer(documentId, versionId)
      .then(async (buf) => {
        if (cancelled || !containerRef.current) return
        containerRef.current.innerHTML = ''
        await renderAsync(buf, containerRef.current, undefined, {
          ignoreWidth: true,
          ignoreHeight: true,
        })
      })
      .catch(() => !cancelled && setError(true))
      .finally(() => !cancelled && setLoading(false))

    return () => {
      cancelled = true
    }
  }, [documentId, versionId])

  return (
    <div className="max-h-[600px] overflow-auto p-4 rounded-md bg-muted">
      {loading && <div className="empty-state">Loading preview…</div>}
      {error && <div className="p-6 text-sm text-destructive">Could not load preview.</div>}
      {/* docx-preview renders dark text meant for a white page: keep a paper surface in both themes. */}
      <div ref={containerRef} className="docx-preview-container text-sm bg-white text-black rounded shadow-card [color-scheme:light]" />
    </div>
  )
}
