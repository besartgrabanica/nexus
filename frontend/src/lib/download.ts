import api from '@/lib/api'
import { DOWNLOAD_NOT_ALLOWED_TEXT, isDownloadNotAllowed } from '@/lib/access'
import { toast } from '@/store/toast'

/** Downloads work through the authenticated axios client (not a plain <a
 * href>) because the backend's download route requires a Bearer token —
 * a bare anchor navigation sends no Authorization header and would 401.
 *
 * Never rejects: a refusal (the server's 403 `download_not_allowed` for
 * people who may read but not take a copy) or any other failure is explained
 * in a toast. Resolves to whether the file was handed to the browser. */
export async function downloadVersion(documentId: string, versionId: string, fallbackFilename: string): Promise<boolean> {
  let response
  try {
    response = await api.get(`/documents/${documentId}/versions/${versionId}/download`, {
      responseType: 'blob',
    })
  } catch (error) {
    toast(
      (await isDownloadNotAllowed(error)) ? DOWNLOAD_NOT_ALLOWED_TEXT : 'Could not download the file — please try again.',
      'destructive',
    )
    return false
  }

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
  return true
}
