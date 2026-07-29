import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import { Dialog } from '@/components/ui/Dialog'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { ScopePicker } from '@/components/org/ScopePicker'
import { toast } from '@/store/toast'
import type { ScopeRef } from '@/types'

export function UploadDialog({
  open,
  onClose,
  defaultScope = null,
  defaultFolderId = null,
}: {
  open: boolean
  onClose: () => void
  defaultScope?: ScopeRef | null
  defaultFolderId?: string | null
}) {
  const queryClient = useQueryClient()
  const [title, setTitle] = useState('')
  const [docType, setDocType] = useState('')
  const [tags, setTags] = useState('')
  const [scope, setScope] = useState<ScopeRef | null>(defaultScope)
  const [file, setFile] = useState<File | null>(null)

  useEffect(() => {
    if (open) setScope(defaultScope)
  }, [open, defaultScope])

  const mutation = useMutation({
    mutationFn: async () => {
      if (!file || !scope) throw new Error('missing fields')
      const metadata = {
        title,
        doc_type: docType,
        tags: tags
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
        [`${scope.type}_id`]: scope.id,
        ...(defaultFolderId && scope === defaultScope ? { folder_id: defaultFolderId } : {}),
      }
      const form = new FormData()
      form.append('metadata', JSON.stringify(metadata))
      form.append('file', file)
      await api.post('/documents', form)
    },
    onSuccess: () => {
      toast('Document uploaded')
      queryClient.invalidateQueries({ queryKey: ['documents'] })
      reset()
      onClose()
    },
    onError: () => toast('Upload failed — check your permissions and fields', 'destructive'),
  })

  function reset() {
    setTitle('')
    setDocType('')
    setTags('')
    setScope(null)
    setFile(null)
  }

  return (
    <Dialog open={open} onClose={onClose} title="Upload document">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          mutation.mutate()
        }}
        className="space-y-3"
      >
        <Input placeholder="Title" value={title} onChange={(e) => setTitle(e.target.value)} required />
        <Input
          placeholder="Document type (e.g. policy, bpmn_diagram)"
          value={docType}
          onChange={(e) => setDocType(e.target.value)}
          required
        />
        <Input placeholder="Tags (comma separated)" value={tags} onChange={(e) => setTags(e.target.value)} />
        <ScopePicker value={scope} onChange={setScope} />
        <input
          type="file"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          required
          className="text-sm w-full"
        />
        <Button type="submit" className="w-full" loading={mutation.isPending} disabled={!scope || !file}>
          Upload
        </Button>
      </form>
    </Dialog>
  )
}
