import { useRef, useState } from 'react'
import { useUserSearch } from '@/hooks/useUsers'
import { useTeams } from '@/hooks/useTeams'
import { Textarea } from '@/components/ui/Input'
import { cn } from '@/lib/utils'
import type { MentionTarget } from '@/types'

interface MentionQuery {
  start: number
  query: string
}

/** Plain controlled textarea with @-mention autocomplete (users + teams),
 * built from scratch — no mentions/combobox library exists in this app.
 * The parent owns `value` and the resolved `mentions` list; this component
 * only detects the in-progress @token, renders the dropdown, and splices
 * the chosen display text into `value` on commit. Mention tracking during
 * edits is substring-presence based (pruned in handleChange), not stable
 * token ids — an accepted v1 limitation if two mentions share display text. */
export function MentionTextarea({
  value,
  onChange,
  mentions,
  onMentionsChange,
  placeholder,
  rows = 3,
}: {
  value: string
  onChange: (value: string) => void
  mentions: MentionTarget[]
  onMentionsChange: (mentions: MentionTarget[]) => void
  placeholder?: string
  rows?: number
}) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const [mentionQuery, setMentionQuery] = useState<MentionQuery | null>(null)
  const [highlightIndex, setHighlightIndex] = useState(0)

  const { data: userResults = [] } = useUserSearch(mentionQuery?.query ?? '')
  const { data: teams = [] } = useTeams()

  const teamResults = mentionQuery
    ? teams.filter((t) => t.name.toLowerCase().includes(mentionQuery.query.toLowerCase())).slice(0, 10)
    : []

  const options: MentionTarget[] = mentionQuery
    ? [
        ...userResults.map((u) => ({ type: 'user' as const, id: u.id, label: u.full_name || u.email })),
        ...teamResults.map((t) => ({ type: 'team' as const, id: t.id, label: t.name })),
      ]
    : []

  function detectMentionQuery(text: string, cursor: number): MentionQuery | null {
    const uptoCursor = text.slice(0, cursor)
    const match = uptoCursor.match(/(?:^|\s)@([^\s@]*)$/)
    if (!match) return null
    const leadingWhitespace = match[0].length - match[0].trimStart().length
    return { start: uptoCursor.length - match[0].length + leadingWhitespace, query: match[1] }
  }

  function handleChange(e: React.ChangeEvent<HTMLTextAreaElement>) {
    const newValue = e.target.value
    onChange(newValue)
    onMentionsChange(mentions.filter((m) => newValue.includes(`@${m.label}`)))
    setMentionQuery(detectMentionQuery(newValue, e.target.selectionStart))
    setHighlightIndex(0)
  }

  function commitMention(target: MentionTarget) {
    if (!mentionQuery) return
    const before = value.slice(0, mentionQuery.start)
    const after = value.slice(mentionQuery.start + 1 + mentionQuery.query.length)
    const inserted = `@${target.label} `
    onChange(`${before}${inserted}${after}`)
    onMentionsChange([...mentions.filter((m) => !(m.type === target.type && m.id === target.id)), target])
    setMentionQuery(null)
    const pos = before.length + inserted.length
    requestAnimationFrame(() => {
      textareaRef.current?.focus()
      textareaRef.current?.setSelectionRange(pos, pos)
    })
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (!mentionQuery || options.length === 0) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setHighlightIndex((i) => (i + 1) % options.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setHighlightIndex((i) => (i - 1 + options.length) % options.length)
    } else if (e.key === 'Enter') {
      e.preventDefault()
      commitMention(options[highlightIndex])
    } else if (e.key === 'Escape') {
      setMentionQuery(null)
    }
  }

  return (
    <div className="relative">
      <Textarea
        ref={textareaRef}
        value={value}
        onChange={handleChange}
        onKeyDown={handleKeyDown}
        onBlur={() => setTimeout(() => setMentionQuery(null), 150)}
        placeholder={placeholder}
        rows={rows}
      />
      {mentionQuery && options.length > 0 && (
        <div className="absolute z-30 bottom-full mb-1 w-full max-h-56 overflow-auto rounded-xl border border-border bg-card shadow-menu p-1.5">
          {options.map((opt, i) => (
            <button
              key={`${opt.type}-${opt.id}`}
              type="button"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => commitMention(opt)}
              className={cn('w-full text-left px-2.5 py-1.5 rounded-md text-sm hover:bg-muted', i === highlightIndex && 'bg-muted')}
            >
              <div className="font-medium text-heading">{opt.label}</div>
              <div className="text-xs text-muted-foreground">{opt.type === 'team' ? 'Team' : 'Person'}</div>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
