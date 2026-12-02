import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import api from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { MarkdownEditor } from '@/components/wiki/MarkdownEditor'
import { useInvalidateWiki, useWikiPage, useWikiSpaces } from '@/hooks/useWiki'
import { apiErrorDetail, apiErrorStatus, findSpace, scopeOfPage, scopeParams, spaceLabel, spacePath } from '@/lib/wiki'
import { formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { ScopeRef, ScopeType, WikiPage } from '@/types'

const SCOPE_TYPES: ScopeType[] = ['department', 'project', 'division']

interface Draft {
  title: string
  content: string
  /** Revision the draft was based on; null for a page not created yet. */
  baseRevision: number | null
  savedAt: string
}

function readDraft(key: string): Draft | null {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as Draft) : null
  } catch {
    return null
  }
}

function clearDraft(key: string) {
  try {
    localStorage.removeItem(key)
  } catch {
    // storage unavailable — nothing to clear
  }
}

/** Creates a new page (/wiki/new?type=&id=&parent=) or edits an existing
 * one (/wiki/:pageId/edit). Unsaved work is kept as a local draft in this
 * browser, so navigating away or closing the tab doesn't lose it. */
export function WikiEditPage() {
  const { pageId } = useParams<{ pageId: string }>()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const invalidateWiki = useInvalidateWiki()
  const isNew = !pageId

  const newScopeType = searchParams.get('type') as ScopeType | null
  const newScopeId = searchParams.get('id')
  const parentId = searchParams.get('parent')
  const newScope: ScopeRef | null =
    isNew && newScopeId && newScopeType && SCOPE_TYPES.includes(newScopeType) ? { type: newScopeType, id: newScopeId } : null

  const { data: page, isLoading, error } = useWikiPage(pageId)
  const { data: parentPage } = useWikiPage(isNew && parentId ? parentId : undefined)
  const { data: spaces = [], isLoading: spacesLoading } = useWikiSpaces()
  const scope = isNew ? newScope : page ? scopeOfPage(page) : null
  const space = findSpace(spaces, scope)

  const draftKey = isNew ? `nexus-wiki-draft:new:${newScopeType}:${newScopeId}:${parentId ?? ''}` : `nexus-wiki-draft:${pageId}`

  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [changeNote, setChangeNote] = useState('')
  const [baseRevision, setBaseRevision] = useState<number | null>(null)
  const [original, setOriginal] = useState<{ title: string; content: string }>({ title: '', content: '' })
  const [restoredDraftAt, setRestoredDraftAt] = useState<string | null>(null)
  const [conflict, setConflict] = useState<string | null>(null)
  const [ready, setReady] = useState(false)
  // Load the form exactly once per page — a background refetch of the page
  // must never overwrite what the user is typing.
  const initializedFor = useRef<string | null>(null)

  useEffect(() => {
    const target = isNew ? draftKey : page ? page.id : null
    if (!target || initializedFor.current === target) return
    initializedFor.current = target

    const base = isNew ? { title: '', content: '' } : { title: page!.title, content: page!.content }
    const draft = readDraft(draftKey)
    const useDraft = draft !== null && (draft.title !== base.title || draft.content !== base.content)

    setOriginal(base)
    setTitle(useDraft ? draft.title : base.title)
    setContent(useDraft ? draft.content : base.content)
    setBaseRevision(isNew ? null : useDraft && draft.baseRevision !== null ? draft.baseRevision : page!.revision_number)
    setRestoredDraftAt(useDraft ? draft.savedAt : null)
    setChangeNote('')
    setConflict(null)
    setReady(true)
  }, [isNew, page, draftKey])

  const dirty = ready && (title !== original.title || content !== original.content)

  // Keep a local draft while there are unsaved changes.
  useEffect(() => {
    if (!ready) return
    if (!dirty) {
      clearDraft(draftKey)
      return
    }
    const timer = setTimeout(() => {
      try {
        const draft: Draft = { title, content, baseRevision, savedAt: new Date().toISOString() }
        localStorage.setItem(draftKey, JSON.stringify(draft))
      } catch {
        // storage full or unavailable — the beforeunload prompt still applies
      }
    }, 400)
    return () => clearTimeout(timer)
  }, [ready, dirty, title, content, baseRevision, draftKey])

  useEffect(() => {
    if (!dirty) return
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [dirty])

  const saveMutation = useMutation({
    mutationFn: async (overrideBase?: number) => {
      if (isNew) {
        return (
          await api.post<WikiPage>('/wiki/pages', {
            title,
            content,
            parent_page_id: parentId || null,
            ...scopeParams(newScope as ScopeRef),
          })
        ).data
      }
      return (
        await api.put<WikiPage>(`/wiki/pages/${pageId}`, {
          title,
          content,
          base_revision: overrideBase ?? baseRevision,
          change_note: changeNote.trim() || null,
        })
      ).data
    },
    onSuccess: (saved) => {
      clearDraft(draftKey)
      // Mark clean before navigating so the draft effect doesn't re-save.
      setOriginal({ title, content })
      queryClient.setQueryData(['wiki', 'page', saved.id], saved)
      invalidateWiki()
      toast(isNew ? 'Page created' : 'Page saved')
      navigate(`/wiki/${saved.id}`)
    },
    onError: (err) => {
      if (apiErrorStatus(err) === 409) {
        setConflict(apiErrorDetail(err, 'This page was changed by someone else since you opened it.'))
        return
      }
      toast(apiErrorDetail(err, 'Could not save the page'), 'destructive')
    },
  })

  // "Save my version anyway": re-read the page's current revision number
  // and save on top of it. The other person's edit stays in the history.
  const overwriteMutation = useMutation({
    mutationFn: async () => (await api.get<WikiPage>(`/wiki/pages/${pageId}`)).data.revision_number,
    onSuccess: (latestRevision) => {
      setBaseRevision(latestRevision)
      setConflict(null)
      saveMutation.mutate(latestRevision)
    },
    onError: (err) => toast(apiErrorDetail(err, 'Could not load the latest version'), 'destructive'),
  })

  function save() {
    if (!title.trim() || saveMutation.isPending || overwriteMutation.isPending) return
    if (!isNew && !dirty) {
      navigate(`/wiki/${pageId}`)
      return
    }
    saveMutation.mutate(undefined)
  }

  const exitPath = isNew ? (parentId ? `/wiki/${parentId}` : scope ? spacePath(scope) : '/wiki') : `/wiki/${pageId}`

  function cancel() {
    if (dirty && !window.confirm('Discard your unsaved changes to this page?')) return
    clearDraft(draftKey)
    setOriginal({ title, content })
    navigate(exitPath)
  }

  function discardDraft() {
    setTitle(original.title)
    setContent(original.content)
    setBaseRevision(isNew ? null : (page?.revision_number ?? null))
    setRestoredDraftAt(null)
    setConflict(null)
    clearDraft(draftKey)
  }

  const blocked = (() => {
    if (isNew) {
      if (!newScope) return 'This link is missing the space to create the page in.'
      if (!spacesLoading && !space) return 'This wiki space doesn’t exist or you don’t have access to it.'
      if (space && !space.can_edit) return 'You have read-only access to this space, so you can’t create pages in it.'
      return null
    }
    if (error) return apiErrorStatus(error) === 403 ? 'You don’t have access to this wiki page.' : 'This wiki page doesn’t exist.'
    if (page && !page.can_edit) return 'You have read-only access to this page.'
    if (page?.deleted_at) return 'This page has been deleted. Restore it before editing.'
    return null
  })()

  if (blocked) {
    return (
      <div className="p-6">
        <Card className="p-8 text-center text-sm text-muted-foreground">
          {blocked}{' '}
          <Link to={page ? `/wiki/${page.id}` : '/wiki'} className="text-primary underline">
            Go back
          </Link>
        </Card>
      </div>
    )
  }
  if (!ready || (!isNew && isLoading)) return <div className="p-6 text-sm text-muted-foreground">Loading…</div>

  return (
    <div className="p-6">
      <div className="flex items-center justify-between gap-4 mb-4">
        <div className="min-w-0">
          <button
            type="button"
            onClick={cancel}
            className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="w-3 h-3" /> {isNew ? 'Cancel' : 'Back to page'}
          </button>
          <h1 className="text-xl font-bold truncate">{isNew ? 'New page' : 'Edit page'}</h1>
          <p className="text-xs text-muted-foreground truncate">
            {space ? spaceLabel(space) : ''}
            {isNew && parentPage ? ` · under “${parentPage.title}”` : ''}
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <Button variant="secondary" onClick={cancel}>
            Cancel
          </Button>
          <Button
            onClick={save}
            loading={saveMutation.isPending}
            disabled={!title.trim() || overwriteMutation.isPending || conflict !== null}
          >
            {isNew ? 'Create page' : 'Save'}
          </Button>
        </div>
      </div>

      {restoredDraftAt && (
        <div className="mb-3 flex items-center justify-between gap-4 rounded-md border border-warning/50 bg-warning/10 px-4 py-2.5 text-sm">
          <span>Restored your unsaved draft from {formatDateTime(restoredDraftAt)}.</span>
          <Button size="sm" variant="outline" onClick={discardDraft}>
            Discard draft
          </Button>
        </div>
      )}

      {conflict && (
        <div className="mb-3 rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm" role="alert">
          <p className="font-medium">Not saved — {conflict}.</p>
          <p className="mt-1 text-muted-foreground">
            Your text is still here. Compare it with the latest version, then either keep editing or save yours on top.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <a href={`/wiki/${pageId}`} target="_blank" rel="noopener noreferrer">
              <Button size="sm" variant="outline" type="button">
                Open latest version in a new tab
              </Button>
            </a>
            <Button
              size="sm"
              variant="destructive"
              onClick={() => overwriteMutation.mutate()}
              loading={overwriteMutation.isPending || saveMutation.isPending}
            >
              Save my version anyway
            </Button>
          </div>
        </div>
      )}

      <div className="flex gap-3 mb-3">
        <Input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Page title"
          aria-label="Page title"
          maxLength={300}
          autoFocus={isNew}
          className="h-11 text-lg font-semibold flex-1"
        />
        {!isNew && (
          <Input
            value={changeNote}
            onChange={(e) => setChangeNote(e.target.value)}
            placeholder="What changed? (optional)"
            aria-label="Change note"
            maxLength={500}
            className="h-11 w-80"
          />
        )}
      </div>

      <MarkdownEditor value={content} onChange={setContent} onSave={save} />
    </div>
  )
}
