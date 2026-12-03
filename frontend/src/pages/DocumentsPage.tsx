import { PageHeader } from '@/components/layout/PageHeader'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Plus, Search } from 'lucide-react'
import { useDocuments, useDocumentSearch } from '@/hooks/useDocuments'
import { Button } from '@/components/ui/Button'
import { Input, Select } from '@/components/ui/Input'
import { Badge, STATUS_VARIANT } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'
import { UploadDialog } from '@/components/documents/UploadDialog'
import { ScopedDocumentExplorer } from '@/components/documents/ScopedDocumentExplorer'
import { FileTypeIcon } from '@/components/documents/FileTypeIcon'
import { previewKindForMime, PREVIEW_KIND_LABEL } from '@/lib/preview'
import { useDepartments, useProjects } from '@/hooks/useOrg'
import { useFolder } from '@/hooks/useFolders'
import { RestrictedBadge } from '@/components/access/AccessPanel'
import { Alert } from '@/components/ui/Alert'
import { apiStatus, scopeOfItem } from '@/lib/access'
import { isAdministrator } from '@/lib/roles'
import { useAuthStore } from '@/store/auth'
import { formatDate } from '@/lib/utils'
import type { DocumentSearchResult, ScopeRef } from '@/types'

export function DocumentsPage() {
  const [q, setQ] = useState('')
  const [docType, setDocType] = useState('')
  const [uploadOpen, setUploadOpen] = useState(false)

  const [scope, setScope] = useState<ScopeRef | null>(null)
  const [currentFolderId, setCurrentFolderId] = useState<string | null>(null)

  // `/documents?folder=<id>` opens the browser at that folder, in whichever
  // unit it belongs to — the way in from "Shared with me" and from links.
  const [searchParams, setSearchParams] = useSearchParams()
  const linkedFolderId = searchParams.get('folder')
  const { data: linkedFolder, error: linkedFolderError } = useFolder(linkedFolderId)
  const currentUser = useAuthStore((s) => s.user)
  useEffect(() => {
    if (!linkedFolder) return
    const folderScope = scopeOfItem(linkedFolder)
    if (!folderScope) return
    setScope(folderScope)
    setCurrentFolderId(linkedFolder.id)
  }, [linkedFolder])

  function dropFolderParam() {
    if (!linkedFolderId) return
    const next = new URLSearchParams(searchParams)
    next.delete('folder')
    setSearchParams(next, { replace: true })
  }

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

  // Only fetched/used when no scope is selected (ScopedDocumentExplorer does
  // its own scoped fetch once a scope is picked).
  const { data: browsedDocuments = [], isLoading: isBrowseLoading } = useDocuments({
    doc_type: docType || undefined,
  })
  const { data: searchResults = [], isLoading: isSearchLoading } = useDocumentSearch(debouncedQ)

  const documents = isSearchMode ? searchResults : browsedDocuments
  const isLoading = isSearchMode ? isSearchLoading : isBrowseLoading

  function handleScopeChange(newScope: ScopeRef | null) {
    dropFolderParam()
    setScope(newScope)
    setCurrentFolderId(null)
  }

  return (
    <div>
      <PageHeader
        title="Documents"
        actions={
          <Button onClick={() => setUploadOpen(true)}>
            <Plus className="w-4 h-4" /> Upload
          </Button>
        }
      />

      <div className="filter-bar">
        <label htmlFor="documents-browse-by" className="text-xs font-semibold text-muted-foreground">
          Browse by
        </label>
        <Select
          id="documents-browse-by"
          className="w-auto min-w-[16rem] max-w-full"
          value={scope ? `${scope.type}:${scope.id}` : ''}
          onChange={(e) => {
            if (!e.target.value) return handleScopeChange(null)
            const [type, id] = e.target.value.split(':') as [ScopeRef['type'], string]
            handleScopeChange({ type, id })
          }}
        >
          <option value="">All documents (no folders)</option>
          {scope && ![...departments, ...projects].some((u) => u.id === scope.id) && (
            <option value={`${scope.type}:${scope.id}`}>{scope.type === 'division' ? 'A division' : 'Another unit'}</option>
          )}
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
      </div>

      {linkedFolderId && linkedFolderError && (
        <Alert variant="warning" className="mb-4">
          {apiStatus(linkedFolderError) === 403
            ? isAdministrator(currentUser)
              ? 'Administrators can’t open folders, but you can decide who has access to this one. '
              : 'You don’t have access to that folder. '
            : 'That folder doesn’t exist any more. '}
          {apiStatus(linkedFolderError) === 403 && isAdministrator(currentUser) && (
            <Link to={`/access/folder/${linkedFolderId}`} className="text-primary underline">
              Manage access to the folder
            </Link>
          )}
        </Alert>
      )}

      {scope ? (
        <ScopedDocumentExplorer
          scope={scope}
          currentFolderId={currentFolderId}
          onFolderChange={(folderId) => {
            dropFolderParam()
            setCurrentFolderId(folderId)
          }}
        />
      ) : (
        <div>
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

          <Card>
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
                  </tr>
                </thead>
                <tbody>
                  {documents.map((doc) => (
                    <tr key={doc.id}>
                      <td>
                        <FileTypeIcon mimeType={doc.current_version_mime_type} />
                      </td>
                      <td>
                        <Link to={`/documents/${doc.id}`} className="font-semibold text-heading hover:text-primary hover:underline">
                          {doc.title}
                        </Link>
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
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </Card>
        </div>
      )}

      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} defaultScope={scope} defaultFolderId={currentFolderId} />
    </div>
  )
}
