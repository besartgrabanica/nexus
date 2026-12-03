import { useWikiSpaces, useWikiTemplates } from '@/hooks/useWiki'
import { findSpace } from '@/lib/wiki'
import { isAdministrator } from '@/lib/roles'
import { useAuthStore } from '@/store/auth'
import type { ScopeRef } from '@/types'

/**
 * May this person manage the page templates of a space? Administrators and
 * the space's Managers may. The server decides for real (`can_manage` on each
 * template); this only decides whether to show the way in, so it also looks at
 * the person's own roles for a space that has no template yet.
 */
export function useCanManageTemplates(scope: ScopeRef | null): boolean {
  const user = useAuthStore((s) => s.user)
  const admin = isAdministrator(user)
  const managerHere = Boolean(
    scope &&
      user?.grants.some(
        (g) =>
          g.role === 'manager' &&
          !g.folder_id &&
          !g.wiki_page_id &&
          (g as unknown as Record<string, unknown>)[`${scope.type}_id`] === scope.id,
      ),
  )
  // Only asked when the roles above don't already answer it (e.g. a Manager
  // through a team) — and not for people who can't write in the space at
  // all, whom the server would only turn away.
  const { data: spaces = [] } = useWikiSpaces()
  const canWriteHere = Boolean(findSpace(spaces, scope)?.can_edit)
  const { data: templates = [] } = useWikiTemplates(scope, Boolean(scope) && !admin && !managerHere && canWriteHere)
  return admin || managerHere || templates.some((t) => t.scope === 'unit' && t.can_manage)
}
