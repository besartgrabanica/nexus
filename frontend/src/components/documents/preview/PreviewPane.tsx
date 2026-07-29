import { Card } from '@/components/ui/Card'
import { previewKindForMime } from '@/lib/preview'
import { TextPreview } from './TextPreview'
import { MarkdownPreview } from './MarkdownPreview'
import { PdfPreview } from './PdfPreview'
import { DocxPreview } from './DocxPreview'
import { XlsxPreview } from './XlsxPreview'
import { ImagePreview } from './ImagePreview'

export function PreviewPane({ documentId, versionId, mimeType }: { documentId: string; versionId: string; mimeType: string }) {
  const kind = previewKindForMime(mimeType)

  return (
    <Card className="mb-4 overflow-hidden">
      {kind === 'image' && <ImagePreview documentId={documentId} versionId={versionId} />}
      {kind === 'pdf' && <PdfPreview documentId={documentId} versionId={versionId} />}
      {kind === 'markdown' && <MarkdownPreview documentId={documentId} versionId={versionId} />}
      {kind === 'xml' && <TextPreview documentId={documentId} versionId={versionId} language="xml" />}
      {kind === 'text' && <TextPreview documentId={documentId} versionId={versionId} language="plaintext" />}
      {kind === 'docx' && <DocxPreview documentId={documentId} versionId={versionId} />}
      {kind === 'xlsx' && <XlsxPreview documentId={documentId} versionId={versionId} />}
      {kind === 'unsupported' && (
        <div className="p-6 text-sm text-muted-foreground">No preview available for this file type — use Download instead.</div>
      )}
    </Card>
  )
}
