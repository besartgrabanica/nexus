/** Files above this size are not hashed in the browser (it would hold the
 * whole file in memory); they are uploaded without the duplicate check. */
export const MAX_HASH_BYTES = 200 * 1024 * 1024

/** SHA-256 of a file as lowercase hex, or null when it can't or shouldn't be
 * computed here (file too large, or no Web Crypto — e.g. a plain-http page). */
export async function sha256Hex(file: File): Promise<string | null> {
  if (file.size > MAX_HASH_BYTES) return null
  if (typeof crypto === 'undefined' || !crypto.subtle) return null
  try {
    const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
    return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('')
  } catch {
    return null
  }
}
