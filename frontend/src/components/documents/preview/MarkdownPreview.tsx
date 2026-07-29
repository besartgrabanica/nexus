import { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { MARKDOWN_CONTENT_CLASSES, fetchVersionText } from '@/lib/preview'
import { cn } from '@/lib/utils'

export function MarkdownPreview({ documentId, versionId }: { documentId: string; versionId: string }) {
  const [text, setText] = useState<string | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    setText(null)
    setError(false)
    fetchVersionText(documentId, versionId)
      .then(setText)
      .catch(() => setError(true))
  }, [documentId, versionId])

  if (error) return <div className="p-6 text-sm text-destructive">Could not load preview.</div>
  if (text === null) return <div className="p-6 text-sm text-muted-foreground">Loading preview…</div>

  return (
    <div className={cn('markdown-preview p-6 overflow-auto max-h-[480px]', MARKDOWN_CONTENT_CLASSES)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
    </div>
  )
}
