import { Link } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'
import { useFolder, useFolderBreadcrumb } from '@/hooks/useFolders'
import { useSharedWithMe } from '@/hooks/useAccess'
import { hasUnitGrant, scopeOfItem } from '@/lib/access'
import { useAuthStore } from '@/store/auth'

/** True when the trail to a folder does not start at a unit the person can
 * browse: the server left out the parents they can't see, or the folder sits
 * at the top of a unit they hold no role in and was given to them directly. */
export function useIsSharedTrail(firstFolderId: string | undefined) {
  const user = useAuthStore((s) => s.user)
  const { data: first } = useFolder(firstFolderId)
  const topLevel = first ? first.parent_folder_id === null : true
  const unitMember = first ? hasUnitGrant(user, scopeOfItem(first)) : true
  const { data: shared = [] } = useSharedWithMe(Boolean(first) && topLevel && !unitMember)
  if (!first) return false
  if (!topLevel) return true
  return !unitMember && shared.some((item) => item.kind === 'folder' && item.id === first.id)
}

export function Breadcrumb({ folderId, onNavigate }: { folderId: string | null; onNavigate: (folderId: string | null) => void }) {
  const { data: trail = [] } = useFolderBreadcrumb(folderId)
  const shared = useIsSharedTrail(folderId ? trail[0]?.id : undefined)

  return (
    <div className="flex items-center gap-1 text-sm text-muted-foreground mb-3 flex-wrap">
      {shared ? (
        <Link to="/shared" className="hover:text-heading hover:underline" data-testid="shared-crumb">
          Shared with me
        </Link>
      ) : (
        <button onClick={() => onNavigate(null)} className="hover:text-heading hover:underline">
          All documents
        </button>
      )}
      {trail.map((entry) => (
        <span key={entry.id} className="flex items-center gap-1">
          <ChevronRight className="w-3.5 h-3.5" />
          <button
            onClick={() => onNavigate(entry.id)}
            className="hover:text-heading hover:underline"
          >
            {entry.name}
          </button>
        </span>
      ))}
    </div>
  )
}
