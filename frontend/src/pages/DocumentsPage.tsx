import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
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
import { formatDate } from '@/lib/utils'
import type { DocumentSearchResult, ScopeRef } from '@/types'

export function DocumentsPage() {
  const [q, setQ] = useState('')
  const [docType, setDocType] = useState('')
  const [uploadOpen, setUploadOpen] = useState(false)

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

  // Only fetched/used when no scope is selected (ScopedDocumentExplorer does
  // its own scoped fetch once a scope is picked).
  const { data: browsedDocuments = [], isLoading: isBrowseLoading } = useDocuments({
    doc_type: docType || undefined,
  })
  const { data: searchResults = [], isLoading: isSearchLoading } = useDocumentSearch(debouncedQ)

  const documents = isSearchMode ? searchResults : browsedDocuments
  const isLoading = isSearchMode ? isSearchLoading : isBrowseLoading

  function handleScopeChange(newScope: ScopeRef | null) {
    setScope(newScope)
    setCurrentFolderId(null)
  }

  return (
    <div className="p-6 max-w-7xl">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">Documents</h1>
        <Button onClick={() => setUploadOpen(true)}>
          <Plus className="w-4 h-4" /> Upload
        </Button>
      </div>

      <div className="mb-4 max-w-xs">
        <div className="text-xs font-medium text-muted-foreground mb-1.5">Browse by</div>
        <Select
          value={scope ? `${scope.type}:${scope.id}` : ''}
          onChange={(e) => {
            if (!e.target.value) return handleScopeChange(null)
            const [type, id] = e.target.value.split(':') as [ScopeRef['type'], string]
            handleScopeChange({ type, id })
          }}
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
      </div>

      {scope ? (
        <ScopedDocumentExplorer scope={scope} currentFolderId={currentFolderId} onFolderChange={setCurrentFolderId} />
      ) : (
        <div>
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

          <Card>
            {isLoading ? (
              <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
            ) : documents.length === 0 ? (
              <div className="p-8 text-center text-sm text-muted-foreground">No documents found.</div>
            ) : (
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted-foreground border-b border-border">
                  <tr>
                    <th className="px-5 py-3 font-medium w-10"></th>
                    <th className="px-5 py-3 font-medium">Title</th>
                    <th className="px-5 py-3 font-medium">Format</th>
                    <th className="px-5 py-3 font-medium">Type</th>
                    <th className="px-5 py-3 font-medium">Status</th>
                    <th className="px-5 py-3 font-medium">Tags</th>
                    <th className="px-5 py-3 font-medium">Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {documents.map((doc) => (
                    <tr key={doc.id} className="border-b border-border last:border-0 hover:bg-accent/50">
                      <td className="px-5 py-3">
                        <FileTypeIcon mimeType={doc.current_version_mime_type} />
                      </td>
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
                      <td className="px-5 py-3 text-muted-foreground">
                        {PREVIEW_KIND_LABEL[previewKindForMime(doc.current_version_mime_type ?? '')]}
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
      )}

      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} defaultScope={scope} defaultFolderId={currentFolderId} />
    </div>
  )
}
