import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Download, Upload, Archive, Pencil, Share2, Users, Eye, MoreVertical, History, Lock } from 'lucide-react'
import api from '@/lib/api'
import { downloadVersion } from '@/lib/download'
import { useDocument, useDocumentVersions } from '@/hooks/useDocuments'
import { useDocumentLinks, useItemAccess } from '@/hooks/useAccess'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Badge, STATUS_VARIANT } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { DropdownMenu, DropdownMenuItem } from '@/components/ui/DropdownMenu'
import { PageHeader } from '@/components/layout/PageHeader'
import { FileTypeIcon } from '@/components/documents/FileTypeIcon'
import { NewVersionDialog } from '@/components/documents/NewVersionDialog'
import { CheckoutBanner } from '@/components/documents/CheckoutBanner'
import { LegalHoldControl, LegalHoldBadge } from '@/components/documents/LegalHoldControl'
import { OwnerControl } from '@/components/documents/OwnerControl'
import { DocumentSharePanel } from '@/components/documents/DocumentSharePanel'
import { DocumentLinksCard } from '@/components/documents/DocumentLinks'
import { WikiUsageCard } from '@/components/wiki/WikiUsageCard'
import { RestrictedBadge } from '@/components/access/AccessPanel'
import { ProtectedPreview } from '@/components/documents/preview/ProtectedPreview'
import { Alert } from '@/components/ui/Alert'
import { MetadataForm } from '@/components/documents/MetadataForm'
import { ApprovalPanel } from '@/components/documents/ApprovalPanel'
import { SubscribeButton } from '@/components/documents/SubscribeButton'
import { ShareLinkDialog } from '@/components/documents/ShareLinkDialog'
import { PreviewPane } from '@/components/documents/preview/PreviewPane'
import { TextEditorDialog } from '@/components/documents/TextEditorDialog'
import { CollaboraEditor } from '@/components/documents/CollaboraEditor'
import { previewKindForMime } from '@/lib/preview'
import { apiErrorMessage, apiStatus, describeOwnAccess } from '@/lib/access'
import { isAdministrator } from '@/lib/roles'
import { useAuthStore } from '@/store/auth'
import { formatDateTime, fileSize } from '@/lib/utils'
import { toast } from '@/store/toast'

