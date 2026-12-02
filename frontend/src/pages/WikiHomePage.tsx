import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BookOpen, Briefcase, Building2, Layers, Search } from 'lucide-react'
import { Card } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { useRecentWikiPages, useWikiSearch, useWikiSpaces } from '@/hooks/useWiki'
import { findSpace, scopeOfPage, spaceLabel, spacePath } from '@/lib/wiki'
import { formatDateTime } from '@/lib/utils'
import type { WikiPageNode, WikiSpace } from '@/types'

const GROUPS: { type: WikiSpace['type']; label: string; icon: typeof Building2 }[] = [
  { type: 'department', label: 'Departments', icon: Building2 },
  { type: 'project', label: 'Projects', icon: Briefcase },
  { type: 'division', label: 'Divisions', icon: Layers },
]

function PageRow({ page, spaces, detail }: { page: WikiPageNode; spaces: WikiSpace[]; detail?: string | null }) {
  const space = findSpace(spaces, scopeOfPage(page))
  return (
    <li className="border-b border-border last:border-b-0">
      <Link to={`/wiki/${page.id}`} className="block px-5 py-3 hover:bg-accent/60">
        <div className="flex items-baseline justify-between gap-4">
          <span className="font-medium text-sm truncate">{page.title}</span>
          <span className="text-xs text-muted-foreground shrink-0">{formatDateTime(page.updated_at)}</span>
        </div>
        <div className="text-xs text-muted-foreground truncate">
          {space ? spaceLabel(space) : ''} · {page.updated_by}
        </div>
        {detail && <div className="mt-1 text-xs text-muted-foreground line-clamp-2">{detail}</div>}
      </Link>
    </li>
  )
}

export function WikiHomePage() {
  const [query, setQuery] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query.trim()), 300)
    return () => clearTimeout(timer)
  }, [query])

  const { data: spaces = [], isLoading: spacesLoading } = useWikiSpaces()
  const { data: recent = [] } = useRecentWikiPages(10)
  const { data: results = [], isFetching: searching } = useWikiSearch(debouncedQuery)
  const isSearchMode = debouncedQuery.length > 0

  return (
    <div className="p-6 max-w-6xl">
      <div className="flex items-center justify-between gap-6 mb-6">
        <h1 className="text-xl font-bold flex items-center gap-2">
          <BookOpen className="w-5 h-5 text-primary" /> Wiki
        </h1>
        <div className="relative w-96 max-w-full">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder="Search all wiki pages…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search wiki pages"
          />
        </div>
      </div>

      {isSearchMode ? (
        <Card>
          {searching && results.length === 0 ? (
            <div className="p-8 text-center text-sm text-muted-foreground">Searching…</div>
          ) : results.length === 0 ? (
            <div className="p-8 text-center text-sm text-muted-foreground">No pages match “{debouncedQuery}”.</div>
          ) : (
            <ul>
              {results.map((page) => (
                <PageRow key={page.id} page={page} spaces={spaces} detail={page.snippet} />
              ))}
            </ul>
          )}
        </Card>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
          <div className="lg:col-span-2 space-y-6">
            {spacesLoading ? (
              <Card className="p-8 text-center text-sm text-muted-foreground">Loading…</Card>
            ) : spaces.length === 0 ? (
              <Card className="p-8 text-center text-sm text-muted-foreground">
                You don’t have access to any department or project yet, so there are no wiki spaces to show.
              </Card>
            ) : (
              GROUPS.map((group) => {
                const groupSpaces = spaces.filter((s) => s.type === group.type)
                if (groupSpaces.length === 0) return null
                return (
                  <section key={group.type}>
                    <h2 className="text-xs font-semibold uppercase tracking-widest text-muted-foreground/70 mb-2">
                      {group.label}
                    </h2>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {groupSpaces.map((space) => (
                        <Link key={space.id} to={spacePath(space)}>
                          <Card className="p-4 flex items-center gap-3 hover:border-primary">
                            <span className="w-9 h-9 rounded-lg bg-primary/10 text-primary flex items-center justify-center shrink-0">
                              <group.icon className="w-4 h-4" />
                            </span>
                            <span className="min-w-0">
                              <span className="block font-medium text-sm truncate">{spaceLabel(space)}</span>
                              <span className="block text-xs text-muted-foreground">
                                {space.page_count === 0
                                  ? 'No pages yet'
                                  : `${space.page_count} page${space.page_count === 1 ? '' : 's'}`}
                                {!space.can_edit && ' · read only'}
                              </span>
                            </span>
                          </Card>
                        </Link>
                      ))}
                    </div>
                  </section>
                )
              })
            )}
          </div>

          <section>
            <h2 className="text-xs font-semibold uppercase tracking-widest text-muted-foreground/70 mb-2">
              Recently updated
            </h2>
            <Card>
              {recent.length === 0 ? (
                <div className="p-6 text-center text-sm text-muted-foreground">No pages yet.</div>
              ) : (
                <ul>
                  {recent.map((page) => (
                    <PageRow key={page.id} page={page} spaces={spaces} />
                  ))}
                </ul>
              )}
            </Card>
          </section>
        </div>
      )}
    </div>
  )
}
