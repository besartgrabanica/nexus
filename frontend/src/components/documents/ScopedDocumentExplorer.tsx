import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ChevronRight, Link2, Search, Users, X } from 'lucide-react'
import api from '@/lib/api'
import { useDocuments, useDocumentSearch } from '@/hooks/useDocuments'
import { useAllFoldersInScope } from '@/hooks/useFolders'
import { useItemAccess } from '@/hooks/useAccess'
import { AccessDialog, RestrictedBadge } from '@/components/access/AccessPanel'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { apiErrorMessage } from '@/lib/access'
import { Input } from '@/components/ui/Input'
import { Badge, STATUS_VARIANT } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'
import { CreateFolderDialog } from '@/components/documents/CreateFolderDialog'
import { FileTypeIcon } from '@/components/documents/FileTypeIcon'
import { previewKindForMime, PREVIEW_KIND_LABEL } from '@/lib/preview'
import { FolderTree } from '@/components/documents/FolderTree'
import { Breadcrumb } from '@/components/documents/Breadcrumb'
import { SubscribeButton } from '@/components/documents/SubscribeButton'
import { formatDate } from '@/lib/utils'
import { toast } from '@/store/toast'
import { Link } from 'react-router-dom'
import type { Document, DocumentSearchResult, ScopeRef } from '@/types'

const DOCUMENT_DND_TYPE = 'application/x-nexus-document'

/** The "browse a single scope's folders and documents" experience — extracted
 * from DocumentsPage so it can be reused by both the dropdown-based
 * DocumentsPage and the tile-based Home explorer without duplicating the
 * folder tree / breadcrumb / drag-and-drop wiring. currentFolderId stays a
 * controlled prop (not owned here) since callers also need it for their own
 * Upload dialog's defaultFolderId. */
