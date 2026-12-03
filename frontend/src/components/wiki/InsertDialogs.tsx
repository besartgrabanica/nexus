import { useEffect, useMemo, useState } from 'react'
import { Folder as FolderIcon } from 'lucide-react'
import { FileTypeIcon } from '@/components/documents/FileTypeIcon'
import { ScopePicker } from '@/components/org/ScopePicker'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { Input, Select } from '@/components/ui/Input'
import { useDocuments, useDocumentVersions } from '@/hooks/useDocuments'
import { useAllFoldersInScope } from '@/hooks/useFolders'
import { scopeParams } from '@/lib/wiki'
import { cn, formatDate } from '@/lib/utils'
import type { Document, Folder, ScopeRef } from '@/types'

function useDebounced(value: string, delay = 250) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return debounced
}

/** Pick a file to show inside the page, and whether the page should follow
 * the file as it changes or stay on the version it has today. */
export function EmbedFileDialog(props: EmbedFileProps & { open: boolean }) {
  // Mounted only while open: nothing is fetched before, and it starts clean each time.
  if (!props.open) return null
  return <EmbedFileBody {...props} />
}

interface EmbedFileProps {
  /** The page's own space — searched first. */
  scope: ScopeRef | null
  onClose: () => void
  onPick: (documentId: string, versionNumber: number | null) => void
}

