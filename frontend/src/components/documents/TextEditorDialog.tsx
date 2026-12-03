import { useTheme } from '@/lib/theme'
import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import Editor from '@monaco-editor/react'
import api from '@/lib/api'
import { Dialog } from '@/components/ui/Dialog'
import { Button } from '@/components/ui/Button'
import { fetchVersionText } from '@/lib/preview'
import { isDownloadNotAllowed } from '@/lib/access'
import { toast } from '@/store/toast'

const EXTENSION_BY_LANGUAGE: Record<string, string> = { xml: 'xml', markdown: 'md', plaintext: 'txt' }
const MIME_BY_LANGUAGE: Record<string, string> = { xml: 'text/xml', markdown: 'text/markdown', plaintext: 'text/plain' }

export function TextEditorDialog({
  open,
  onClose,
  documentId,
  versionId,
  expectedVersionNumber,
  language,
}: {
  open: boolean
  onClose: () => void
  documentId: string
  versionId: string
  expectedVersionNumber: number
  language: 'xml' | 'markdown' | 'plaintext'
}) {
  const queryClient = useQueryClient()
  const [text, setText] = useState<string | null>(null)
  const [theme] = useTheme()

  useEffect(() => {
    if (!open) return
    setText(null)
    fetchVersionText(documentId, versionId)
      .then(setText)
      .catch(async (error) => {
        // The editor works on the original file, which needs the download right.
        toast(
          (await isDownloadNotAllowed(error))
            ? 'Editing here needs the right to download this file, which you don’t have.'
            : 'Could not open the file for editing.',
          'destructive',
        )
        onClose()
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, documentId, versionId])

  const mutation = useMutation({
    mutationFn: async () => {
      if (text === null) throw new Error('not loaded')
      const mimeType = MIME_BY_LANGUAGE[language]
      // `new File(bits, name)` does NOT inherit `type` from a Blob passed in
      // `bits` — it defaults to "" unless passed explicitly via `options.type`
      // here. Without this, the backend falls back to mime_type=
      // "application/octet-stream" (see documents.py's `file.content_type or
      // "application/octet-stream"`), and the saved version becomes
      // unpreviewable even though it's still plain text.
      const blob = new Blob([text], { type: mimeType })
      const file = new File([blob], `edited.${EXTENSION_BY_LANGUAGE[language]}`, { type: mimeType })
      const form = new FormData()
      form.append('metadata', JSON.stringify({ expected_version_number: expectedVersionNumber }))
      form.append('file', file)
      await api.put(`/documents/${documentId}`, form)
    },
    onSuccess: () => {
      toast('Saved as a new version')
      queryClient.invalidateQueries({ queryKey: ['document', documentId] })
      queryClient.invalidateQueries({ queryKey: ['document-versions', documentId] })
      onClose()
    },
    onError: (err: any) => {
      if (err?.response?.status === 409) toast('Someone else uploaded a newer version — refresh and try again.', 'destructive')
      else if (err?.response?.status === 423) toast('This document is checked out by someone else.', 'destructive')
      else toast('Could not save — check your permissions.', 'destructive')
    },
  })

  return (
    <Dialog open={open} onClose={onClose} title="Edit document" className="max-w-3xl">
      {text === null ? (
        <div className="empty-state">Loading…</div>
      ) : (
        <div className="space-y-3">
          <div className="rounded-md border border-border overflow-hidden">
          <Editor
            height="420px"
            theme={theme === 'dark' ? 'vs-dark' : 'light'}
            language={language}
            value={text}
            onChange={(v) => setText(v ?? '')}
            options={{ minimap: { enabled: false }, fontSize: 13, scrollBeyondLastLine: false }}
          />
          </div>
          <Button className="w-full" onClick={() => mutation.mutate()} loading={mutation.isPending}>
            Save as new version
          </Button>
        </div>
      )}
    </Dialog>
  )
}
