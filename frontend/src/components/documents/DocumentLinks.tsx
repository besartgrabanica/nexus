import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link2, Plus, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { useDocumentLinks } from '@/hooks/useAccess'
import { useAllFoldersInScope } from '@/hooks/useFolders'
import { ScopePicker } from '@/components/org/ScopePicker'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Dialog } from '@/components/ui/Dialog'
import { Select } from '@/components/ui/Input'
import { apiErrorMessage, apiStatus, capitalize } from '@/lib/access'
import { toast } from '@/store/toast'
import type { DocumentLink, Folder, LinkRole, ScopeRef } from '@/types'

/** What a link passes on to the people of the place it points into. */
export const LINK_ROLE_OPTIONS: { value: LinkRole; label: string; hint: string }[] = [
  { value: 'reader', label: 'Read', hint: 'open and read the file' },
  { value: 'author', label: 'Add', hint: 'read it, and add to it as its author could' },
  { value: 'editor', label: 'Edit', hint: 'read it and change it, including uploading new versions' },
]

const LINK_ROLE_LABEL: Record<LinkRole, string> = { reader: 'read', author: 'add', editor: 'edit' }

export function describeLinkRights(link: Pick<DocumentLink, 'max_role' | 'can_download'>) {
  return `People there can ${LINK_ROLE_LABEL[link.max_role] ?? link.max_role} · ${link.can_download ? 'may download' : 'no downloading'}`
}

export function invalidateLinkQueries(queryClient: ReturnType<typeof useQueryClient>, documentId: string) {
  queryClient.invalidateQueries({ queryKey: ['document-links', documentId] })
  queryClient.invalidateQueries({ queryKey: ['documents'] })
}

/** Folder names with their path ("Contracts / Templates"), sorted, for a flat picker. */
function folderPaths(folders: Folder[]): { id: string; path: string }[] {
  const byId = new Map(folders.map((f) => [f.id, f]))
  const pathOf = (folder: Folder): string => {
    const names = [folder.name]
    const seen = new Set([folder.id])
    let parent = folder.parent_folder_id ? byId.get(folder.parent_folder_id) : undefined
    while (parent && !seen.has(parent.id)) {
      names.unshift(parent.name)
      seen.add(parent.id)
      parent = parent.parent_folder_id ? byId.get(parent.parent_folder_id) : undefined
    }
    return names.join(' / ')
  }
  return folders.map((f) => ({ id: f.id, path: pathOf(f) })).sort((a, b) => a.path.localeCompare(b.path))
}

