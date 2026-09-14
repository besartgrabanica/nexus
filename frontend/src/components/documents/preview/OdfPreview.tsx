import { useEffect, useState } from 'react'
import { fetchVersionExtractedText } from '@/lib/preview'

/** No formatted-rendering library is wired up for ODF (unlike docx-preview
 * for .docx) — this shows the already-extracted plain text instead. Lower
 * fidelity than the docx/xlsx previews, but functional; "Edit in Collabora"
 * is the way to see/edit the fully formatted document. */
export function OdfPreview({ documentId, versionId }: { documentId: string; versionId: string }) {
  const [text, setText] = useState<string | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    setText(null)
    setError(false)
    fetchVersionExtractedText(documentId, versionId)
      .then(setText)
      .catch(() => setError(true))
  }, [documentId, versionId])

  if (error) return <div className="p-6 text-sm text-destructive">Could not load preview.</div>
  if (text === null) return <div className="p-6 text-sm text-muted-foreground">Loading preview…</div>

  return (
    <div className="p-4">
      <div className="text-xs text-muted-foreground mb-2">
        Showing extracted text — open "Edit in Collabora" for the fully formatted document.
      </div>
      <div className="whitespace-pre-wrap text-sm max-h-[480px] overflow-auto p-3 rounded-md border border-border bg-muted/30">
        {text || <span className="text-muted-foreground">No text content extracted.</span>}
      </div>
    </div>
  )
}
