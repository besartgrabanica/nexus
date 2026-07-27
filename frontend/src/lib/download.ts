import api from '@/lib/api'

/** Downloads work through the authenticated axios client (not a plain <a
 * href>) because the backend's download route requires a Bearer token —
 * a bare anchor navigation sends no Authorization header and would 401. */
export async function downloadVersion(documentId: string, versionId: string, fallbackFilename: string) {
  const response = await api.get(`/documents/${documentId}/versions/${versionId}/download`, {
    responseType: 'blob',
  })

  const disposition: string | undefined = response.headers['content-disposition']
  const match = disposition?.match(/filename="?([^"]+)"?/)
  const filename = match?.[1] ?? fallbackFilename

  const url = URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