/** "Also appears in": the other places this one file is shown in. */
export function DocumentLinksCard({
  documentId,
  documentTitle,
  canManage,
}: {
  documentId: string
  documentTitle: string
  /** Managers of the document may add links and change what they pass on. */
  canManage: boolean
}) {
  const queryClient = useQueryClient()
  const { data: links = [], error } = useDocumentLinks(documentId)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [removing, setRemoving] = useState<string | null>(null)

  const updateMutation = useMutation({
    mutationFn: async ({ link, change }: { link: DocumentLink; change: { max_role?: LinkRole; can_download?: boolean } }) =>
      (await api.patch<DocumentLink>(`/documents/${documentId}/links/${link.id}`, change)).data,
    onSuccess: () => {
      toast('Changed what this link passes on')
      invalidateLinkQueries(queryClient, documentId)
    },
    onError: (err) => toast(apiErrorMessage(err, 'Could not change the link — check your permissions.'), 'destructive'),
  })

  const removeMutation = useMutation({
    mutationFn: async (link: DocumentLink) => api.delete(`/documents/${documentId}/links/${link.id}`),
    onSuccess: (_res, link) => {
      toast(`No longer shown in ${link.place}`)
      setRemoving(null)
      invalidateLinkQueries(queryClient, documentId)
    },
    onError: (err) => toast(apiErrorMessage(err, 'Could not remove the link — check your permissions.'), 'destructive'),
  })

  // People who can neither see the links nor add one get no empty box.
  if (!canManage && (error || links.length === 0)) return null

  return (
    <Card className="mb-4" data-testid="links-card">
      <CardHeader>
        <CardTitle>
          <Link2 className="w-4 h-4 text-muted-foreground" aria-hidden /> Also appears in
        </CardTitle>
        {canManage && (
          <Button size="sm" variant="outline" onClick={() => setDialogOpen(true)}>
            <Plus className="w-3.5 h-3.5" /> Show in another folder…
          </Button>
        )}
      </CardHeader>
      <CardContent>
        {links.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            This file is shown only in the place it lives in. You can show it in other folders too — it stays one file,
            no copies.
          </p>
        ) : (
          <ul className="space-y-1.5">
            {links.map((link) => (
              <li key={link.id} className="rounded-md border border-border px-3 py-2 text-sm" data-testid="link-row">
                <div className="flex items-center gap-3 flex-wrap">
                  <div className="min-w-0 flex-1 basis-56">
                    <div className="font-medium text-heading">{capitalize(link.place)}</div>
                    {!canManage && <div className="text-xs text-muted-foreground">{describeLinkRights(link)}</div>}
                  </div>
                  {canManage && (
                    <>
                      <label className="flex items-center gap-1.5 text-xs text-muted-foreground whitespace-nowrap">
                        People there can
                        <Select
                          className="w-24"
                          value={link.max_role}
                          disabled={updateMutation.isPending}
                          onChange={(e) => updateMutation.mutate({ link, change: { max_role: e.target.value as LinkRole } })}
                        >
                          {LINK_ROLE_OPTIONS.map((o) => (
                            <option key={o.value} value={o.value} title={o.hint}>
                              {o.label.toLowerCase()}
                            </option>
                          ))}
                        </Select>
                      </label>
                      <label className="flex items-center gap-1.5 text-xs whitespace-nowrap cursor-pointer">
                        <input
                          type="checkbox"
                          checked={link.can_download}
                          disabled={updateMutation.isPending}
                          onChange={(e) => updateMutation.mutate({ link, change: { can_download: e.target.checked } })}
                        />
                        May download
                      </label>
                    </>
                  )}
                  <button
                    type="button"
                    title="Remove from that place"
                    aria-label={`Remove from ${link.place}`}
                    onClick={() => setRemoving(removing === link.id ? null : link.id)}
                    className="shrink-0 p-1 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
                {removing === link.id && (
                  <div className="mt-2 pt-2 border-t border-border flex items-center gap-2 flex-wrap text-xs">
                    <span className="flex-1 min-w-[12rem] text-muted-foreground">
                      The file itself stays where it lives. People who only saw it through this place lose access to it.
                    </span>
                    <Button size="sm" variant="destructive" loading={removeMutation.isPending} onClick={() => removeMutation.mutate(link)}>
                      Remove from there
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => setRemoving(null)}>
                      Cancel
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>

      <LinkToFolderDialog open={dialogOpen} onClose={() => setDialogOpen(false)} documentId={documentId} documentTitle={documentTitle} />
    </Card>
  )
}

/** Pick a unit, then a folder in it (or its top level), and what the people
 * of that place may do with the file. */
export function LinkToFolderDialog({
  open,
  onClose,
  documentId,
  documentTitle,
}: {
  open: boolean
  onClose: () => void
  documentId: string
  documentTitle: string
}) {
  const queryClient = useQueryClient()
  const [scope, setScope] = useState<ScopeRef | null>(null)
  const [folderId, setFolderId] = useState('')
  const [maxRole, setMaxRole] = useState<LinkRole>('reader')
  const [canDownload, setCanDownload] = useState(true)
  const [problem, setProblem] = useState<string | null>(null)

  const { data: folders = [], isLoading: foldersLoading } = useAllFoldersInScope(scope)
  const options = useMemo(() => folderPaths(folders), [folders])

  useEffect(() => {
    setFolderId('')
    setProblem(null)
  }, [scope?.type, scope?.id])

  useEffect(() => {
    if (!open) return
    setScope(null)
    setMaxRole('reader')
    setCanDownload(true)
    setProblem(null)
  }, [open])

  const mutation = useMutation({
    mutationFn: async () =>
      (
        await api.post<DocumentLink>(`/documents/${documentId}/links`, {
          ...(folderId ? { folder_id: folderId } : { [`${scope!.type}_id`]: scope!.id }),
          max_role: maxRole,
          can_download: canDownload,
        })
      ).data,
    onSuccess: (link) => {
      toast(`Now also shown in ${link.place}`)
      invalidateLinkQueries(queryClient, documentId)
      onClose()
    },
    onError: (err) => {
      const status = apiStatus(err)
      setProblem(
        status === 409
          ? 'This file is already shown in that place.'
          : status === 400
            ? apiErrorMessage(err, 'The file already lives in that place.')
            : status === 403
              ? 'You can’t place files there. You need to be a Manager of this file and at least an Author in the place you pick.'
              : apiErrorMessage(err, 'Could not show the file there.'),
      )
    },
  })

  return (
    <Dialog open={open} onClose={onClose} title={`Show “${documentTitle}” in another folder`} className="max-w-xl">
      <form
        className="space-y-4 text-sm"
        onSubmit={(e) => {
          e.preventDefault()
          setProblem(null)
          if (scope) mutation.mutate()
        }}
      >
        <Alert variant="info">
          This is the same file, not a copy: a change made in one place shows everywhere. If you remove the link later,
          people who only saw the file through that place lose access to it.
        </Alert>

        <div>
          <span className="form-label">Where should it appear?</span>
          <ScopePicker value={scope} onChange={setScope} />
          {scope && (
            <Select className="mt-2" value={folderId} onChange={(e) => setFolderId(e.target.value)} aria-label="Folder">
              <option value="">{foldersLoading ? 'Loading folders…' : 'Top level (not in a folder)'}</option>
              {options.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.path}
                </option>
              ))}
            </Select>
          )}
          {scope && !foldersLoading && options.length === 0 && (
            <p className="mt-1 text-xs text-muted-foreground">There are no folders there that you can see.</p>
          )}
        </div>

        <fieldset>
          <legend className="form-label">People there can</legend>
          <div className="space-y-1.5">
            {LINK_ROLE_OPTIONS.map((o) => (
              <label key={o.value} className="flex items-start gap-2 cursor-pointer">
                <input type="radio" name="link-max-role" className="mt-1" checked={maxRole === o.value} onChange={() => setMaxRole(o.value)} />
                <span>
                  <span className="font-medium text-heading">{o.label}</span>{' '}
                  <span className="text-muted-foreground">— {o.hint}</span>
                </span>
              </label>
            ))}
          </div>
          <p className="mt-1.5 text-xs text-muted-foreground">
            Nobody gets more than their own role in that place: a Reader there stays a reader of this file.
          </p>
        </fieldset>

        <label className="flex items-center gap-2 cursor-pointer">
          <input type="checkbox" checked={canDownload} onChange={(e) => setCanDownload(e.target.checked)} />
          <span>
            <span className="font-medium text-heading">May download</span>{' '}
            <span className="text-muted-foreground">— otherwise they only get a preview with their name on it</span>
          </span>
        </label>

        {problem && <Alert variant="danger">{problem}</Alert>}

        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending} disabled={!scope}>
            <Link2 className="w-3.5 h-3.5" /> Show it there
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
