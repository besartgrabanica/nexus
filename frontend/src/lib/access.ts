import type { AccessKind, Folder, GrantRole, Me, ScopeRef } from '@/types'
import { ROLE_LABEL } from '@/lib/roles'

/** What office staff call each kind of item. */
export const KIND_NOUN: Record<AccessKind, string> = {
  folder: 'folder',
  document: 'file',
  page: 'page',
}

export const KIND_LABEL: Record<AccessKind, string> = {
  folder: 'Folder',
  document: 'File',
  page: 'Wiki page',
}

/** Where an item opens in the app. */
export function itemPath(kind: AccessKind, id: string) {
  if (kind === 'folder') return `/documents?folder=${id}`
  if (kind === 'document') return `/documents/${id}`
  return `/wiki/${id}`
}

/** 'department "HR"' → 'Department "HR"', for the start of a sentence or a table cell. */
export function capitalize(text: string) {
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : text
}

/** "You are Editor here · downloading not allowed". */
export function describeOwnAccess(role: GrantRole | null, canDownload: boolean) {
  if (!role) return null
  return `You are ${ROLE_LABEL[role]} here · ${canDownload ? 'downloading allowed' : 'downloading not allowed'}`
}

export function scopeOfItem(item: Pick<Folder, 'department_id' | 'project_id' | 'division_id'>): ScopeRef | null {
  if (item.division_id) return { type: 'division', id: item.division_id }
  if (item.project_id) return { type: 'project', id: item.project_id }
  if (item.department_id) return { type: 'department', id: item.department_id }
  return null
}

/** Does the person hold a role on the unit itself (as opposed to having been
 * given single folders or pages inside it)? */
export function hasUnitGrant(user: Me | null | undefined, scope: ScopeRef | null) {
  if (!user || !scope) return false
  return user.grants.some(
    (g) => !g.folder_id && !g.wiki_page_id && (g as unknown as Record<string, unknown>)[`${scope.type}_id`] === scope.id,
  )
}

interface ApiErrorLike {
  response?: { status?: number; data?: unknown }
}

/** The server's explanation for a failed request, whichever shape `detail`
 * has: plain text, `{code, message}`, or a validation error list. */
export function apiErrorMessage(error: unknown, fallback: string): string {
  const detail = ((error as ApiErrorLike)?.response?.data as { detail?: unknown } | undefined)?.detail
  if (typeof detail === 'string' && detail) return detail
  if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
    const message = (detail as { message?: unknown }).message
    if (typeof message === 'string' && message) return message
  }
  return fallback
}

export function apiStatus(error: unknown): number | undefined {
  return (error as ApiErrorLike)?.response?.status
}

export const DOWNLOAD_NOT_ALLOWED_TEXT = 'You can read this file here, but downloading it is not allowed for you.'

/** True for the server's 403 `download_not_allowed`. File requests ask for a
 * blob / array buffer / text, so the JSON error body has to be decoded first. */
export async function isDownloadNotAllowed(error: unknown): Promise<boolean> {
  const response = (error as ApiErrorLike)?.response
  if (!response || response.status !== 403) return false
  let data: unknown = response.data
  try {
    if (data instanceof Blob) data = JSON.parse(await data.text())
    else if (data instanceof ArrayBuffer) data = JSON.parse(new TextDecoder().decode(data))
    else if (typeof data === 'string') data = JSON.parse(data)
  } catch {
    return false
  }
  const detail = (data as { detail?: unknown } | null)?.detail
  return Boolean(detail && typeof detail === 'object' && (detail as { code?: unknown }).code === 'download_not_allowed')
}
