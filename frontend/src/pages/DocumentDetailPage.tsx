import { useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Download, Upload, Archive, Pencil, Share2, Users, Eye, MoreVertical } from 'lucide-react'
import api from '@/lib/api'
import { downloadVersion } from '@/lib/download'
import { useDocument, useDocumentVersions } from '@/hooks/useDocuments'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Badge, STATUS_VARIANT } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { DropdownMenu, DropdownMenuItem } from '@/components/ui/DropdownMenu'
import { NewVersionDialog } from '@/components/documents/NewVersionDialog'
import { CheckoutBanner } from '@/components/documents/CheckoutBanner'
import { LegalHoldControl, LegalHoldBadge } from '@/components/documents/LegalHoldControl'
import { OwnerControl } from '@/components/documents/OwnerControl'
import { DocumentSharePanel } from '@/components/documents/DocumentSharePanel'
import { MetadataForm } from '@/components/documents/MetadataForm'
import { ApprovalPanel } from '@/components/documents/ApprovalPanel'
import { SubscribeButton } from '@/components/documents/SubscribeButton'
import { ShareLinkDialog } from '@/components/documents/ShareLinkDialog'
import { PreviewPane } from '@/components/documents/preview/PreviewPane'
import { TextEditorDialog } from '@/components/documents/TextEditorDialog'
import { CollaboraEditor } from '@/components/documents/CollaboraEditor'
import { previewKindForMime } from '@/lib/preview'
import { formatDateTime, fileSize } from '@/lib/utils'
import { toast } from '@/store/toast'

export function DocumentDetailPage() {
  const { documentId } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [versionDialogOpen, setVersionDialogOpen] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const [textEditorOpen, setTextEditorOpen] = useState(false)
  const [collaboraOpen, setCollaboraOpen] = useState(false)
  const [shareDialogOpen, setShareDialogOpen] = useState(false)
  const [sharePanelOpen, setSharePanelOpen] = useState(false)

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
  const currentVersion = versions.find((v) => v.id === document.current_version_id) ?? versions[0]
  const previewKind = currentVersion ? previewKindForMime(currentVersion.mime_type) : 'unsupported'
  const monacoLanguage = previewKind === 'xml' ? 'xml' : previewKind === 'markdown' ? 'markdown' : previewKind === 'text' ? 'plaintext' : null
  const isCollaboraEditable = ['docx', 'xlsx', 'odt', 'ods', 'odp'].includes(previewKind)

  return (
    <div className="p-6 max-w-5xl">
      <button
        onClick={() => navigate('/documents')}
        className="flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground mb-4"
      >
        <ArrowLeft className="w-4 h-4" /> Back to documents
      </button>

      <Card className="mb-4">
        <CardHeader>
          <div className="min-w-0">
            <CardTitle className="text-base truncate">{document.title}</CardTitle>
            <div className="flex items-center gap-2 mt-1 flex-wrap">
              <Badge variant={STATUS_VARIANT[document.status]}>{document.status}</Badge>
              <span className="text-xs text-muted-foreground">{document.doc_type}</span>
              <LegalHoldBadge document={document} />
            </div>
            <div className="mt-1.5">
              <OwnerControl document={document} />
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {currentVersion && (
              <Button size="sm" variant="default" onClick={() => setPreviewOpen(true)}>
                <Eye className="w-3.5 h-3.5" /> Preview
              </Button>
            )}
            {monacoLanguage && (
              <Button size="sm" variant="outline" onClick={() => setTextEditorOpen(true)}>
                <Pencil className="w-3.5 h-3.5" /> Edit
              </Button>
            )}
            {isCollaboraEditable && (
              <Button size="sm" variant="outline" onClick={() => setCollaboraOpen(true)}>
                <Pencil className="w-3.5 h-3.5" /> Edit in Collabora
              </Button>
            )}
            <Button size="sm" variant="outline" onClick={() => setSharePanelOpen(true)}>
              <Users className="w-3.5 h-3.5" /> Share
            </Button>
            <DropdownMenu
              trigger={
                <Button size="sm" variant="outline">
                  <MoreVertical className="w-3.5 h-3.5" />
                </Button>
              }
            >
              <SubscribeButton documentId={document.id} asMenuItem />
              <DropdownMenuItem onClick={() => setShareDialogOpen(true)}>
                <Share2 className="w-3.5 h-3.5" /> Share link
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => setVersionDialogOpen(true)}>
                <Upload className="w-3.5 h-3.5" /> New version
              </DropdownMenuItem>
              <LegalHoldControl document={document} />
              {document.status !== 'archived' && (
                <DropdownMenuItem onClick={() => archiveMutation.mutate()} disabled={archiveMutation.isPending} className="text-destructive">
                  <Archive className="w-3.5 h-3.5" /> Archive
                </DropdownMenuItem>
              )}
            </DropdownMenu>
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

      <CheckoutBanner documentId={document.id} />

      <MetadataForm document={document} />

      <ApprovalPanel document={document} />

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

      {monacoLanguage && currentVersion && (
        <TextEditorDialog
          open={textEditorOpen}
          onClose={() => setTextEditorOpen(false)}
          documentId={document.id}
          versionId={currentVersion.id}
          expectedVersionNumber={latestVersionNumber}
          language={monacoLanguage}
        />
      )}

      {isCollaboraEditable && (
        <CollaboraEditor open={collaboraOpen} onClose={() => setCollaboraOpen(false)} documentId={document.id} />
      )}

      <ShareLinkDialog open={shareDialogOpen} onClose={() => setShareDialogOpen(false)} documentId={document.id} />

      {currentVersion && (
        <Dialog open={previewOpen} onClose={() => setPreviewOpen(false)} title={document.title} className="max-w-4xl">
          <PreviewPane documentId={document.id} versionId={currentVersion.id} mimeType={currentVersion.mime_type} />
        </Dialog>
      )}

      <Dialog open={sharePanelOpen} onClose={() => setSharePanelOpen(false)} title="Share with people" className="max-w-xl">
        <DocumentSharePanel documentId={document.id} />
      </Dialog>
    </div>
  )
}
