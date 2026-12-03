import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import { Dialog } from '@/components/ui/Dialog'
import { Button } from '@/components/ui/Button'
import { Textarea } from '@/components/ui/Input'
import { toast } from '@/store/toast'

export function NewVersionDialog({
  open,
  onClose,
  documentId,
  expectedVersionNumber,
}: {
  open: boolean
  onClose: () => void
  documentId: string
  expectedVersionNumber: number
}) {
  const queryClient = useQueryClient()
  const [file, setFile] = useState<File | null>(null)
  const [changelogNote, setChangelogNote] = useState('')

  const mutation = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error('missing file')
      const form = new FormData()
      form.append('metadata', JSON.stringify({ expected_version_number: expectedVersionNumber, changelog_note: changelogNote }))
      form.append('file', file)
      await api.put(`/documents/${documentId}`, form)
    },
    onSuccess: () => {
      toast('New version uploaded')
      queryClient.invalidateQueries({ queryKey: ['document', documentId] })
      queryClient.invalidateQueries({ queryKey: ['document-versions', documentId] })
      setFile(null)
      setChangelogNote('')
      onClose()
    },
    onError: (err: any) => {
      if (err?.response?.status === 409) {
        toast('Someone else uploaded a newer version — refresh and try again.', 'destructive')
      } else {
        toast('Upload failed — check your permissions.', 'destructive')
      }
    },
  })

  return (
    <Dialog open={open} onClose={onClose} title={`Upload version ${expectedVersionNumber + 1}`}>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          mutation.mutate()
        }}
        className="space-y-3"
      >
        <Textarea
          placeholder="What changed in this version? (optional)"
          value={changelogNote}
          onChange={(e) => setChangelogNote(e.target.value)}
          rows={3}
        />
        <input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required className="block w-full text-sm text-muted-foreground file:mr-3 file:rounded-md file:border file:border-solid file:border-border file:bg-card file:px-3 file:py-1 file:text-sm file:font-medium file:text-foreground hover:file:bg-accent file:cursor-pointer" />
        <Button type="submit" className="w-full" loading={mutation.isPending} disabled={!file}>
          Upload new version
        </Button>
      </form>
    </Dialog>
  )
}
