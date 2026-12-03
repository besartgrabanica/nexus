import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ShieldCheck } from 'lucide-react'
import api from '@/lib/api'
import { fetchVersionExtractedText } from '@/lib/preview'
import { Alert } from '@/components/ui/Alert'
import type { ProtectedPreviewInfo } from '@/types'

/**
 * What people without the download right see instead of the file itself:
 * the pages as pictures, each with the viewer's name printed across it by
 * the server. The page images need the Authorization header, so each one is
 * fetched as a blob when it scrolls into view and shown through an object
 * URL (revoked again when the preview closes).
 */
export function ProtectedPreview({ documentId, versionId }: { documentId: string; versionId: string }) {
  const base = `/documents/${documentId}/versions/${versionId}`
  const { data: info, isLoading, error } = useQuery({
    queryKey: ['protected-preview', documentId, versionId],
    queryFn: async () => (await api.get<ProtectedPreviewInfo>(`${base}/protected-preview`)).data,
    retry: false,
    staleTime: 60_000,
  })
  const [current, setCurrent] = useState(1)

  if (isLoading) return <div className="empty-state">Preparing the preview…</div>

  const notice = (
    <Alert variant="info" icon={false} className="mb-3 items-center">
      <span className="flex items-center gap-2">
        <ShieldCheck className="w-4 h-4 shrink-0 text-primary" aria-hidden />
        <span>
          Shown with your name on it — downloading is not allowed for you.
          {info?.watermark && <span className="text-muted-foreground"> ({info.watermark})</span>}
        </span>
      </span>
    </Alert>
  )

  if (error || !info || !info.supported || info.page_count < 1) {
    return (
      <div>
        {notice}
        <Alert variant="warning" className="mb-3">
          {info?.reason || 'This file can’t be shown as pages.'} Below is its text, without the layout.
        </Alert>
        <ExtractedText documentId={documentId} versionId={versionId} />
      </div>
    )
  }

  return (
    <div>
      {notice}
      <div className="relative rounded-md bg-muted">
        <div
          className="sticky top-0 z-10 flex justify-center pointer-events-none"
          aria-live="polite"
          data-testid="protected-page-indicator"
        >
          <span className="mt-2 rounded-full border border-border bg-card px-3 py-0.5 text-xs font-semibold text-muted-foreground shadow-card">
            Page {current} of {info.page_count}
          </span>
        </div>
        <div className="max-h-[70vh] overflow-y-auto px-4 pb-4 pt-2 space-y-4" data-testid="protected-pages">
          {Array.from({ length: info.page_count }, (_, i) => (
            <ProtectedPage key={i} url={`${base}/protected-preview/pages/${i + 1}`} number={i + 1} total={info.page_count} onVisible={setCurrent} />
          ))}
        </div>
      </div>
    </div>
  )
}

function ProtectedPage({
  url,
  number,
  total,
  onVisible,
}: {
  url: string
  number: number
  total: number
  onVisible: (page: number) => void
}) {
  const holder = useRef<HTMLDivElement>(null)
  const [near, setNear] = useState(false)
  const [src, setSrc] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)

  // Load a page only once it is about to scroll into view; report the page
  // that fills the viewport for the "Page x of y" label.
  useEffect(() => {
    const element = holder.current
    if (!element) return
    const root = element.parentElement
    const loader = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setNear(true)
          loader.disconnect()
        }
      },
      { root, rootMargin: '600px 0px' },
    )
    const reporter = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) onVisible(number)
      },
      { root, rootMargin: '-45% 0px -45% 0px' },
    )
    loader.observe(element)
    reporter.observe(element)
    return () => {
      loader.disconnect()
      reporter.disconnect()
    }
  }, [number, onVisible])

  useEffect(() => {
    if (!near) return
    let objectUrl: string | null = null
    let cancelled = false
    api
      .get(url, { responseType: 'blob' })
      .then((res) => {
        if (cancelled) return
        objectUrl = URL.createObjectURL(res.data)
        setSrc(objectUrl)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [near, url])

  return (
    <div ref={holder} className="flex flex-col items-center">
      {src ? (
        <img
          src={src}
          alt={`Page ${number} of ${total}`}
          draggable={false}
          onContextMenu={(e) => e.preventDefault()}
          className="max-w-full h-auto rounded-sm border border-border shadow-card select-none bg-white"
        />
      ) : (
        <div className="w-full max-w-[640px] aspect-[1/1.3] rounded-sm border border-border bg-card flex items-center justify-center text-sm text-muted-foreground">
          {failed ? `Page ${number} could not be loaded.` : `Loading page ${number}…`}
        </div>
      )}
      {total > 1 && (
        <div className="mt-1.5 text-xs text-muted-foreground">
          Page {number} of {total}
        </div>
      )}
    </div>
  )
}

function ExtractedText({ documentId, versionId }: { documentId: string; versionId: string }) {
  const { data: text, isLoading, error } = useQuery({
    queryKey: ['version-text', documentId, versionId],
    queryFn: () => fetchVersionExtractedText(documentId, versionId),
    retry: false,
  })
  if (isLoading) return <div className="empty-state">Loading the text…</div>
  if (error) return <div className="empty-state">The text of this file could not be loaded.</div>
  if (!text?.trim()) return <div className="empty-state">This file has no text that can be shown here.</div>
  return (
    <pre className="max-h-[60vh] overflow-auto whitespace-pre-wrap break-words rounded-md border border-border bg-muted p-4 text-sm font-sans text-foreground">
      {text}
    </pre>
  )
}