function EmbedFileBody({ scope, onClose, onPick }: EmbedFileProps) {
  const [query, setQuery] = useState('')
  const [everywhere, setEverywhere] = useState(!scope)
  const [selected, setSelected] = useState<Document | null>(null)
  const [follow, setFollow] = useState(true)
  const debouncedQuery = useDebounced(query.trim())

  const filters = useMemo(
    () => ({ ...(debouncedQuery ? { q: debouncedQuery } : {}), ...(scope && !everywhere ? scopeParams(scope) : {}) }),
    [debouncedQuery, scope, everywhere],
  )
  const { data: documents = [], isLoading } = useDocuments(filters)
  const { data: versions = [], isLoading: versionsLoading } = useDocumentVersions(selected?.id)
  const currentVersion = selected ? versions.find((v) => v.id === selected.current_version_id) : undefined
  const results = documents.filter((d) => d.current_version_id).slice(0, 50)

  return (
    <Dialog open onClose={onClose} title="Show a file in this page" className="max-w-xl">
      <div className="flex gap-2">
        <Input
          autoFocus
          placeholder="Search files by title…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Search files"
          className="flex-1"
        />
        {scope && (
          <Select
            value={everywhere ? 'all' : 'space'}
            onChange={(e) => setEverywhere(e.target.value === 'all')}
            aria-label="Where to look"
            className="w-44"
          >
            <option value="space">In this space</option>
            <option value="all">Everywhere</option>
          </Select>
        )}
      </div>

      <div className="mt-3 max-h-64 overflow-y-auto border border-border rounded-md" data-testid="embed-results">
        {isLoading ? (
          <p className="empty-state">Loading…</p>
        ) : results.length === 0 ? (
          <p className="empty-state">{debouncedQuery ? 'No files match.' : 'There are no files here yet.'}</p>
        ) : (
          <ul>
            {results.map((document) => (
              <li key={document.id}>
                <button
                  type="button"
                  onClick={() => setSelected(document)}
                  aria-pressed={selected?.id === document.id}
                  className={cn(
                    'w-full text-left px-3 py-2 flex items-center gap-2.5 border-b border-border last:border-b-0 hover:bg-muted',
                    selected?.id === document.id && 'bg-primary-light shadow-[inset_2px_0_0_var(--primary)] hover:bg-primary-light',
                  )}
                >
                  <FileTypeIcon mimeType={document.current_version_mime_type} className="w-6 h-6 [&_svg]:w-5 [&_svg]:h-5" />
                  <span className="flex-1 min-w-0">
                    <span className="block text-sm text-foreground truncate">{document.title}</span>
                    <span className="block text-xs text-muted-foreground truncate">
                      {document.doc_type} · changed {formatDate(document.updated_at)}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <fieldset className="mt-4" disabled={!selected}>
        <legend className="form-label">Which version should the page show?</legend>
        <label className={cn('flex items-start gap-2 py-1 text-sm', !selected && 'opacity-60')}>
          <input
            type="radio"
            name="embed-version"
            checked={follow}
            onChange={() => setFollow(true)}
            className="mt-1 accent-[var(--primary)]"
          />
          <span>
            <span className="text-foreground">Always show the latest version</span>
            <span className="block text-xs text-muted-foreground">The page changes whenever a new version of the file is added.</span>
          </span>
        </label>
        <label className={cn('flex items-start gap-2 py-1 text-sm', !selected && 'opacity-60')}>
          <input
            type="radio"
            name="embed-version"
            checked={!follow}
            onChange={() => setFollow(false)}
            className="mt-1 accent-[var(--primary)]"
          />
          <span>
            <span className="text-foreground">
              Keep this version{currentVersion ? ` (version ${currentVersion.version_number})` : ''}
            </span>
            <span className="block text-xs text-muted-foreground">
              The page keeps showing today’s version, and says so when a newer one exists.
            </span>
          </span>
        </label>
      </fieldset>

      <div className="mt-4 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button
          disabled={!selected || (!follow && !currentVersion)}
          loading={Boolean(selected) && !follow && versionsLoading}
          onClick={() => selected && onPick(selected.id, follow ? null : (currentVersion?.version_number ?? null))}
        >
          Add to page
        </Button>
      </div>
    </Dialog>
  )
}

/** Folder names with their path ("Contracts / Templates"), sorted. */
function folderPaths(folders: Folder[]): { id: string; path: string }[] {
  const byId = new Map(folders.map((f) => [f.id, f]))
  const pathOf = (folder: Folder): string => {
    const names = [folder.name]
    const seen = new Set([folder.id])
    let parent = folder.parent_folder_id ? byId.get(folder.parent_folder_id) : undefined
    while (parent && !seen.has(parent.id)) {
      names.unshift(parent.name)
      seen.add(parent.id)
      parent = parent.parent_folder_id ? byId.get(parent.parent_folder_id) : undefined
    }
    return names.join(' / ')
  }
  return folders.map((f) => ({ id: f.id, path: pathOf(f) })).sort((a, b) => a.path.localeCompare(b.path))
}

/** Pick the folder whose files the page should list. */
export function FolderPickerDialog({
  open,
  scope,
  onClose,
  onPick,
}: {
  open: boolean
  scope: ScopeRef | null
  onClose: () => void
  onPick: (folderId: string) => void
}) {
  const [query, setQuery] = useState('')
  const [chosenScope, setChosenScope] = useState<ScopeRef | null>(scope)
  useEffect(() => {
    if (!open) return
    setQuery('')
    setChosenScope(scope)
  }, [open, scope])

  const { data: folders = [], isLoading } = useAllFoldersInScope(open ? chosenScope : null)
  const options = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return folderPaths(folders).filter((f) => !needle || f.path.toLowerCase().includes(needle))
  }, [folders, query])

  return (
    <Dialog open={open} onClose={onClose} title="List the files of a folder">
      <p className="text-sm text-muted-foreground mb-3">
        The page will always show what is in the folder at that moment. Readers only see the files they have access to.
      </p>
      {!scope && (
        <div className="mb-3">
          <span className="form-label">Department or project</span>
          <ScopePicker value={chosenScope} onChange={setChosenScope} />
        </div>
      )}
      <Input
        autoFocus
        placeholder="Filter folders by name…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        aria-label="Filter folders"
      />
      <div className="mt-3 max-h-72 overflow-y-auto border border-border rounded-md" data-testid="folder-results">
        {!chosenScope ? (
          <p className="empty-state">Choose where to look first.</p>
        ) : isLoading ? (
          <p className="empty-state">Loading…</p>
        ) : options.length === 0 ? (
          <p className="empty-state">{query.trim() ? 'No folders match.' : 'There are no folders here yet.'}</p>
        ) : (
          <ul>
            {options.map((folder) => (
              <li key={folder.id}>
                <button
                  type="button"
                  onClick={() => onPick(folder.id)}
                  className="w-full text-left px-3 py-2 flex items-center gap-2.5 text-sm text-foreground hover:bg-muted border-b border-border last:border-b-0"
                >
                  <FolderIcon className="w-4 h-4 text-muted-foreground shrink-0" aria-hidden />
                  <span className="min-w-0 truncate">{folder.path}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Dialog>
  )
}