export function DocumentDetailPage() {
  const { documentId } = useParams()
  const queryClient = useQueryClient()
  const [versionDialogOpen, setVersionDialogOpen] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const [textEditorOpen, setTextEditorOpen] = useState(false)
  const [collaboraOpen, setCollaboraOpen] = useState(false)
  const [shareDialogOpen, setShareDialogOpen] = useState(false)
  const [sharePanelOpen, setSharePanelOpen] = useState(false)

  const [archiveOpen, setArchiveOpen] = useState(false)
  const currentUser = useAuthStore((s) => s.user)

  const { data: document, isLoading, error: documentError } = useDocument(documentId)
  const { data: versions = [] } = useDocumentVersions(document ? documentId : undefined)
  // What the viewer may do with this file: decides up front whether download
  // buttons and the original-file preview are offered at all.
  const { data: access, isLoading: accessLoading } = useItemAccess('document', documentId, Boolean(document))
  const { data: links = [] } = useDocumentLinks(documentId, Boolean(document))

  const archiveMutation = useMutation({
    mutationFn: async () => api.delete(`/documents/${documentId}`),
    onSuccess: () => {
      toast('Document archived')
      setArchiveOpen(false)
      queryClient.invalidateQueries({ queryKey: ['document', documentId] })
      queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
    onError: (err) => {
      setArchiveOpen(false)
      toast(apiErrorMessage(err, 'Could not archive — check your permissions.'), 'destructive')
    },
  })

  if (documentError && !document) {
    const forbidden = apiStatus(documentError) === 403
    return (
      <div>
        <PageHeader title="Document not available" parents={[{ label: 'Documents', to: '/documents' }]} />
        {forbidden && isAdministrator(currentUser) && documentId ? (
          <Card className="max-w-3xl">
            <CardContent>
              <Alert variant="info" className="mb-4">
                Administrators can’t open documents. You can still decide who has access to this one.
              </Alert>
              <DocumentSharePanel documentId={documentId} />
            </CardContent>
          </Card>
        ) : (
          <Card className="empty-state">
            {forbidden ? 'You don’t have access to this document.' : 'This document doesn’t exist, or it has been removed.'}{' '}
            <Link to="/documents" className="text-primary underline">
              Back to documents
            </Link>
          </Card>
        )}
      </div>
    )
  }

  if (isLoading || !document) {
    return (
      <div className="text-muted-foreground">
        <PageHeader title="…" documentTitle="Document" parents={[{ label: 'Documents', to: '/documents' }]} />
        Loading…
      </div>
    )
  }

  const latestVersionNumber = versions[0]?.version_number ?? 0
  const currentVersion = versions.find((v) => v.id === document.current_version_id) ?? versions[0]
  const previewKind = currentVersion ? previewKindForMime(currentVersion.mime_type) : 'unsupported'
  const monacoLanguage = previewKind === 'xml' ? 'xml' : previewKind === 'markdown' ? 'markdown' : previewKind === 'text' ? 'plaintext' : null
  const isCollaboraEditable = ['docx', 'xlsx', 'odt', 'ods', 'odp'].includes(previewKind)
  // Until the answer is in, assume downloading is allowed only once we know it is.
  const canDownload = access ? access.my_can_download : !accessLoading
  const canManageAccess = Boolean(access?.can_manage)
  const ownAccess = access ? describeOwnAccess(access.my_role, access.my_can_download) : null
  const noDownloadReason = 'Downloading is not allowed for you. You can read this file in the preview.'

  return (
    <div>
      <PageHeader
        title={document.title}
        parents={[{ label: 'Documents', to: '/documents' }]}
        actions={
          <>
            {monacoLanguage && canDownload && (
              <Button variant="outline" onClick={() => setTextEditorOpen(true)}>
                <Pencil className="w-3.5 h-3.5" /> Edit
              </Button>
            )}
            {isCollaboraEditable && (
              <Button variant="outline" onClick={() => setCollaboraOpen(true)}>
                <Pencil className="w-3.5 h-3.5" /> Edit in Collabora
              </Button>
            )}
            <Button variant="outline" onClick={() => setSharePanelOpen(true)}>
              <Users className="w-3.5 h-3.5" /> {canManageAccess ? 'Manage access' : 'Who has access'}
            </Button>
            {currentVersion && (
              <Button onClick={() => setPreviewOpen(true)}>
                <Eye className="w-3.5 h-3.5" /> Preview
              </Button>
            )}
            <DropdownMenu
              trigger={
                <Button variant="outline" size="icon" aria-label="More actions" title="More actions">
                  <MoreVertical className="w-4 h-4" />
                </Button>
              }
            >
              <SubscribeButton documentId={document.id} asMenuItem />
              <DropdownMenuItem onClick={() => setShareDialogOpen(true)}>
                <Share2 className="w-3.5 h-3.5" /> Public link
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => setVersionDialogOpen(true)}>
                <Upload className="w-3.5 h-3.5" /> New version
              </DropdownMenuItem>
              <LegalHoldControl document={document} />
              {document.status !== 'archived' && (
                <DropdownMenuItem
                  onClick={() => setArchiveOpen(true)}
                  disabled={archiveMutation.isPending}
                  className="text-destructive hover:bg-destructive/10 [&>svg]:text-destructive"
                >
                  <Archive className="w-3.5 h-3.5" /> Archive
                </DropdownMenuItem>
              )}
            </DropdownMenu>
          </>
        }
      />

      <Card className="mb-4">
        <CardContent className="flex items-start gap-3">
          <FileTypeIcon mimeType={currentVersion?.mime_type ?? null} />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-x-3 gap-y-1 min-h-7 flex-wrap">
              <Badge dot variant={STATUS_VARIANT[document.status]}>
                {document.status}
              </Badge>
              <Badge variant="default">{document.doc_type}</Badge>
              {currentVersion && (
                <span className="text-xs text-muted-foreground">
                  v{currentVersion.version_number} · {fileSize(currentVersion.size_bytes)}
                </span>
              )}
              {document.restricted && <RestrictedBadge kind="document" label />}
              <LegalHoldBadge document={document} />
            </div>
            <div className="mt-2">
              <OwnerControl document={document} />
            </div>
            {ownAccess && (
              <p className="mt-2 text-xs text-muted-foreground flex items-center gap-1.5" data-testid="doc-own-access">
                {!canDownload && <Lock className="w-3 h-3 shrink-0" aria-hidden />}
                {ownAccess}
                {!canDownload && ' — you can read it in the preview, shown with your name on it.'}
              </p>
            )}
            {document.tags.length > 0 && (
              <div className="flex flex-wrap gap-1.5 mt-2.5">
                {document.tags.map((tag) => (
                  <span key={tag} className="tag-chip">
                    {tag}
                  </span>
                ))}
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      <CheckoutBanner documentId={document.id} />

      <MetadataForm document={document} />

      <ApprovalPanel document={document} />

      <DocumentLinksCard documentId={document.id} documentTitle={document.title} canManage={access?.my_role === 'manager'} />

      <WikiUsageCard documentId={document.id} />

      <Card>
        <CardHeader>
          <CardTitle>
            <History className="w-4 h-4 text-muted-foreground" aria-hidden /> Version history
          </CardTitle>
          {!canDownload && !accessLoading && (
            <span className="text-xs font-normal text-muted-foreground" data-testid="no-download-note">
              {noDownloadReason}
            </span>
          )}
        </CardHeader>
        <div className="table-responsive">
          <table className="data-table [&_thead_th]:!rounded-none">
            <thead>
              <tr>
                <th>Version</th>
                <th>By</th>
                <th>Size</th>
                <th>Note</th>
                <th>Date</th>
                <th className="text-right">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {versions.map((v) => (
                <tr key={v.id}>
                  <td className="font-semibold text-heading whitespace-nowrap">
                    v{v.version_number}
                    {v.id === currentVersion?.id && <span className="tag-chip tag-chip--accent ml-2">current</span>}
                  </td>
                  <td className="text-muted-foreground">{v.created_by}</td>
                  <td className="text-muted-foreground whitespace-nowrap">{fileSize(v.size_bytes)}</td>
                  <td className="text-muted-foreground">{v.changelog_note || '—'}</td>
                  <td className="text-muted-foreground whitespace-nowrap">{formatDateTime(v.created_at)}</td>
                  <td className="text-right whitespace-nowrap">
                    {accessLoading ? null : canDownload ? (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={async () => {
                          const done = await downloadVersion(document.id, v.id, v.filename || `${document.title}-v${v.version_number}`)
                          // The right may have been taken away since the page loaded.
                          if (!done) queryClient.invalidateQueries({ queryKey: ['access', 'document', document.id] })
                        }}
                      >
                        <Download className="w-3.5 h-3.5" /> Download
                      </Button>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground" title={noDownloadReason}>
                        <Lock className="w-3 h-3" aria-hidden /> View only
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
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
          {accessLoading ? (
            <div className="empty-state">Loading preview…</div>
          ) : canDownload ? (
            <PreviewPane documentId={document.id} versionId={currentVersion.id} mimeType={currentVersion.mime_type} />
          ) : (
            <ProtectedPreview documentId={document.id} versionId={currentVersion.id} />
          )}
        </Dialog>
      )}

      <Dialog
        open={sharePanelOpen}
        onClose={() => setSharePanelOpen(false)}
        title={`Who has access to “${document.title}”`}
        className="max-w-2xl"
      >
        {sharePanelOpen && <DocumentSharePanel documentId={document.id} />}
        <p className="mt-4 pt-3 border-t border-border text-xs text-muted-foreground">
          For people outside the company, use “Public link” in the ⋮ menu instead.
        </p>
      </Dialog>

      <Dialog open={archiveOpen} onClose={() => setArchiveOpen(false)} title="Archive this document?">
        <p className="text-sm text-foreground">
          “{document.title}” will be taken out of its folder and moved to the recycle bin, where it can be restored for a
          while.
        </p>
        {links.length > 0 && (
          <Alert variant="warning" className="mt-3">
            This file is also shown in {links.length === 1 ? 'another place' : `${links.length} other places`} —{' '}
            {links.map((l) => l.place).join('; ')}. It will disappear from {links.length === 1 ? 'there' : 'those'} too,
            because it is one file, not copies.
          </Alert>
        )}
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setArchiveOpen(false)}>
            Cancel
          </Button>
          <Button variant="destructive" onClick={() => archiveMutation.mutate()} loading={archiveMutation.isPending}>
            Archive
          </Button>
        </div>
      </Dialog>
    </div>
  )
}
