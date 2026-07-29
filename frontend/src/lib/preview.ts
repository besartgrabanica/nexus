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
  'text-sm leading-relaxed ' +
  '[&_h1]:text-xl [&_h1]:font-bold [&_h1]:mt-4 [&_h1]:mb-2 ' +
  '[&_h2]:text-lg [&_h2]:font-semibold [&_h2]:mt-4 [&_h2]:mb-2 ' +
  '[&_h3]:text-base [&_h3]:font-semibold [&_h3]:mt-3 [&_h3]:mb-1.5 ' +
  '[&_p]:mb-3 [&_ul]:list-disc [&_ul]:pl-5 [&_ul]:mb-3 [&_ol]:list-decimal [&_ol]:pl-5 [&_ol]:mb-3 ' +
  '[&_a]:text-primary [&_a]:underline [&_code]:bg-muted [&_code]:px-1 [&_code]:py-0.5 [&_code]:rounded [&_code]:text-xs ' +
  '[&_pre]:bg-muted [&_pre]:p-3 [&_pre]:rounded-md [&_pre]:overflow-x-auto [&_pre]:mb-3 ' +
  '[&_blockquote]:border-l-2 [&_blockquote]:border-border [&_blockquote]:pl-3 [&_blockquote]:text-muted-foreground ' +
  '[&_table]:border-collapse [&_table]:mb-3 [&_th]:border [&_th]:border-border [&_th]:px-2 [&_th]:py-1 ' +
  '[&_td]:border [&_td]:border-border [&_td]:px-2 [&_td]:py-1'

export type PreviewKind = 'image' | 'pdf' | 'text' | 'markdown' | 'xml' | 'docx' | 'xlsx' | 'unsupported'

export function previewKindForMime(mimeType: string): PreviewKind {
  if (mimeType.startsWith('image/')) return 'image'
  if (mimeType === 'application/pdf') return 'pdf'
  if (mimeType === 'text/markdown' || mimeType === 'application/markdown') return 'markdown'
  if (mimeType === 'text/xml' || mimeType === 'application/xml') return 'xml'
  if (mimeType === 'text/plain' || mimeType === 'text/csv') return 'text'
  if (mimeType === 'application/vnd.openxmlformats-officedocument.wordprocessingml.document') return 'docx'
  if (mimeType === 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet') return 'xlsx'
  return 'unsupported'
}
