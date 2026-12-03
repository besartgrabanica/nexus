import { useEffect, useMemo, useState } from 'react'
import { Document as PdfDocument, Page } from 'react-pdf'
import 'react-pdf/dist/Page/AnnotationLayer.css'
import 'react-pdf/dist/Page/TextLayer.css'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { fetchVersionArrayBuffer } from '@/lib/preview'
import '@/lib/pdfWorker'

export function PdfPreview({ documentId, versionId }: { documentId: string; versionId: string }) {
  const [data, setData] = useState<Uint8Array | null>(null)
  const [error, setError] = useState(false)
  const [numPages, setNumPages] = useState(0)
  const [page, setPage] = useState(1)

  useEffect(() => {
    setData(null)
    setError(false)
    setPage(1)
    fetchVersionArrayBuffer(documentId, versionId)
      .then((buf) => setData(new Uint8Array(buf)))
      .catch(() => setError(true))
  }, [documentId, versionId])

  // react-pdf compares `file` by reference to decide whether to reload the
  // document — an inline `{ data }` literal is a new object every render, so
  // without this memo it reloads on every state change (e.g. after
  // onLoadSuccess sets numPages). The reload then fails outright: pdf.js
  // transfers (detaches) the underlying ArrayBuffer to its worker on the
  // first load, so the second load throws DataCloneError on the now-detached
  // buffer. Keying the memo on `data` keeps the same object across re-renders.
  const file = useMemo(() => (data ? { data } : null), [data])

  if (error) return <div className="p-6 text-sm text-destructive">Could not load preview.</div>
  if (!file) return <div className="empty-state">Loading preview…</div>

  return (
    <div className="flex flex-col items-center p-4 rounded-md bg-muted overflow-auto">
      <PdfDocument
        file={file}
        onLoadSuccess={({ numPages }) => setNumPages(numPages)}
        onLoadError={(err) => console.error('Could not load PDF:', err.message)}
        loading={<div className="empty-state">Rendering…</div>}
        error={<div className="p-6 text-sm text-destructive">Could not render PDF.</div>}
      >
        <Page pageNumber={page} width={640} className="shadow-card" />
      </PdfDocument>
      {numPages > 1 && (
        <div className="flex items-center gap-3 mt-3">
          <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
            <ChevronLeft className="w-3.5 h-3.5" />
          </Button>
          <span className="text-xs text-muted-foreground">
            Page {page} of {numPages}
          </span>
          <Button size="sm" variant="outline" disabled={page >= numPages} onClick={() => setPage((p) => p + 1)}>
            <ChevronRight className="w-3.5 h-3.5" />
          </Button>
        </div>
      )}
    </div>
  )
}
