import { useEffect, useMemo, useState } from 'react'
import { BookOpen, FileText } from 'lucide-react'
import { Dialog } from '@/components/ui/Dialog'
import { Input } from '@/components/ui/Input'
import { useDocuments } from '@/hooks/useDocuments'
import { useAllWikiPages, useWikiSpaces } from '@/hooks/useWiki'
import { findSpace, scopeOfPage, spaceLabel } from '@/lib/wiki'

export interface LinkTarget {
  title: string
  href: string
}

/** Search-and-pick for something to link to from a wiki page: another
 * wiki page (any space the user can read) or a Nexus document. */
export function LinkPickerDialog({
  mode,
  onClose,
  onPick,
}: {
  mode: 'page' | 'document' | null
  onClose: () => void
  onPick: (target: LinkTarget) => void
}) {
  const [query, setQuery] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')

  useEffect(() => {
    if (mode === null) setQuery('')
  }, [mode])
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query.trim()), 250)
    return () => clearTimeout(timer)
  }, [query])

  const { data: spaces = [] } = useWikiSpaces()
  const { data: pages = [], isLoading: pagesLoading } = useAllWikiPages(mode === 'page')
  const { data: documents = [], isLoading: documentsLoading } = useDocuments(
    mode === 'document' && debouncedQuery ? { q: debouncedQuery } : {},
  )

  const pageResults = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return pages
      .filter((p) => !needle || p.title.toLowerCase().includes(needle))
      .sort((a, b) => a.title.localeCompare(b.title))
      .slice(0, 50)
  }, [pages, query])

  const isLoading = mode === 'page' ? pagesLoading : documentsLoading
  const results: (LinkTarget & { id: string; hint: string })[] =
    mode === 'page'
      ? pageResults.map((p) => {
          const space = findSpace(spaces, scopeOfPage(p))
          return { id: p.id, title: p.title, href: `/wiki/${p.id}`, hint: space ? spaceLabel(space) : '' }
        })
      : documents.slice(0, 50).map((d) => ({ id: d.id, title: d.title, href: `/documents/${d.id}`, hint: d.doc_type }))

  const Icon = mode === 'page' ? BookOpen : FileText

  return (
    <Dialog open={mode !== null} onClose={onClose} title={mode === 'page' ? 'Link to a wiki page' : 'Link to a document'}>
      <Input
        autoFocus
        placeholder={mode === 'page' ? 'Filter pages by title…' : 'Search documents by title…'}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      <div className="mt-3 max-h-80 overflow-y-auto border border-border rounded-md">
        {isLoading ? (
          <p className="p-4 text-sm text-muted-foreground">Loading…</p>
        ) : results.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground">
            {mode === 'page' ? 'No pages match.' : 'No documents match.'}
          </p>
        ) : (
          <ul>
            {results.map((result) => (
              <li key={result.id}>
                <button
                  type="button"
                  onClick={() => onPick({ title: result.title, href: result.href })}
                  className="w-full text-left px-3 py-2 flex items-center gap-2.5 hover:bg-accent border-b border-border last:border-b-0"
                >
                  <Icon className="w-4 h-4 text-muted-foreground shrink-0" />
                  <span className="flex-1 min-w-0">
                    <span className="block text-sm truncate">{result.title}</span>
                    {result.hint && <span className="block text-xs text-muted-foreground truncate">{result.hint}</span>}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Dialog>
  )
}
