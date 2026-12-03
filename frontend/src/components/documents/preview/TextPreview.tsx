import { useTheme } from '@/lib/theme'
import { useEffect, useState } from 'react'
import Editor from '@monaco-editor/react'
import { fetchVersionText } from '@/lib/preview'

export function TextPreview({
  documentId,
  versionId,
  language = 'plaintext',
}: {
  documentId: string
  versionId: string
  language?: string
}) {
  const [text, setText] = useState<string | null>(null)
  const [error, setError] = useState(false)
  const [theme] = useTheme()

  useEffect(() => {
    setText(null)
    setError(false)
    fetchVersionText(documentId, versionId)
      .then(setText)
      .catch(() => setError(true))
  }, [documentId, versionId])

  if (error) return <div className="p-6 text-sm text-destructive">Could not load preview.</div>
  if (text === null) return <div className="empty-state">Loading preview…</div>

  return (
    <Editor
      height="480px"
      theme={theme === 'dark' ? 'vs-dark' : 'light'}
      language={language}
      value={text}
      options={{ readOnly: true, minimap: { enabled: false }, fontSize: 13, scrollBeyondLastLine: false }}
    />
  )
}
