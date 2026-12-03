import { useEffect, useState } from 'react'
import { useUserSearch } from '@/hooks/useUsers'
import { Input } from '@/components/ui/Input'
import type { UserSearchResult } from '@/types'

/** Debounced search-and-pick for an existing user, backed by GET
 * /users/search. Used wherever a caller needs to target a specific person —
 * team membership, direct document sharing — as opposed to GrantsPanel's
 * invite-by-email flow, which is for people who may not have an account yet. */
export function UserPicker({
  onSelect,
  placeholder = 'Search by name or email…',
}: {
  onSelect: (user: UserSearchResult) => void
  placeholder?: string
}) {
  const [q, setQ] = useState('')
  const [debouncedQ, setDebouncedQ] = useState('')
  const [open, setOpen] = useState(false)

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQ(q), 300)
    return () => clearTimeout(timer)
  }, [q])

  const { data: results = [], isLoading } = useUserSearch(debouncedQ)

  return (
    <div className="relative">
      <Input
        placeholder={placeholder}
        value={q}
        onChange={(e) => {
          setQ(e.target.value)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
      />
      {open && debouncedQ.trim().length >= 2 && (
        <div className="absolute z-30 mt-1 w-full max-h-56 overflow-auto rounded-xl border border-border bg-card shadow-menu p-1.5">
          {isLoading ? (
            <div className="px-3 py-2 text-sm text-muted-foreground">Searching…</div>
          ) : results.length === 0 ? (
            <div className="px-3 py-2 text-sm text-muted-foreground">No matches.</div>
          ) : (
            results.map((user) => (
              <button
                key={user.id}
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  onSelect(user)
                  setQ('')
                  setOpen(false)
                }}
                className="w-full text-left px-2.5 py-1.5 rounded-md text-sm hover:bg-muted"
              >
                <div className="font-medium text-heading">{user.full_name}</div>
                <div className="text-xs text-muted-foreground">{user.email}</div>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  )
}
