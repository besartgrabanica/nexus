import { useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, ChevronDown, ChevronRight, MessageSquare, MessageSquarePlus, Pencil, Reply, RotateCcw, Trash2, X } from 'lucide-react'
import api from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader, CardTitle } from '@/components/ui/Card'
import { Dialog } from '@/components/ui/Dialog'
import { Textarea } from '@/components/ui/Input'
import { useWikiComments, wikiCommentsKey } from '@/hooks/useWiki'
import { apiErrorDetail, apiErrorStatus } from '@/lib/wiki'
import { cn, formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { WikiComment, WikiCommentThread } from '@/types'

type Filter = 'open' | 'resolved' | 'all'

const ANCHOR_MAX = 500

function AnchorQuote({ text, onClear }: { text: string; onClear?: () => void }) {
  return (
    <div className="flex items-start gap-2 border-l-[3px] border-primary bg-muted rounded-r-md px-3 py-1.5 text-sm text-muted-foreground" data-testid="comment-anchor">
      <span className="flex-1 min-w-0 italic break-words">“{text}”</span>
      {onClear && (
        <button type="button" onClick={onClear} className="shrink-0 text-muted-foreground hover:text-heading" aria-label="Remove the quoted text">
          <X className="w-3.5 h-3.5" />
        </button>
      )}
    </div>
  )
}

function CommentForm({
  initial = '',
  placeholder,
  submitLabel,
  pending,
  onSubmit,
  onCancel,
  autoFocus,
  textareaRef,
}: {
  initial?: string
  placeholder: string
  submitLabel: string
  pending: boolean
  /** Resolves true when the text was accepted (the box is then emptied). */
  onSubmit: (body: string) => Promise<boolean>
  onCancel?: () => void
  autoFocus?: boolean
  textareaRef?: React.RefObject<HTMLTextAreaElement>
}) {
  const [body, setBody] = useState(initial)
  async function submit() {
    const text = body.trim()
    if (!text || pending) return
    if (await onSubmit(text)) setBody('')
  }
  return (
    <div>
      <Textarea
        ref={textareaRef}
        value={body}
        onChange={(e) => setBody(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
            e.preventDefault()
            submit()
          }
        }}
        rows={3}
        maxLength={10000}
        autoFocus={autoFocus}
        placeholder={placeholder}
        aria-label={placeholder}
        className="h-auto"
      />
      <div className="mt-2 flex items-center gap-2">
        <Button size="sm" onClick={submit} loading={pending} disabled={!body.trim()}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button size="sm" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </div>
  )
}

function TextButton({ onClick, children, danger }: { onClick: () => void; children: React.ReactNode; danger?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'inline-flex items-center gap-1 text-xs font-medium text-muted-foreground',
        danger ? 'hover:text-destructive' : 'hover:text-primary',
      )}
    >
      {children}
    </button>
  )
}

/**
 * The discussion under a wiki page: threads with replies, resolved when
 * settled. A thread can quote the text of the page it is about. People who
 * may read but not write (Auditors) see the discussion without the input.
 */
