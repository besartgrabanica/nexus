import api from '@/lib/api'

/** Preview content must go through the authenticated axios client, same
 * reasoning as lib/download.ts — a plain <img src>/<iframe src> pointing at
 * the API URL carries no Authorization header and would 401. */
export async function fetchVersionText(documentId: string, versionId: string): Promise<string> {
  const res = await api.get(`/documents/${documentId}/versions/${versionId}/content`, { responseType: 'text' })
  return res.data
}

export async function fetchVersionArrayBuffer(documentId: string, versionId: string): Promise<ArrayBuffer> {
  const res = await api.get(`/documents/${documentId}/versions/${versionId}/content`, { responseType: 'arraybuffer' })
  return res.data
}

export async function fetchVersionBlob(documentId: string, versionId: string): Promise<Blob> {
  const res = await api.get(`/documents/${documentId}/versions/${versionId}/content`, { responseType: 'blob' })
  return res.data
}

/** Already-extracted plain text (populated by the backend's text-extraction
 * pipeline), not the raw file bytes — needed for formats like ODF where the
 * raw file is a zip archive, not renderable as text directly. */
export async function fetchVersionExtractedText(documentId: string, versionId: string): Promise<string | null> {
  const res = await api.get(`/documents/${documentId}/versions/${versionId}/text`)
  return res.data.content_text
}

/** Public share-link variants — hit /api/share/{token}/content instead of the
 * authenticated document endpoint. No Authorization header is required (the
 * token in the URL path is the credential), but the shared axios client
 * attaches one anyway if the viewer happens to also be logged in — harmless,
 * the backend's public_share router never inspects it. */
export async function fetchShareArrayBuffer(token: string, password?: string): Promise<ArrayBuffer> {
  const res = await api.get(`/share/${token}/content`, { responseType: 'arraybuffer', params: password ? { password } : {} })
  return res.data
}

export async function fetchShareBlob(token: string, password?: string): Promise<Blob> {
  const res = await api.get(`/share/${token}/content`, { responseType: 'blob', params: password ? { password } : {} })
  return res.data
}

export async function fetchShareText(token: string, password?: string): Promise<string> {
  const res = await api.get(`/share/${token}/content`, { responseType: 'text', params: password ? { password } : {} })
  return res.data
}

// Shared between MarkdownPreview.tsx (authenticated) and SharedDocumentPage.tsx
// (public share link) so rendered markdown looks the same in both places.
export const MARKDOWN_CONTENT_CLASSES =
  'text-sm leading-relaxed text-foreground break-words ' +
  '[&_h1]:text-xl [&_h1]:font-bold [&_h1]:text-heading [&_h1]:mt-5 [&_h1]:mb-2 ' +
  '[&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-heading [&_h2]:mt-5 [&_h2]:mb-2 ' +
  '[&_h3]:text-base [&_h3]:font-semibold [&_h3]:text-heading [&_h3]:mt-4 [&_h3]:mb-1.5 ' +
  '[&_h4]:font-semibold [&_h4]:text-heading [&_h4]:mt-3 [&_h4]:mb-1 ' +
  '[&>*:first-child]:mt-0 [&>*:last-child]:mb-0 [&_strong]:text-heading ' +
  '[&_p]:mb-3 [&_ul]:list-disc [&_ul]:pl-5 [&_ul]:mb-3 [&_ol]:list-decimal [&_ol]:pl-5 [&_ol]:mb-3 ' +
  '[&_a]:text-primary [&_a]:underline [&_a]:underline-offset-2 ' +
  '[&_code]:bg-muted [&_code]:text-heading [&_code]:px-1 [&_code]:py-0.5 [&_code]:rounded [&_code]:text-xs ' +
  '[&_pre]:bg-muted [&_pre]:border [&_pre]:border-border [&_pre]:p-3 [&_pre]:rounded-md [&_pre]:overflow-x-auto [&_pre]:mb-3 ' +
  '[&_pre_code]:bg-transparent [&_pre_code]:p-0 ' +
  '[&_blockquote]:border-l-[3px] [&_blockquote]:border-primary [&_blockquote]:bg-muted [&_blockquote]:rounded-r-md ' +
  '[&_blockquote]:px-3 [&_blockquote]:py-2 [&_blockquote]:mb-3 [&_blockquote]:text-muted-foreground [&_blockquote_p:last-child]:mb-0 ' +
  '[&_table]:border-collapse [&_table]:mb-3 [&_th]:border [&_th]:border-border [&_th]:px-3 [&_th]:py-1.5 ' +
  '[&_th]:bg-muted [&_th]:text-left [&_th]:text-xs [&_th]:font-semibold [&_th]:uppercase [&_th]:tracking-[0.04em] [&_th]:text-muted-foreground ' +
  '[&_td]:border [&_td]:border-border [&_td]:px-3 [&_td]:py-1.5'

export type PreviewKind =
  | 'image'
  | 'pdf'
  | 'text'
  | 'markdown'
  | 'xml'
  | 'docx'
  | 'xlsx'
  | 'odt'
  | 'ods'
  | 'odp'
  | 'unsupported'

export function previewKindForMime(mimeType: string): PreviewKind {
  if (mimeType.startsWith('image/')) return 'image'
  if (mimeType === 'application/pdf') return 'pdf'
  if (mimeType === 'text/markdown' || mimeType === 'application/markdown') return 'markdown'
  if (mimeType === 'text/xml' || mimeType === 'application/xml') return 'xml'
  if (mimeType === 'text/plain' || mimeType === 'text/csv') return 'text'
  if (mimeType === 'application/vnd.openxmlformats-officedocument.wordprocessingml.document') return 'docx'
  if (mimeType === 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet') return 'xlsx'
  if (mimeType === 'application/vnd.oasis.opendocument.text') return 'odt'
  if (mimeType === 'application/vnd.oasis.opendocument.spreadsheet') return 'ods'
  if (mimeType === 'application/vnd.oasis.opendocument.presentation') return 'odp'
  return 'unsupported'
}

/** Human-readable label per PreviewKind — used for the document-type-name
 * column and icon tooltips, kept alongside previewKindForMime since both are
 * derived from the same mime-type classification. */
export const PREVIEW_KIND_LABEL: Record<PreviewKind, string> = {
  image: 'Image',
  pdf: 'PDF',
  text: 'Text',
  markdown: 'Markdown',
  xml: 'XML',
  docx: 'Word Document',
  xlsx: 'Excel Spreadsheet',
  odt: 'OpenDocument Text',
  ods: 'OpenDocument Spreadsheet',
  odp: 'OpenDocument Presentation',
  unsupported: 'File',
}
