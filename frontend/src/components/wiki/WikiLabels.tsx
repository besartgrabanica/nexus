import { useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Tag, X } from 'lucide-react'
import api from '@/lib/api'
import { useWikiLabels } from '@/hooks/useWiki'
import { apiErrorDetail, spacePath } from '@/lib/wiki'
import { cn } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { ScopeRef, WikiPage } from '@/types'

const MAX_LABELS = 20
const MAX_LABEL_LENGTH = 50

export function labelPath(scope: ScopeRef, label: string) {
  return `${spacePath(scope)}?label=${encodeURIComponent(label)}`
}

/** A label as a small link to the pages that carry it. */
export function LabelChip({ label, scope, className }: { label: string; scope: ScopeRef; className?: string }) {
  return (
    <Link to={labelPath(scope, label)} className={cn('tag-chip tag-chip--accent hover:bg-primary-light', className)} title={`Pages labelled “${label}”`}>
      {label}
    </Link>
  )
}

/** The page's labels. People who can edit the page add and remove them;
 * labels are not part of the page's history. */
export function WikiLabels({ page, scope, canEdit }: { page: WikiPage; scope: ScopeRef; canEdit: boolean }) {
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [text, setText] = useState('')
  const [highlight, setHighlight] = useState(-1)
  const inputRef = useRef<HTMLInputElement>(null)
  const { data: known = [] } = useWikiLabels(scope, adding)

  const mutation = useMutation({
    mutationFn: async (labels: string[]) => (await api.put<WikiPage>(`/wiki/pages/${page.id}/labels`, { labels })).data,
    onSuccess: (updated) => {
      queryClient.setQueryData(['wiki', 'page', page.id], updated)
      queryClient.invalidateQueries({ queryKey: ['wiki', 'labels'] })
      queryClient.invalidateQueries({ queryKey: ['wiki', 'pages'] })
    },
    onError: (err) =>
      toast(
        apiErrorDetail(err, `Could not change the labels. A label can be up to ${MAX_LABEL_LENGTH} characters, and a page can have ${MAX_LABELS}.`),
        'destructive',
      ),
  })

  const typed = text.trim().toLowerCase()
  const suggestions = useMemo(
    () =>
      known
        .filter((k) => !page.labels.includes(k.label) && (!typed || k.label.includes(typed)))
        .sort((a, b) => Number(b.label.startsWith(typed)) - Number(a.label.startsWith(typed)) || b.page_count - a.page_count)
        .slice(0, 8),
    [known, page.labels, typed],
  )

  function add(label: string) {
    const clean = label.trim().toLowerCase()
    if (!clean) return
    if (page.labels.includes(clean)) {
      setText('')
      return
    }
    if (clean.length > MAX_LABEL_LENGTH) {
      toast(`A label can be up to ${MAX_LABEL_LENGTH} characters.`, 'destructive')
      return
    }
    if (page.labels.length >= MAX_LABELS) {
      toast(`A page can have up to ${MAX_LABELS} labels.`, 'destructive')
      return
    }
    mutation.mutate([...page.labels, clean])
    setText('')
    setHighlight(-1)
    inputRef.current?.focus()
  }

  function close() {
    setAdding(false)
    setText('')
    setHighlight(-1)
  }

  if (!canEdit && page.labels.length === 0) return null

  return (
    <div className="flex items-center gap-1.5 flex-wrap" data-testid="wiki-labels">
      <Tag className="w-3.5 h-3.5 text-muted-foreground shrink-0" aria-hidden />
      <span className="sr-only">Labels:</span>
      {page.labels.map((label) => (
        <span key={label} className="inline-flex items-center">
          <LabelChip label={label} scope={scope} className={cn(canEdit && 'rounded-r-none border-r-0 pr-1.5')} />
          {canEdit && (
            <button
              type="button"
              onClick={() => mutation.mutate(page.labels.filter((l) => l !== label))}
              disabled={mutation.isPending}
              className="tag-chip tag-chip--accent rounded-l-none !px-1 hover:bg-primary-light disabled:opacity-50"
              aria-label={`Remove label ${label}`}
              title="Remove this label"
            >
              <X className="w-3 h-3 inline-block align-[-2px]" />
            </button>
          )}
        </span>
      ))}
      {!canEdit ? null : !adding ? (
        <button
          type="button"
          onClick={() => setAdding(true)}
          className="tag-chip border-dashed hover:text-heading hover:border-primary inline-flex items-center gap-1"
        >
          <Plus className="w-3 h-3" /> Add label
        </button>
      ) : (
        <span className="relative">
          <input
            ref={inputRef}
            autoFocus
            value={text}
            onChange={(e) => {
              setText(e.target.value)
              setHighlight(-1)
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ',') {
                e.preventDefault()
                add(highlight >= 0 && suggestions[highlight] ? suggestions[highlight].label : text)
              } else if (e.key === 'Escape') close()
              else if (e.key === 'ArrowDown') {
                e.preventDefault()
                setHighlight((h) => Math.min(h + 1, suggestions.length - 1))
              } else if (e.key === 'ArrowUp') {
                e.preventDefault()
                setHighlight((h) => Math.max(h - 1, -1))
              }
            }}
            onBlur={() => setTimeout(close, 150)}
            maxLength={MAX_LABEL_LENGTH}
            placeholder="Type a label, press Enter"
            aria-label="New label"
            className="form-control !h-[22px] !w-48 !py-0 !px-2 !text-xs !rounded-full"
          />
          {suggestions.length > 0 && (
            <ul
              className="absolute left-0 top-full z-20 mt-1 w-56 rounded-lg border border-border bg-card shadow-menu p-1"
              data-testid="label-suggestions"
            >
              {suggestions.map((s, i) => (
                <li key={s.label}>
                  <button
                    type="button"
                    // mousedown, so the input's blur doesn't close the list first
                    onMouseDown={(e) => {
                      e.preventDefault()
                      add(s.label)
                    }}
                    className={cn(
                      'w-full flex items-center justify-between gap-2 rounded-md px-2 py-1 text-left text-xs text-foreground hover:bg-muted',
                      i === highlight && 'bg-muted',
                    )}
                  >
                    <span className="truncate">{s.label}</span>
                    <span className="text-muted-foreground shrink-0">
                      {s.page_count} page{s.page_count === 1 ? '' : 's'}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </span>
      )}
    </div>
  )
}