export function WikiComments({
  pageId,
  pageDeleted,
  readOnly,
  anchorDraft,
  onClearAnchor,
}: {
  pageId: string
  pageDeleted: boolean
  /** Known up front that this person can't write comments. */
  readOnly: boolean
  /** Text selected in the page that the next new comment will quote. */
  anchorDraft: string | null
  onClearAnchor: () => void
}) {
  const queryClient = useQueryClient()
  const { data: threads = [], isLoading } = useWikiComments(pageId)
  const [filter, setFilter] = useState<Filter>('open')
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const [replyTo, setReplyTo] = useState<string | null>(null)
  const [editing, setEditing] = useState<string | null>(null)
  const [deleting, setDeleting] = useState<WikiComment | null>(null)
  const [refused, setRefused] = useState(false)
  const newCommentRef = useRef<HTMLTextAreaElement>(null)
  const formRef = useRef<HTMLDivElement>(null)

  const cannotWrite = readOnly || refused

  // A fresh quote from the page: bring the input into view, ready to type.
  useEffect(() => {
    if (!anchorDraft) return
    formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    newCommentRef.current?.focus({ preventScroll: true })
  }, [anchorDraft])

  const putThread = (thread: WikiCommentThread) =>
    queryClient.setQueryData<WikiCommentThread[]>(wikiCommentsKey(pageId), (old = []) =>
      old.some((t) => t.id === thread.id) ? old.map((t) => (t.id === thread.id ? thread : t)) : [...old, thread],
    )

  function failed(err: unknown, fallback: string) {
    toast(apiErrorDetail(err, fallback), 'destructive')
  }

  const addMutation = useMutation({
    mutationFn: async (payload: { body: string; parent_comment_id?: string; anchor_text?: string }) =>
      (await api.post<WikiCommentThread>(`/wiki/pages/${pageId}/comments`, payload)).data,
    onSuccess: putThread,
    onError: (err) => {
      // Posting is refused for people who may only read (403): hide the input from here on.
      if (apiErrorStatus(err) === 403) {
        setRefused(true)
        return
      }
      toast(apiErrorDetail(err, 'Could not add the comment'), 'destructive')
    },
  })

  const editMutation = useMutation({
    mutationFn: async ({ id, body }: { id: string; body: string }) =>
      (await api.patch<WikiCommentThread>(`/wiki/pages/${pageId}/comments/${id}`, { body })).data,
    onSuccess: putThread,
    onError: (err) => failed(err, 'Could not change the comment'),
  })

  const deleteMutation = useMutation({
    mutationFn: async (id: string) => api.delete(`/wiki/pages/${pageId}/comments/${id}`),
    onSuccess: () => {
      setDeleting(null)
      queryClient.invalidateQueries({ queryKey: wikiCommentsKey(pageId) })
    },
    onError: (err) => {
      setDeleting(null)
      failed(err, 'Could not delete the comment')
    },
  })

  const resolveMutation = useMutation({
    mutationFn: async ({ id, resolved }: { id: string; resolved: boolean }) =>
      (await api.post<WikiCommentThread>(`/wiki/pages/${pageId}/comments/${id}/${resolved ? 'resolve' : 'reopen'}`)).data,
    onSuccess: (thread) => {
      putThread(thread)
      setExpanded((e) => ({ ...e, [thread.id]: false }))
      toast(thread.resolved ? 'Marked as resolved' : 'Reopened')
    },
    onError: (err) => failed(err, 'Could not change the thread'),
  })

  const counts = useMemo(() => {
    const open = threads.filter((t) => !t.resolved).length
    const total = threads.reduce((sum, t) => sum + (t.deleted ? 0 : 1) + t.replies.filter((r) => !r.deleted).length, 0)
    return { open, resolved: threads.length - open, all: threads.length, total }
  }, [threads])

  const visible = threads.filter((t) => (filter === 'all' ? true : filter === 'open' ? !t.resolved : t.resolved))

  function renderComment(comment: WikiComment, thread: WikiCommentThread, isRoot: boolean) {
    if (comment.deleted) {
      return (
        <div>
          <p className="text-sm italic text-muted-foreground">This comment was removed</p>
          {isRoot && !cannotWrite && !pageDeleted && !thread.resolved && (
            <div className="mt-1">
              <TextButton onClick={() => setReplyTo(replyTo === thread.id ? null : thread.id)}>
                <Reply className="w-3 h-3" /> Reply
              </TextButton>
            </div>
          )}
        </div>
      )
    }
    return (
      <div data-testid="wiki-comment">
        <div className="flex items-baseline gap-2 flex-wrap text-xs text-muted-foreground">
          <span className="font-semibold text-sm text-heading">{comment.author_name ?? 'Someone who has left'}</span>
          <span>{formatDateTime(comment.created_at)}</span>
          {comment.edited_at && <span title={`Changed ${formatDateTime(comment.edited_at)}`}>· edited</span>}
        </div>
        {editing === comment.id ? (
          <div className="mt-1.5">
            <CommentForm
              initial={comment.body}
              placeholder="Change your comment"
              submitLabel="Save"
              pending={editMutation.isPending}
              autoFocus
              onCancel={() => setEditing(null)}
              onSubmit={async (body) => {
                try {
                  await editMutation.mutateAsync({ id: comment.id, body })
                  setEditing(null)
                  return true
                } catch {
                  return false
                }
              }}
            />
          </div>
        ) : (
          <>
            <p className="mt-0.5 text-sm text-foreground whitespace-pre-wrap break-words">{comment.body}</p>
            <div className="mt-1 flex items-center gap-3 flex-wrap">
              {isRoot && !cannotWrite && !pageDeleted && !thread.resolved && (
                <TextButton onClick={() => setReplyTo(replyTo === thread.id ? null : thread.id)}>
                  <Reply className="w-3 h-3" /> Reply
                </TextButton>
              )}
              {comment.can_edit && (
                <TextButton onClick={() => setEditing(comment.id)}>
                  <Pencil className="w-3 h-3" /> Edit
                </TextButton>
              )}
              {comment.can_delete && (
                <TextButton onClick={() => setDeleting(comment)} danger>
                  <Trash2 className="w-3 h-3" /> Delete
                </TextButton>
              )}
            </div>
          </>
        )}
      </div>
    )
  }

  return (
    <Card className="mt-4" id="comments" data-testid="wiki-comments">
      <CardHeader className="flex-wrap">
        <CardTitle>
          <MessageSquare className="w-4 h-4 text-muted-foreground" aria-hidden /> Comments ({counts.total})
        </CardTitle>
        <div className="flex rounded-md border border-border overflow-hidden text-xs font-normal" role="group" aria-label="Which comments to show">
          {(
            [
              ['open', `Open (${counts.open})`],
              ['resolved', `Resolved (${counts.resolved})`],
              ['all', 'All'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              aria-pressed={filter === key}
              className={cn(
                'px-2.5 py-1 font-medium border-l border-border first:border-l-0',
                filter === key ? 'bg-primary text-white' : 'bg-card text-muted-foreground hover:bg-accent hover:text-heading',
              )}
            >
              {label}
            </button>
          ))}
        </div>
      </CardHeader>

      {isLoading ? (
        <p className="empty-state">Loading…</p>
      ) : visible.length === 0 ? (
        <p className="px-4 py-6 text-sm text-center text-muted-foreground">
          {threads.length === 0
            ? 'No comments yet.'
            : filter === 'open'
              ? 'No open comments — everything here has been resolved.'
              : 'No resolved comments.'}
        </p>
      ) : (
        <ul>
          {visible.map((thread) => {
            const collapsed = thread.resolved && !expanded[thread.id]
            return (
              <li key={thread.id} className="px-4 py-3 border-b border-border" data-testid="wiki-thread" data-resolved={thread.resolved}>
                {thread.resolved && (
                  <button
                    type="button"
                    onClick={() => setExpanded((e) => ({ ...e, [thread.id]: collapsed }))}
                    aria-expanded={!collapsed}
                    className="w-full flex items-center gap-2 text-left text-xs text-muted-foreground hover:text-heading"
                  >
                    {collapsed ? <ChevronRight className="w-3.5 h-3.5 shrink-0" /> : <ChevronDown className="w-3.5 h-3.5 shrink-0" />}
                    <span className="status-label shrink-0">
                      <span className="status-dot status-dot--active" /> Resolved
                    </span>
                    <span className="min-w-0 truncate">
                      {thread.resolved_by ? `by ${thread.resolved_by}` : ''}
                      {thread.resolved_at ? ` on ${formatDateTime(thread.resolved_at)}` : ''}
                      {collapsed && !thread.deleted && ` — ${thread.author_name ?? 'Someone'}: ${thread.body}`}
                      {collapsed && thread.replies.length > 0 && ` (${thread.replies.length} ${thread.replies.length === 1 ? 'reply' : 'replies'})`}
                    </span>
                  </button>
                )}
                {!collapsed && (
                  <div className={cn('space-y-2', thread.resolved && 'mt-2')}>
                    {thread.anchor_text && <AnchorQuote text={thread.anchor_text} />}
                    {renderComment(thread, thread, true)}
                    {thread.replies.length > 0 && (
                      <ul className="ml-1 pl-4 border-l-2 border-border space-y-2.5">
                        {thread.replies.map((reply) => (
                          <li key={reply.id}>{renderComment(reply, thread, false)}</li>
                        ))}
                      </ul>
                    )}
                    {replyTo === thread.id && !cannotWrite && (
                      <div className="ml-1 pl-4 border-l-2 border-border">
                        <CommentForm
                          placeholder="Write a reply"
                          submitLabel="Reply"
                          pending={addMutation.isPending}
                          autoFocus
                          onCancel={() => setReplyTo(null)}
                          onSubmit={async (body) => {
                            try {
                              await addMutation.mutateAsync({ body, parent_comment_id: thread.id })
                              setReplyTo(null)
                              return true
                            } catch {
                              return false
                            }
                          }}
                        />
                      </div>
                    )}
                    {thread.can_resolve && !pageDeleted && (
                      <div>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => resolveMutation.mutate({ id: thread.id, resolved: !thread.resolved })}
                          disabled={resolveMutation.isPending}
                        >
                          {thread.resolved ? <RotateCcw className="w-3.5 h-3.5" /> : <Check className="w-3.5 h-3.5" />}
                          {thread.resolved ? 'Reopen' : 'Resolve'}
                        </Button>
                      </div>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}

      <div className="p-4" ref={formRef}>
        {pageDeleted ? (
          <p className="text-sm text-muted-foreground">This page has been deleted, so new comments can’t be added.</p>
        ) : cannotWrite ? (
          <p className="text-sm text-muted-foreground" data-testid="comments-read-only">
            You can read the comments on this page, but not add your own.
          </p>
        ) : (
          <div className="space-y-2">
            {anchorDraft && (
              <div>
                <span className="form-label">Your comment is about this text</span>
                <AnchorQuote text={anchorDraft} onClear={onClearAnchor} />
              </div>
            )}
            <CommentForm
              textareaRef={newCommentRef}
              placeholder={anchorDraft ? 'Write your comment about the selected text' : 'Add a comment'}
              submitLabel="Add comment"
              pending={addMutation.isPending && !replyTo}
              onSubmit={async (body) => {
                try {
                  await addMutation.mutateAsync({ body, ...(anchorDraft ? { anchor_text: anchorDraft.slice(0, ANCHOR_MAX) } : {}) })
                  onClearAnchor()
                  setFilter((f) => (f === 'resolved' ? 'open' : f))
                  return true
                } catch {
                  return false
                }
              }}
            />
          </div>
        )}
      </div>

      <Dialog open={deleting !== null} onClose={() => setDeleting(null)} title="Delete this comment?">
        <p className="text-sm text-foreground">The comment is removed for everyone. Replies to it stay.</p>
        {deleting && (
          <p className="mt-3 text-sm text-muted-foreground border-l-[3px] border-border pl-3 line-clamp-3 whitespace-pre-wrap">{deleting.body}</p>
        )}
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setDeleting(null)}>
            Cancel
          </Button>
          <Button variant="destructive" onClick={() => deleting && deleteMutation.mutate(deleting.id)} loading={deleteMutation.isPending}>
            Delete comment
          </Button>
        </div>
      </Dialog>
    </Card>
  )
}

/**
 * The small "Comment" button that appears under text selected inside
 * `containerRef` (which must be `position: relative`). Clicking it hands the
 * selected text over as the quote for a new comment.
 */
export function SelectionCommentButton({
  containerRef,
  onComment,
}: {
  containerRef: React.RefObject<HTMLElement>
  onComment: (text: string) => void
}) {
  const [spot, setSpot] = useState<{ top: number; left: number; text: string } | null>(null)

  useEffect(() => {
    function update() {
      const container = containerRef.current
      const selection = window.getSelection()
      if (!container || !selection || selection.isCollapsed || selection.rangeCount === 0) {
        setSpot(null)
        return
      }
      const range = selection.getRangeAt(0)
      if (!container.contains(range.commonAncestorContainer)) {
        setSpot(null)
        return
      }
      const text = selection.toString().replace(/\s+/g, ' ').trim()
      if (text.length < 2) {
        setSpot(null)
        return
      }
      const rects = range.getClientRects()
      const last = rects.length ? rects[rects.length - 1] : range.getBoundingClientRect()
      const box = container.getBoundingClientRect()
      setSpot({
        top: last.bottom - box.top + 6,
        left: Math.max(0, Math.min(last.right - box.left - 40, box.width - 110)),
        text: text.slice(0, ANCHOR_MAX),
      })
    }
    // After the click that ends a selection has been processed.
    const later = () => setTimeout(update, 0)
    const onSelectionChange = () => {
      if (window.getSelection()?.isCollapsed) setSpot(null)
    }
    document.addEventListener('mouseup', later)
    document.addEventListener('keyup', later)
    document.addEventListener('selectionchange', onSelectionChange)
    return () => {
      document.removeEventListener('mouseup', later)
      document.removeEventListener('keyup', later)
      document.removeEventListener('selectionchange', onSelectionChange)
    }
  }, [containerRef])

  if (!spot) return null
  return (
    <button
      type="button"
      // Keep the selection while the button is pressed.
      onMouseDown={(e) => e.preventDefault()}
      onClick={() => {
        onComment(spot.text)
        window.getSelection()?.removeAllRanges()
        setSpot(null)
      }}
      style={{ top: spot.top, left: spot.left }}
      className="absolute z-10 inline-flex items-center gap-1.5 h-7 px-2.5 rounded-md border border-border bg-card text-xs font-medium text-heading shadow-menu hover:border-primary hover:text-primary"
      data-testid="selection-comment"
    >
      <MessageSquarePlus className="w-3.5 h-3.5" /> Comment
    </button>
  )
}
