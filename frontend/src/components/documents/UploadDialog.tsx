import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import { Dialog } from '@/components/ui/Dialog'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { ScopePicker } from '@/components/org/ScopePicker'
import { Alert } from '@/components/ui/Alert'
import { Link } from 'react-router-dom'
import { ExternalLink, Link2 } from 'lucide-react'
import { apiErrorMessage, apiStatus, capitalize } from '@/lib/access'
import { sha256Hex } from '@/lib/checksum'
import { toast } from '@/store/toast'
import type { DocumentLink, DuplicateMatch, ScopeRef } from '@/types'

const sameScope = (a: ScopeRef | null, b: ScopeRef | null) => Boolean(a && b && a.type === b.type && a.id === b.id)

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
  // Existing documents with exactly this content, found before uploading.
  const [duplicates, setDuplicates] = useState<DuplicateMatch[] | null>(null)

  useEffect(() => {
    if (open) setScope(defaultScope)
    else setDuplicates(null)
  }, [open, defaultScope])

  // The folder the upload (or a link) goes into: the one being browsed, as
  // long as the unit wasn't changed in the dialog.
  const targetFolderId = defaultFolderId && sameScope(scope, defaultScope) ? defaultFolderId : null

  /** Before uploading, ask whether this exact file is already in Nexus.
   * Quietly skipped when the file can't be hashed here or the check fails. */
  const checkMutation = useMutation({
    mutationFn: async (): Promise<DuplicateMatch[]> => {
      if (!file) return []
      try {
        const checksum = await sha256Hex(file)
        if (!checksum) return []
        return (await api.post<DuplicateMatch[]>('/documents/check-duplicate', { checksum })).data
      } catch {
        return []
      }
    },
    onSuccess: (matches) => {
      if (matches.length > 0) setDuplicates(matches)
      else mutation.mutate()
    },
  })

  const linkMutation = useMutation({
    mutationFn: async (match: DuplicateMatch) => {
      if (!scope) throw new Error('missing fields')
      return (
        await api.post<DocumentLink>(`/documents/${match.document_id}/links`, {
          ...(targetFolderId ? { folder_id: targetFolderId } : { [`${scope.type}_id`]: scope.id }),
        })
      ).data
    },
    onSuccess: (link, match) => {
      toast(`“${match.title}” is now also shown in ${link.place} — no copy was made`)
      queryClient.invalidateQueries({ queryKey: ['documents'] })
      queryClient.invalidateQueries({ queryKey: ['document-links', match.document_id] })
      reset()
      onClose()
    },
    onError: (err) => {
      const status = apiStatus(err)
      toast(
        status === 400
          ? 'That file already lives in this place — open it instead.'
          : status === 409
            ? 'That file is already shown in this place.'
            : status === 403
              ? 'You can’t show it here: that needs a Manager of the file who is at least an Author in this place.'
              : apiErrorMessage(err, 'Could not show the existing file here.'),
        'destructive',
      )
    },
  })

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
        ...(targetFolderId ? { folder_id: targetFolderId } : {}),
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
    setDuplicates(null)
  }

  return (
    <Dialog open={open} onClose={onClose} title={duplicates ? 'This file is already in Nexus' : 'Upload document'}>
      {duplicates && (
        <div className="space-y-3 text-sm" data-testid="duplicate-prompt">
          <Alert variant="warning">
            This exact file is already in Nexus. You can use the existing one instead of uploading a second copy.
          </Alert>
          <ul className="space-y-1.5">
            {duplicates.map((match) => (
              <li key={`${match.document_id}:${match.version_number}`} className="rounded-md border border-border px-3 py-2">
                <div className="font-medium text-heading">{match.title}</div>
                <div className="text-xs text-muted-foreground">
                  {capitalize(match.location)} · version {match.version_number}
                  {match.is_current_version ? '' : ' (an earlier version — the file has been changed since)'}
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Link
                    to={`/documents/${match.document_id}`}
                    onClick={() => {
                      reset()
                      onClose()
                    }}
                    className="inline-flex items-center gap-1.5 h-[26px] px-2 text-xs font-medium rounded border border-primary text-primary hover:bg-primary hover:text-white transition-colors"
                  >
                    <ExternalLink className="w-3.5 h-3.5" /> Open the existing one
                  </Link>
                  {match.can_link && scope && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      loading={linkMutation.isPending && linkMutation.variables?.document_id === match.document_id}
                      disabled={linkMutation.isPending || mutation.isPending}
                      onClick={() => linkMutation.mutate(match)}
                      title="The same file is shown here too: one file, changes show in both places"
                    >
                      <Link2 className="w-3.5 h-3.5" /> Show it {targetFolderId ? 'in this folder' : 'here'} instead
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
          {duplicates.some((m) => m.can_link) && scope && (
            <p className="text-xs text-muted-foreground">
              “Show it here instead” makes no copy: it stays one file, and changes show up in both places.
            </p>
          )}
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="secondary" onClick={() => setDuplicates(null)} disabled={mutation.isPending}>
              Back
            </Button>
            <Button type="button" variant="outline" onClick={() => mutation.mutate()} loading={mutation.isPending} disabled={linkMutation.isPending}>
              Upload anyway
            </Button>
          </div>
        </div>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          checkMutation.mutate()
        }}
        className={duplicates ? 'hidden' : 'space-y-3'}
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
          className="block w-full text-sm text-muted-foreground file:mr-3 file:rounded-md file:border file:border-solid file:border-border file:bg-card file:px-3 file:py-1 file:text-sm file:font-medium file:text-foreground hover:file:bg-accent file:cursor-pointer"
        />
        <Button type="submit" className="w-full" loading={checkMutation.isPending || mutation.isPending} disabled={!scope || !file}>
          Upload
        </Button>
      </form>
    </Dialog>
  )
}
