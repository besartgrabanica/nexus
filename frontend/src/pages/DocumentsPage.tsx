import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Search } from 'lucide-react'
import api from '@/lib/api'
import { useDocuments, useDocumentSearch } from '@/hooks/useDocuments'
import { useAllFoldersInScope } from '@/hooks/useFolders'
import { Button } from '@/components/ui/Button'
import { Input, Select } from '@/components/ui/Input'
import { Badge, STATUS_VARIANT } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'
import { UploadDialog } from '@/components/documents/UploadDialog'
import { CreateFolderDialog } from '@/components/documents/CreateFolderDialog'
import { FolderTree } from '@/components/documents/FolderTree'
import { Breadcrumb } from '@/components/documents/Breadcrumb'
import { SubscribeButton } from '@/components/documents/SubscribeButton'
import { useDepartments, useProjects } from '@/hooks/useOrg'
import { formatDate } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { DocumentSearchResult, ScopeRef } from '@/types'

const DOCUMENT_DND_TYPE = 'application/x-nexus-document'

export function DocumentsPage() {
  const queryClient = useQueryClient()
  const [q, setQ] = useState('')
  const [docType, setDocType] = useState('')
  const [uploadOpen, setUploadOpen] = useState(false)
  const [createFolderOpen, setCreateFolderOpen] = useState(false)
  const [createFolderParent, setCreateFolderParent] = useState<string | null>(null)

  const [scope, setScope] = useState<ScopeRef | null>(null)
  const [currentFolderId, setCurrentFolderId] = useState<string | null>(null)

  // Debounced so full-text search (a separate endpoint that searches document
  // *content*, not just titles) doesn't fire on every keystroke.
  const [debouncedQ, setDebouncedQ] = useState('')
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQ(q), 300)
    return () => clearTimeout(timer)
  }, [q])
  const isSearchMode = debouncedQ.trim().length > 0

  const { data: departments = [] } = useDepartments()
  const { data: projects = [] } = useProjects()
  const { data: folders = [] } = useAllFoldersInScope(scope)

  const scopeFilterParams = scope ? { [`${scope.type}_id`]: scope.id } : {}
  const folderFilterParams = scope ? (currentFolderId ? { folder_id: currentFolderId } : { root_only: true }) : {}

  const { data: browsedDocuments = [], isLoading: isBrowseLoading } = useDocuments({
    doc_type: docType || undefined,
    ...scopeFilterParams,
    ...folderFilterParams,
  })
  const { data: searchResults = [], isLoading: isSearchLoading } = useDocumentSearch(debouncedQ)

  const documents = isSearchMode ? searchResults : browsedDocuments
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

  const moveFolder = useMutation({
    mutationFn: async ({ folderId, newParentId }: { folderId: string; newParentId: string | null }) =>
      api.patch(`/folders/${folderId}`, newParentId ? { parent_folder_id: newParentId } : { move_to_root: true }),
    onSuccess: () => {
      toast('Folder moved')
      queryClient.invalidateQueries({ queryKey: ['folders-all'] })
    },
    onError: () => toast('Could not move folder', 'destructive'),
  })

  function handleScopeChange(newScope: ScopeRef | null) {
    setScope(newScope)
    setCurrentFolderId(null)
  }

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">Documents</h1>
        <Button onClick={() => setUploadOpen(true)}>
          <Plus className="w-4 h-4" /> Upload
        </Button>
      </div>

      <div className="flex gap-6">
        <div className="w-60 shrink-0">
          <div className="text-xs font-medium text-muted-foreground mb-1.5">Browse by</div>
          <Select
            value={scope ? `${scope.type}:${scope.id}` : ''}
            onChange={(e) => {
              if (!e.target.value) return handleScopeChange(null)
              const [type, id] = e.target.value.split(':') as [ScopeRef['type'], string]
              handleScopeChange({ type, id })
            }}
            className="mb-3"
          >
            <option value="">All documents (no folders)</option>
            <optgroup label="Departments">
              {departments.map((d) => (
                <option key={d.id} value={`department:${d.id}`}>
                  {d.name}
                </option>
              ))}
            </optgroup>
            <optgroup label="Projects">
              {projects.map((p) => (
                <option key={p.id} value={`project:${p.id}`}>
                  {p.name}
                </option>
              ))}
            </optgroup>
          </Select>

          {scope && (
            <FolderTree
              folders={folders}
              selectedFolderId={currentFolderId}
              onSelect={setCurrentFolderId}
              onMoveDocument={(documentId, folderId) => moveDocument.mutate({ documentId, folderId })}
              onMoveFolder={(folderId, newParentId) => moveFolder.mutate({ folderId, newParentId })}
              onCreateFolder={(parentFolderId) => {
                setCreateFolderParent(parentFolderId)
                setCreateFolderOpen(true)
              }}
            />
          )}
        </div>

        <div className="flex-1 min-w-0">
          {scope && (
            <div className="flex items-center justify-between mb-1">
              <Breadcrumb folderId={currentFolderId} onNavigate={setCurrentFolderId} />
              {currentFolderId && <SubscribeButton folderId={currentFolderId} />}
            </div>
          )}

          <div className="flex gap-2 mb-4">
            <div className="relative flex-1">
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
              if (scope && e.dataTransfer.types.includes(DOCUMENT_DND_TYPE)) e.preventDefault()
            }}
            onDrop={(e) => {
              const docId = e.dataTransfer.getData(DOCUMENT_DND_TYPE)
              if (docId) moveDocument.mutate({ documentId: docId, folderId: currentFolderId })
            }}
          >
            {isLoading ? (
              <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
            ) : documents.length === 0 ? (
              <div className="p-8 text-center text-sm text-muted-foreground">No documents found.</div>
            ) : (
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted-foreground border-b border-border">
                  <tr>
                    <th className="px-5 py-3 font-medium">Title</th>
                    <th className="px-5 py-3 font-medium">Type</th>
                    <th className="px-5 py-3 font-medium">Status</th>
                    <th className="px-5 py-3 font-medium">Tags</th>
                    <th className="px-5 py-3 font-medium">Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {documents.map((doc) => (
                    <tr
                      key={doc.id}
                      draggable={Boolean(scope)}
                      onDragStart={(e) => e.dataTransfer.setData(DOCUMENT_DND_TYPE, doc.id)}
                      className="border-b border-border last:border-0 hover:bg-accent/50 cursor-grab active:cursor-grabbing"
                    >
                      <td className="px-5 py-3">
                        <Link to={`/documents/${doc.id}`} className="font-medium hover:text-primary">
                          {doc.title}
                        </Link>
                        {isSearchMode && (doc as DocumentSearchResult).snippet && (
                          <div className="text-xs text-muted-foreground mt-0.5 line-clamp-1">
                            {(doc as DocumentSearchResult).snippet}
                          </div>
                        )}
                      </td>
                      <td className="px-5 py-3 text-muted-foreground">{doc.doc_type}</td>
                      <td className="px-5 py-3">
                        <Badge variant={STATUS_VARIANT[doc.status]}>{doc.status}</Badge>
                      </td>
                      <td className="px-5 py-3 text-muted-foreground">{doc.tags.join(', ')}</td>
                      <td className="px-5 py-3 text-muted-foreground">{formatDate(doc.updated_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </div>
      </div>

      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} defaultScope={scope} defaultFolderId={currentFolderId} />
      {scope && (
        <CreateFolderDialog
          open={createFolderOpen}
          onClose={() => setCreateFolderOpen(false)}
          scope={scope}
          parentFolderId={createFolderParent}
        />
      )}
    </div>
  )
}
