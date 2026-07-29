import { useEffect, useState } from 'react'
import { fetchVersionBlob } from '@/lib/preview'

export function ImagePreview({ documentId, versionId }: { documentId: string; versionId: string }) {
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    setUrl(null)
    setError(false)
    let objectUrl: string | null = null
    fetchVersionBlob(documentId, versionId)
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob)
        setUrl(objectUrl)
      })
      .catch(() => setError(true))
    return () => {
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [documentId, versionId])

  if (error) return <div className="p-6 text-sm text-destructive">Could not load preview.</div>
  if (!url) return <div className="p-6 text-sm text-muted-foreground">Loading preview…</div>

  return (
    <div className="flex justify-center p-4 bg-muted/30">
      <img src={url} alt="Document preview" className="max-h-[560px] max-w-full object-contain rounded-md" />
    </div>
  )
}
