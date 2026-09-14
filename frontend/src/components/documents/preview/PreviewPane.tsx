import { previewKindForMime } from '@/lib/preview'
import { TextPreview } from './TextPreview'
import { MarkdownPreview } from './MarkdownPreview'
import { PdfPreview } from './PdfPreview'
import { DocxPreview } from './DocxPreview'
import { XlsxPreview } from './XlsxPreview'
import { ImagePreview } from './ImagePreview'
import { OdfPreview } from './OdfPreview'

/** Renders the version's content in whatever form fits its type. Deliberately
 * unwrapped (no Card/border) — its only caller renders it inside a Dialog,
 * which already provides the container chrome. */
export function PreviewPane({ documentId, versionId, mimeType }: { documentId: string; versionId: string; mimeType: string }) {
  const kind = previewKindForMime(mimeType)

  return (
    <div className="overflow-hidden">
      {kind === 'image' && <ImagePreview documentId={documentId} versionId={versionId} />}
      {kind === 'pdf' && <PdfPreview documentId={documentId} versionId={versionId} />}
      {kind === 'markdown' && <MarkdownPreview documentId={documentId} versionId={versionId} />}
      {kind === 'xml' && <TextPreview documentId={documentId} versionId={versionId} language="xml" />}
      {kind === 'text' && <TextPreview documentId={documentId} versionId={versionId} language="plaintext" />}
      {kind === 'docx' && <DocxPreview documentId={documentId} versionId={versionId} />}
      {kind === 'xlsx' && <XlsxPreview documentId={documentId} versionId={versionId} />}
      {(kind === 'odt' || kind === 'ods') && <OdfPreview documentId={documentId} versionId={versionId} />}
      {kind === 'odp' && (
        <div className="p-6 text-sm text-muted-foreground">
          No preview available for presentations yet — use Edit in Collabora or Download.
        </div>
      )}
      {kind === 'unsupported' && (
        <div className="p-6 text-sm text-muted-foreground">No preview available for this file type — use Download instead.</div>
      )}
    </div>
  )
}
