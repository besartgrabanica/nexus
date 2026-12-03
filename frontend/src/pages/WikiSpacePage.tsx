import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { FileText, LayoutTemplate, Plus, Tag, X } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader, CardTitle } from '@/components/ui/Card'
import { PageHeader } from '@/components/layout/PageHeader'
import { WikiShell, newPagePath } from '@/components/wiki/WikiShell'
import { labelPath } from '@/components/wiki/WikiLabels'
import { useWikiLabels, useWikiPages, useWikiPagesByLabel, useWikiSpaces } from '@/hooks/useWiki'
import { useCanManageTemplates } from '@/hooks/useWikiTemplatesAccess'
import { findSpace, spaceLabel, spacePath, templatesPath } from '@/lib/wiki'
import { cn, formatDateTime } from '@/lib/utils'
import type { ScopeRef, ScopeType } from '@/types'

const SCOPE_TYPES: ScopeType[] = ['department', 'project', 'division']

/** One wiki space: its top-level pages, or — with `?label=` — every page in
 * it that carries a label. */
export function WikiSpacePage() {
  const navigate = useNavigate()
  const { scopeType, scopeId } = useParams<{ scopeType: string; scopeId: string }>()
  const [searchParams] = useSearchParams()
  const label = searchParams.get('label')?.trim().toLowerCase() || null
  const scope: ScopeRef | null =
    scopeId && SCOPE_TYPES.includes(scopeType as ScopeType) ? { type: scopeType as ScopeType, id: scopeId } : null

  const { data: spaces = [], isLoading: spacesLoading } = useWikiSpaces()
  const { data: pages = [], isLoading: pagesLoading } = useWikiPages(scope)
  const { data: labels = [] } = useWikiLabels(scope)
  const { data: labelled = [], isLoading: labelledLoading } = useWikiPagesByLabel(label, scope)
  const canManageTemplates = useCanManageTemplates(scope)
  const space = findSpace(spaces, scope)
  // Not a member of the space, but given some of its pages directly.
  const sharedOnly = !spacesLoading && !space && pages.length > 0

  if (!scope || (!spacesLoading && !pagesLoading && !space && pages.length === 0)) {
    return (
      <div>
        <PageHeader title="Wiki space" parents={[{ label: 'Wiki', to: '/wiki' }]} />
        <Card className="empty-state">
          This wiki space doesn’t exist or you don’t have access to it.{' '}
          <Link to="/wiki" className="text-primary underline">
            Back to all spaces
          </Link>
        </Card>
      </div>
    )
  }

  const title = space ? spaceLabel(space) : sharedOnly ? 'Shared with me' : '…'
  const topLevel = sharedOnly
    ? [...pages].sort((a, b) => a.title.localeCompare(b.title))
    : pages.filter((p) => !p.parent_page_id).sort((a, b) => a.position - b.position)
  const listed = label ? [...labelled].sort((a, b) => a.title.localeCompare(b.title)) : topLevel
  const loading = label ? labelledLoading : pagesLoading

  return (
    <WikiShell scope={scope}>
      <PageHeader
        title={title}
        documentTitle={space ? spaceLabel(space) : undefined}
        parents={[{ label: 'Wiki', to: '/wiki' }]}
        actions={
          <>
            {canManageTemplates && (
              <Button variant="outline" onClick={() => navigate(templatesPath(scope))}>
                <LayoutTemplate className="w-4 h-4" /> Templates
              </Button>
            )}
            {space?.can_edit && (
              <Button onClick={() => navigate(newPagePath(scope))}>
                <Plus className="w-4 h-4" /> New page
              </Button>
            )}
          </>
        }
      />
      <div>
        {labels.length > 0 && (
          <div className="filter-bar !mb-3" data-testid="space-labels">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
              <Tag className="w-3.5 h-3.5" aria-hidden /> Labels
            </span>
            {labels.map((item) => {
              const active = item.label === label
              return (
                <Link
                  key={item.label}
                  to={active ? spacePath(scope) : labelPath(scope, item.label)}
                  aria-current={active ? 'true' : undefined}
                  title={active ? 'Show all pages again' : `${item.page_count} page${item.page_count === 1 ? '' : 's'}`}
                  className={cn('tag-chip tag-chip--accent hover:bg-primary-light', active && 'role-badge--solid !bg-primary !text-white')}
                >
                  {item.label} <span className={cn('font-normal', !active && 'text-muted-foreground')}>{item.page_count}</span>
                </Link>
              )
            })}
          </div>
        )}
        <Card>
          <CardHeader>
            <CardTitle>{label ? `Pages labelled “${label}”` : 'Pages'}</CardTitle>
            {label ? (
              <Link to={spacePath(scope)} className="inline-flex items-center gap-1 text-xs font-normal text-primary hover:underline">
                <X className="w-3 h-3" /> Show all pages
              </Link>
            ) : (
              <span className="text-xs font-normal text-muted-foreground">
                {sharedOnly
                  ? `${pages.length} page${pages.length === 1 ? '' : 's'} you were given here`
                  : `${pages.length} page${pages.length === 1 ? '' : 's'} in this space`}
              </span>
            )}
          </CardHeader>
          {loading ? (
            <div className="empty-state">Loading…</div>
          ) : listed.length === 0 ? (
            <div className="empty-state">
              {label
                ? `No pages here are labelled “${label}”.`
                : space?.can_edit
                  ? 'No pages here yet. Create the first one with “New page”.'
                  : 'No pages here yet. You have read-only access to this space.'}
            </div>
          ) : (
            <ul data-testid="space-pages">
              {listed.map((page) => (
                <li key={page.id} className="border-b border-border last:border-b-0">
                  <Link to={`/wiki/${page.id}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-muted last:rounded-b-xl">
                    <FileText className="w-4 h-4 text-muted-foreground shrink-0" />
                    <span className="flex-1 min-w-0 flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-sm text-heading truncate">{page.title}</span>
                      {page.labels.map((l) => (
                        <span key={l} className={cn('tag-chip', l === label && 'tag-chip--accent')}>
                          {l}
                        </span>
                      ))}
                    </span>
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
