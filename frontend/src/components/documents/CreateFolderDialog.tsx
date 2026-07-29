import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import { Dialog } from '@/components/ui/Dialog'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { toast } from '@/store/toast'
import type { ScopeRef } from '@/types'

export function CreateFolderDialog({
  open,
  onClose,
  scope,
  parentFolderId,
}: {
  open: boolean
  onClose: () => void
  scope: ScopeRef
  parentFolderId: string | null
}) {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')

  const mutation = useMutation({
    mutationFn: async () =>
      api.post('/folders', {
        name,
        parent_folder_id: parentFolderId,
        [`${scope.type}_id`]: scope.id,
      }),
    onSuccess: () => {
      toast('Folder created')
      queryClient.invalidateQueries({ queryKey: ['folders'] })
      queryClient.invalidateQueries({ queryKey: ['folders-all'] })
      setName('')
      onClose()
    },
    onError: () => toast('Could not create folder — check your permissions and try a different name', 'destructive'),
  })

  return (
    <Dialog open={open} onClose={onClose} title="New folder">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          mutation.mutate()
        }}
        className="space-y-3"
      >
        <Input placeholder="Folder name" value={name} onChange={(e) => setName(e.target.value)} required autoFocus />
        <Button type="submit" className="w-full" loading={mutation.isPending} disabled={!name.trim()}>
          Create
        </Button>
      </form>
    </Dialog>
  )
}
