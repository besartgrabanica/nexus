import { useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Download, Upload, Archive } from 'lucide-react'
import api from '@/lib/api'
import { downloadVersion } from '@/lib/download'
import { useDocument, useDocumentVersions } from '@/hooks/useDocuments'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Badge, STATUS_VARIANT } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { NewVersionDialog } from '@/components/documents/NewVersionDialog'
import { formatDateTime, fileSize } from '@/lib/utils'
import { toast } from '@/store/toast'

export function DocumentDetailPage() {
  const { documentId } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [versionDialogOpen, setVersionDialogOpen] = useState(false)

  const { data: document, isLoading } = useDocument(documentId)
  const { data: versions = [] } = useDocumentVersions(documentId)

  const archiveMutation = useMutation({
    mutationFn: async () => api.delete(`/documents/${documentId}`),
    onSuccess: () => {
      toast('Document archived')
      queryClient.invalidateQueries({ queryKey: ['document', documentId] })
      queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
    onError: () => toast('Could not archive — check your permissions.', 'destructive'),
  })

  if (isLoading || !document) return <div className="p-6 text-sm text-muted-foreground">Loading…</div>

  const latestVersionNumber = versions[0]?.version_number ?? 0

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <button
        onClick={() => navigate('/documents')}
        className="flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground mb-4"
      >
        <ArrowLeft className="w-4 h-4" /> Back to documents
      </button>

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle className="text-base">{document.title}</CardTitle>
            <div className="flex items-center gap-2 mt-1">
              <Badge variant={STATUS_VARIANT[document.status]}>{document.status}</Badge>
              <span className="text-xs text-muted-foreground">{document.doc_type}</span>
            </div>
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant="outline" onClick={() => setVersionDialogOpen(true)}>
              <Upload className="w-3.5 h-3.5" /> New version
            </Button>
            {document.status !== 'archived' && (
              <Button size="sm" variant="destructive" onClick={() => archiveMutation.mutate()} loading={archiveMutation.isPending}>
                <Archive className="w-3.5 h-3.5" /> Archive
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-1.5">
            {document.tags.map((tag) => (
              <Badge key={tag} variant="muted">
                {tag}
              </Badge>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Version history</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground border-b border-border">
              <tr>
                <th className="px-5 py-3 font-medium">Version</th>
                <th className="px-5 py-3 font-medium">By</th>
                <th className="px-5 py-3 font-medium">Size</th>
                <th className="px-5 py-3 font-medium">Note</th>
                <th className="px-5 py-3 font-medium">Date</th>
                <th className="px-5 py-3 font-medium" />
              </tr>
            </thead>
            <tbody>
              {versions.map((v) => (
                <tr key={v.id} className="border-b border-border last:border-0">
                  <td className="px-5 py-3 font-medium">v{v.version_number}</td>
                  <td className="px-5 py-3 text-muted-foreground">{v.created_by}</td>
                  <td className="px-5 py-3 text-muted-foreground">{fileSize(v.size_bytes)}</td>
                  <td className="px-5 py-3 text-muted-foreground">{v.changelog_note || '—'}</td>
                  <td className="px-5 py-3 text-muted-foreground">{formatDateTime(v.created_at)}</td>
                  <td className="px-5 py-3">
                    <button
                      onClick={() => downloadVersion(document.id, v.id, `${document.title}-v${v.version_number}`)}
                      className="text-primary hover:underline flex items-center gap-1"
                    >
                      <Download className="w-3.5 h-3.5" /> Download
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <NewVersionDialog
        open={versionDialogOpen}
        onClose={() => setVersionDialogOpen(false)}
        documentId={document.id}
        expectedVersionNumber={latestVersionNumber}
      />
    </div>
  )
}
