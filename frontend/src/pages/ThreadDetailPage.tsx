import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { FileText, MessageSquare, MessagesSquare, Pencil, Plus, Send, Trash2, UserPlus, Users } from 'lucide-react'
import api from '@/lib/api'
import { useThread, useThreadMessages } from '@/hooks/useThreads'
import { useDocuments } from '@/hooks/useDocuments'
import { useTeams } from '@/hooks/useTeams'
import { useAuthStore } from '@/store/auth'
import { MentionTextarea } from '@/components/shared/MentionTextarea'
import { UserPicker } from '@/components/shared/UserPicker'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input, Select, Textarea } from '@/components/ui/Input'
import { Dialog } from '@/components/ui/Dialog'
import { cn, formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { MentionTarget } from '@/types'

export function ThreadDetailPage() {
  const { threadId } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const currentUser = useAuthStore((s) => s.user)

  const { data: thread, isLoading } = useThread(threadId)
  const { data: messages = [] } = useThreadMessages(threadId)
  const { data: documents = [] } = useDocuments({})
  const { data: teams = [] } = useTeams()

  const [editOpen, setEditOpen] = useState(false)
  const [editTitle, setEditTitle] = useState('')
  const [editDescription, setEditDescription] = useState('')
  const [addDocOpen, setAddDocOpen] = useState(false)
  const [addDocId, setAddDocId] = useState('')
  const [addParticipantOpen, setAddParticipantOpen] = useState(false)
  const [selectedTeamId, setSelectedTeamId] = useState('')
  const [messageBody, setMessageBody] = useState('')
  const [messageMentions, setMessageMentions] = useState<MentionTarget[]>([])

  function invalidateThread() {
    queryClient.invalidateQueries({ queryKey: ['thread', threadId] })
    queryClient.invalidateQueries({ queryKey: ['threads'] })
  }

  const updateThreadMutation = useMutation({
    mutationFn: async () => api.patch(`/threads/${threadId}`, { title: editTitle, description: editDescription || null }),
    onSuccess: () => {
      toast('Thread updated')
      invalidateThread()
      setEditOpen(false)
    },
    onError: () => toast('Could not update thread.', 'destructive'),
  })

  const addDocumentMutation = useMutation({
    mutationFn: async () => api.post(`/threads/${threadId}/documents`, { document_id: addDocId }),
    onSuccess: () => {
      toast('Document attached')
      invalidateThread()
      setAddDocOpen(false)
      setAddDocId('')
    },
    onError: () => toast('Could not attach document — check your access to it.', 'destructive'),
  })

  const removeDocumentMutation = useMutation({
    mutationFn: async (threadDocumentId: string) => api.delete(`/threads/${threadId}/documents/${threadDocumentId}`),
    onSuccess: () => {
      toast('Document removed')
      invalidateThread()
    },
    onError: () => toast('Could not remove document — a thread must have at least one.', 'destructive'),
  })

  const addUserParticipantMutation = useMutation({
    mutationFn: async (userId: string) => api.post(`/threads/${threadId}/participants`, { user_id: userId }),
    onSuccess: () => {
      toast('Person invited')
      invalidateThread()
    },
    onError: () => toast('Could not invite — they may already be a participant.', 'destructive'),
  })

  const addTeamParticipantMutation = useMutation({
    mutationFn: async () => api.post(`/threads/${threadId}/participants`, { team_id: selectedTeamId }),
    onSuccess: () => {
      toast('Team invited')
      setSelectedTeamId('')
      invalidateThread()
    },
    onError: () => toast('Could not invite — the team may already be a participant.', 'destructive'),
  })

  const removeParticipantMutation = useMutation({
    mutationFn: async (participantId: string) => api.delete(`/threads/${threadId}/participants/${participantId}`),
    onSuccess: () => {
      toast('Participant removed')
      invalidateThread()
    },
    onError: () => toast('Could not remove participant.', 'destructive'),
  })

  const postMessageMutation = useMutation({
    mutationFn: async () =>
      api.post(`/threads/${threadId}/messages`, {
        body: messageBody,
        mentioned_user_ids: messageMentions.filter((m) => m.type === 'user').map((m) => m.id),
        mentioned_team_ids: messageMentions.filter((m) => m.type === 'team').map((m) => m.id),
      }),
    onSuccess: () => {
      setMessageBody('')
      setMessageMentions([])
      queryClient.invalidateQueries({ queryKey: ['thread-messages', threadId] })
      invalidateThread()
    },
    onError: () => toast('Could not send message.', 'destructive'),
  })

  if (isLoading || !thread)
    return (
      <div className="text-muted-foreground">
        <PageHeader title="Thread" parents={[{ label: 'Threads', to: '/threads' }]} />
        Loading…
      </div>
    )

  const canManage = Boolean(currentUser && thread.created_by === currentUser.id)
  const attachedDocumentIds = new Set(thread.documents.map((d) => d.document_id))
  const availableDocuments = documents.filter((d) => !attachedDocumentIds.has(d.id))
  const orderedMessages = [...messages].reverse()

  return (
    <div>
      <PageHeader
        title={thread.title}
        documentTitle={thread.title}
        parents={[{ label: 'Threads', to: '/threads' }]}
        actions={
          canManage && (
            <Button
              variant="outline"
              onClick={() => {
                setEditTitle(thread.title)
                setEditDescription(thread.description ?? '')
                setEditOpen(true)
              }}
            >
              <Pencil className="w-3.5 h-3.5" /> Edit
            </Button>
          )
        }
      />

      <Card className="mb-4">
        <CardHeader>
          <CardTitle>
            <MessageSquare className="w-4 h-4 text-muted-foreground" /> About this thread
          </CardTitle>
        </CardHeader>

        <CardContent className="space-y-4">
          {thread.description && <p className="whitespace-pre-line">{thread.description}</p>}
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Documents</div>
              {canManage && (
                <button
                  onClick={() => setAddDocOpen(true)}
                  className="text-xs text-primary hover:underline flex items-center gap-1"
                >
                  <Plus className="w-3 h-3" /> Attach
                </button>
              )}
            </div>
            <div className="space-y-1">
              {thread.documents.map((td) => (
                <div
                  key={td.id}
                  className="flex items-center justify-between gap-3 px-3 py-1.5 rounded-md border border-border text-sm"
                >
                  <button
                    onClick={() => navigate(`/documents/${td.document_id}`)}
                    className="flex items-center gap-1.5 min-w-0 text-left font-medium text-heading hover:underline"
                  >
                    <FileText className="w-3.5 h-3.5 text-muted-foreground" /> {td.document_title ?? td.document_id}
                  </button>
                  {canManage && (
                    <button
                      onClick={() => removeDocumentMutation.mutate(td.id)}
                      className="shrink-0 p-1 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                      title="Remove document"
                      aria-label="Remove document"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1.5">
              <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground flex items-center gap-1">
                <Users className="w-3 h-3" /> Participants
              </div>
              <button
                onClick={() => setAddParticipantOpen(true)}
                className="text-xs text-primary hover:underline flex items-center gap-1"
              >
                <UserPlus className="w-3 h-3" /> Invite
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {thread.participants.map((p) => (
                <span
                  key={p.id}
                  className="tag-chip inline-flex items-center gap-1"
                  title={p.added_reason === 'auto_mention' ? 'Added automatically via a mention' : 'Invited'}
                >
                  {p.team_id ? `${p.team_name ?? p.team_id} (team)` : (p.user_email ?? p.user_id)}
                  {canManage && (
                    <button onClick={() => removeParticipantMutation.mutate(p.id)} className="hover:text-destructive">
                      <Trash2 className="w-3 h-3" />
                    </button>
                  )}
                </span>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>
            <MessagesSquare className="w-4 h-4 text-muted-foreground" /> Messages
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-3 max-h-96 overflow-auto">
            {orderedMessages.length === 0 && <div className="text-muted-foreground">No messages yet.</div>}
            {orderedMessages.map((message) => (
              <div
                key={message.id}
                className={cn(
                  'w-fit max-w-[85%] rounded-[10px] px-3 py-2 text-sm text-foreground',
                  message.author_id === currentUser?.id ? 'ml-auto bg-primary-light' : 'bg-muted',
                )}
              >
                <div className="whitespace-pre-wrap">{message.body}</div>
                <div className="text-[0.68rem] mt-1 text-muted-foreground">
                  {formatDateTime(message.created_at)}
                </div>
              </div>
            ))}
          </div>

          <div className="flex gap-2 items-start">
            <div className="flex-1">
              <MentionTextarea
                value={messageBody}
                onChange={setMessageBody}
                mentions={messageMentions}
                onMentionsChange={setMessageMentions}
                placeholder="Write a message… use @ to mention someone"
              />
            </div>
            <Button
              onClick={() => postMessageMutation.mutate()}
              loading={postMessageMutation.isPending}
              disabled={!messageBody.trim()}
              title="Send"
              aria-label="Send"
            >
              <Send className="w-3.5 h-3.5" />
            </Button>
          </div>
        </CardContent>
      </Card>

      <Dialog open={editOpen} onClose={() => setEditOpen(false)} title="Edit thread">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            updateThreadMutation.mutate()
          }}
          className="space-y-3"
        >
          <Input value={editTitle} onChange={(e) => setEditTitle(e.target.value)} required />
          <Textarea
            value={editDescription}
            onChange={(e) => setEditDescription(e.target.value)}
            rows={3}
            placeholder="Description"
          />
          <Button type="submit" loading={updateThreadMutation.isPending} className="w-full">
            Save
          </Button>
        </form>
      </Dialog>

      <Dialog open={addDocOpen} onClose={() => setAddDocOpen(false)} title="Attach a document">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            addDocumentMutation.mutate()
          }}
          className="flex gap-2"
        >
          <Select value={addDocId} onChange={(e) => setAddDocId(e.target.value)} required>
            <option value="">Select a document…</option>
            {availableDocuments.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.title}
              </option>
            ))}
          </Select>
          <Button type="submit" loading={addDocumentMutation.isPending}>
            Attach
          </Button>
        </form>
      </Dialog>

      <Dialog open={addParticipantOpen} onClose={() => setAddParticipantOpen(false)} title="Invite to thread">
        <div className="space-y-4">
          <div>
            <div className="form-label">Person</div>
            <UserPicker onSelect={(user) => addUserParticipantMutation.mutate(user.id)} placeholder="Search by name or email…" />
          </div>
          <div>
            <div className="form-label">Team</div>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                addTeamParticipantMutation.mutate()
              }}
              className="flex gap-2"
            >
              <Select value={selectedTeamId} onChange={(e) => setSelectedTeamId(e.target.value)} required>
                <option value="">Select a team…</option>
                {teams.map((team) => (
                  <option key={team.id} value={team.id}>
                    {team.name}
                  </option>
                ))}
              </Select>
              <Button type="submit" loading={addTeamParticipantMutation.isPending}>
                Invite
              </Button>
            </form>
          </div>
        </div>
      </Dialog>
    </div>
  )
}
