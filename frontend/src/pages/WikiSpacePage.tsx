import { Link, useNavigate, useParams } from 'react-router-dom'
import { FileText, Plus } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { WikiShell, newPagePath } from '@/components/wiki/WikiShell'
import { useWikiPages, useWikiSpaces } from '@/hooks/useWiki'
import { findSpace, spaceLabel } from '@/lib/wiki'
import { formatDateTime } from '@/lib/utils'
import type { ScopeRef, ScopeType } from '@/types'

const SCOPE_TYPES: ScopeType[] = ['department', 'project', 'division']

export function WikiSpacePage() {
  const navigate = useNavigate()
  const { scopeType, scopeId } = useParams<{ scopeType: string; scopeId: string }>()
  const scope: ScopeRef | null =
    scopeId && SCOPE_TYPES.includes(scopeType as ScopeType) ? { type: scopeType as ScopeType, id: scopeId } : null

  const { data: spaces = [], isLoading: spacesLoading } = useWikiSpaces()
  const { data: pages = [], isLoading: pagesLoading } = useWikiPages(scope)
  const space = findSpace(spaces, scope)

  if (!scope || (!spacesLoading && !space)) {
    return (
      <div className="p-6">
        <Card className="p-8 text-center text-sm text-muted-foreground">
          This wiki space doesn’t exist or you don’t have access to it.{' '}
          <Link to="/wiki" className="text-primary underline">
            Back to all spaces
          </Link>
        </Card>
      </div>
    )
  }

  const topLevel = pages.filter((p) => !p.parent_page_id).sort((a, b) => a.position - b.position)

  return (
    <WikiShell scope={scope}>
      <div className="p-6 max-w-4xl">
        <div className="flex items-center justify-between gap-4 mb-6">
          <div>
            <h1 className="text-xl font-bold">{space ? spaceLabel(space) : '…'}</h1>
            <p className="text-sm text-muted-foreground">
              {pages.length} page{pages.length === 1 ? '' : 's'} in this space
            </p>
          </div>
          {space?.can_edit && (
            <Button onClick={() => navigate(newPagePath(scope))}>
              <Plus className="w-4 h-4" /> New page
            </Button>
          )}
        </div>

        <Card>
          {pagesLoading ? (
            <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
          ) : topLevel.length === 0 ? (
            <div className="p-10 text-center text-sm text-muted-foreground">
              {space?.can_edit
                ? 'No pages here yet. Create the first one with “New page”.'
                : 'No pages here yet. You have read-only access to this space.'}
            </div>
          ) : (
            <ul>
              {topLevel.map((page) => (
                <li key={page.id} className="border-b border-border last:border-b-0">
                  <Link to={`/wiki/${page.id}`} className="flex items-center gap-3 px-5 py-3 hover:bg-accent/60">
                    <FileText className="w-4 h-4 text-muted-foreground shrink-0" />
                    <span className="flex-1 min-w-0 font-medium text-sm truncate">{page.title}</span>
                    <span className="text-xs text-muted-foreground shrink-0">
                      {formatDateTime(page.updated_at)} · {page.updated_by}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </WikiShell>
  )
}