export function ScopedDocumentExplorer({
  scope,
  currentFolderId,
  onFolderChange,
  onExitScope,
}: {
  scope: ScopeRef
  currentFolderId: string | null
  onFolderChange: (folderId: string | null) => void
  onExitScope?: () => void
}) {
  const queryClient = useQueryClient()
  const [q, setQ] = useState('')
  const [docType, setDocType] = useState('')
  const [createFolderOpen, setCreateFolderOpen] = useState(false)
  const [createFolderParent, setCreateFolderParent] = useState<string | null>(null)
  const [accessOpen, setAccessOpen] = useState(false)
  const [unlinking, setUnlinking] = useState<Document | null>(null)

  const [debouncedQ, setDebouncedQ] = useState('')
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQ(q), 300)
    return () => clearTimeout(timer)
  }, [q])
  const isSearchMode = debouncedQ.trim().length > 0

  const { data: folders = [] } = useAllFoldersInScope(scope)
  const currentFolder = currentFolderId ? folders.find((f) => f.id === currentFolderId) : undefined
  const { data: folderAccess } = useItemAccess('folder', currentFolderId)

  const scopeFilterParams = { [`${scope.type}_id`]: scope.id }
  const folderFilterParams = currentFolderId ? { folder_id: currentFolderId } : { root_only: true }

  const { data: browsedDocuments = [], isLoading: isBrowseLoading } = useDocuments({
    doc_type: docType || undefined,
    ...scopeFilterParams,
    ...folderFilterParams,
  })
  const { data: searchResults = [], isLoading: isSearchLoading } = useDocumentSearch(debouncedQ)

  const documents: Document[] = isSearchMode ? searchResults : browsedDocuments
  const hasLinked = documents.some((doc) => doc.link)
  const isLoading = isSearchMode ? isSearchLoading : isBrowseLoading

  const moveDocument = useMutation({
    mutationFn: async ({ documentId, folderId }: { documentId: string; folderId: string | null }) =>
      api.patch(`/documents/${documentId}`, folderId ? { folder_id: folderId } : { move_to_root: true }),
    onSuccess: () => {
      toast('Document moved')
      queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
    onError: () => toast('Could not move document', 'destructive'),
  })

  const unlinkDocument = useMutation({
    mutationFn: async (doc: Document) => api.delete(`/documents/${doc.id}/links/${doc.link!.id}`),
    onSuccess: (_res, doc) => {
      toast(`“${doc.title}” was removed from this folder — the file itself is still where it lives`)
      setUnlinking(null)
      queryClient.invalidateQueries({ queryKey: ['documents'] })
      queryClient.invalidateQueries({ queryKey: ['document-links', doc.id] })
    },
    onError: (err) => {
      setUnlinking(null)
      toast(
        apiErrorMessage(err, 'Could not remove it from this folder — that needs an Editor here or a Manager of the file.'),
        'destructive',
      )
    },
  })

  const moveFolder = useMutation({
    mutationFn: async ({ folderId, newParentId }: { folderId: string; newParentId: string | null }) =>
      api.patch(`/folders/${folderId}`, newParentId ? { parent_folder_id: newParentId } : { move_to_root: true }),
    onSuccess: () => {
      toast('Folder moved')
      queryClient.invalidateQueries({ queryKey: ['folders-all'] })
    },
    onError: () => toast('Could not move folder', 'destructive'),
  })

  return (
    <div className="flex flex-col lg:flex-row gap-4 items-start">
      <Card className="w-full lg:w-60 shrink-0 p-2 lg:sticky lg:top-[calc(var(--topbar-height)+24px)] lg:max-h-[calc(100vh-var(--topbar-height)-48px)] overflow-y-auto">
        <FolderTree
          folders={folders}
          selectedFolderId={currentFolderId}
          onSelect={onFolderChange}
          onMoveDocument={(documentId, folderId) => moveDocument.mutate({ documentId, folderId })}
          onMoveFolder={(folderId, newParentId) => moveFolder.mutate({ folderId, newParentId })}
          onCreateFolder={(parentFolderId) => {
            setCreateFolderParent(parentFolderId)
            setCreateFolderOpen(true)
          }}
        />
      </Card>

      <div className="flex-1 min-w-0 w-full">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-1">
            {onExitScope && (
              <>
                <button onClick={onExitScope} className="text-sm text-muted-foreground hover:text-heading hover:underline">
                  Home
                </button>
                <ChevronRight className="w-3.5 h-3.5 mt-[3px] text-muted-foreground" />
              </>
            )}
            <Breadcrumb folderId={currentFolderId} onNavigate={onFolderChange} />
          </div>
          {currentFolderId && (
            <div className="flex items-center gap-2 shrink-0">
              {(currentFolder?.restricted || folderAccess?.restricted) && <RestrictedBadge kind="folder" label />}
              {folderAccess && (
                <Button size="sm" variant="outline" onClick={() => setAccessOpen(true)}>
                  <Users className="w-3.5 h-3.5" /> {folderAccess.can_manage ? 'Manage access' : 'Who has access'}
                </Button>
              )}
              <SubscribeButton folderId={currentFolderId} />
            </div>
          )}
        </div>

        <div className="filter-bar">
          <div className="relative flex-1 min-w-[14rem]">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <Input
              placeholder="Search titles and document content…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              className="pl-9"
            />
          </div>
          <Input placeholder="Filter by type…" value={docType} onChange={(e) => setDocType(e.target.value)} className="w-56" />
        </div>

        <Card
          onDragOver={(e) => {
            if (e.dataTransfer.types.includes(DOCUMENT_DND_TYPE)) e.preventDefault()
          }}
          onDrop={(e) => {
            const docId = e.dataTransfer.getData(DOCUMENT_DND_TYPE)
            if (docId) moveDocument.mutate({ documentId: docId, folderId: currentFolderId })
          }}
        >
          {isLoading ? (
            <div className="empty-state">Loading…</div>
          ) : documents.length === 0 ? (
            <div className="empty-state">No documents found.</div>
          ) : (
            <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th className="w-10">
                    <span className="sr-only">File type</span>
                  </th>
                  <th>Title</th>
                  <th>Format</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Tags</th>
                  <th>Updated</th>
                  {hasLinked && (
                    <th>
                      <span className="sr-only">Actions</span>
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {documents.map((doc) => (
                  <tr
                    key={doc.id}
                    // A linked file is only shown here; dragging it would move the original.
                    draggable={!doc.link}
                    onDragStart={(e) => e.dataTransfer.setData(DOCUMENT_DND_TYPE, doc.id)}
                    className={doc.link ? undefined : 'cursor-grab active:cursor-grabbing'}
                  >
                    <td>
                      <FileTypeIcon mimeType={doc.current_version_mime_type} />
                    </td>
                    <td>
                      <Link to={`/documents/${doc.id}`} className="font-semibold text-heading hover:text-primary hover:underline">
                        {doc.title}
                      </Link>
                      {doc.link && (
                        <span
                          className="ml-1.5 inline-flex align-middle text-primary"
                          title="Lives in another place; shown here by link"
                          data-testid="linked-marker"
                        >
                          <Link2 className="w-3.5 h-3.5" aria-hidden />
                          <span className="sr-only">Lives in another place; shown here by link</span>
                        </span>
                      )}
                      {doc.restricted && <RestrictedBadge kind="document" className="ml-1.5" />}
                      {isSearchMode && (doc as DocumentSearchResult).snippet && (
                        <div className="text-xs text-muted-foreground mt-0.5 line-clamp-1">
                          {(doc as DocumentSearchResult).snippet}
                        </div>
                      )}
                    </td>
                    <td className="text-muted-foreground whitespace-nowrap">
                      {PREVIEW_KIND_LABEL[previewKindForMime(doc.current_version_mime_type ?? '')]}
                    </td>
                    <td className="text-muted-foreground">{doc.doc_type}</td>
                    <td>
                      <Badge dot variant={STATUS_VARIANT[doc.status]}>
                        {doc.status}
                      </Badge>
                    </td>
                    <td>
                      <div className="flex flex-wrap gap-1">
                        {doc.tags.map((tag) => (
                          <span key={tag} className="tag-chip">
                            {tag}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="text-muted-foreground whitespace-nowrap">{formatDate(doc.updated_at)}</td>
                    {hasLinked && (
                      <td className="text-right whitespace-nowrap">
                        {doc.link && (
                          <Button size="sm" variant="outline" onClick={() => setUnlinking(doc)}>
                            <X className="w-3.5 h-3.5" /> Remove from this folder
                          </Button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
        </Card>
      </div>

      {currentFolderId && (
        <AccessDialog
          kind="folder"
          id={currentFolderId}
          name={currentFolder?.name ?? folderAccess?.name}
          open={accessOpen}
          onClose={() => setAccessOpen(false)}
        />
      )}

      <Dialog open={unlinking !== null} onClose={() => setUnlinking(null)} title="Remove from this folder?">
        <p className="text-sm text-foreground">
          “{unlinking?.title}” lives in another place and is only shown here. Removing it takes it out of this{' '}
          {currentFolderId ? 'folder' : 'place'} — the file itself stays where it lives, nothing is deleted.
        </p>
        <p className="mt-2 text-sm text-muted-foreground">
          People who could only see the file because it was shown here will no longer have access to it.
        </p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setUnlinking(null)}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            loading={unlinkDocument.isPending}
            onClick={() => unlinking && unlinkDocument.mutate(unlinking)}
          >
            Remove from this folder
          </Button>
        </div>
      </Dialog>

      <CreateFolderDialog
        open={createFolderOpen}
        onClose={() => setCreateFolderOpen(false)}
        scope={scope}
        parentFolderId={createFolderParent}
      />
    </div>
  )
}
