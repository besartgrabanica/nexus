import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { MessageSquare, Plus, X } from 'lucide-react'
import api from '@/lib/api'
import { useThreads } from '@/hooks/useThreads'
import { useDocuments } from '@/hooks/useDocuments'
import { useTeams } from '@/hooks/useTeams'
import { UserPicker } from '@/components/shared/UserPicker'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input, Select, Textarea } from '@/components/ui/Input'
import { Dialog } from '@/components/ui/Dialog'
import { formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { Thread, UserSearchResult } from '@/types'

export function ThreadsPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: threads = [], isLoading } = useThreads()
  const { data: documents = [] } = useDocuments({})
  const { data: teams = [] } = useTeams()

  const [dialogOpen, setDialogOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [documentIds, setDocumentIds] = useState<string[]>([])
  const [participantUsers, setParticipantUsers] = useState<UserSearchResult[]>([])
  const [selectedTeamId, setSelectedTeamId] = useState('')
  const [participantTeamIds, setParticipantTeamIds] = useState<string[]>([])

  const teamsById = Object.fromEntries(teams.map((t) => [t.id, t]))

  function resetForm() {
    setTitle('')
    setDescription('')
    setDocumentIds([])
    setParticipantUsers([])
    setParticipantTeamIds([])
    setSelectedTeamId('')
  }

  const createMutation = useMutation({
    mutationFn: async () =>
      (
        await api.post<Thread>('/threads', {
          title,
          description: description || null,
          document_ids: documentIds,
          participant_user_ids: participantUsers.map((u) => u.id),
          participant_team_ids: participantTeamIds,
        })
      ).data,
    onSuccess: (thread) => {
      toast('Thread created')
      queryClient.invalidateQueries({ queryKey: ['threads'] })
      setDialogOpen(false)
      resetForm()
      navigate(`/threads/${thread.id}`)
    },
    onError: () => toast('Could not create thread — check your access to the selected documents.', 'destructive'),
  })

  return (
    <div>
      <PageHeader
        title="Threads"
        actions={
          <Button onClick={() => setDialogOpen(true)}>
            <Plus className="w-4 h-4" /> New thread
          </Button>
        }
      />

      <Card>
        {isLoading ? (
          <div className="empty-state">Loading…</div>
        ) : threads.length === 0 ? (
          <div className="empty-state">No threads yet.</div>
        ) : (
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Thread</th>
                  <th>Last activity</th>
                </tr>
              </thead>
              <tbody>
                {threads.map((thread) => (
                  <tr key={thread.id} className="cursor-pointer" onClick={() => navigate(`/threads/${thread.id}`)}>
                    <td>
                      <button
                        onClick={() => navigate(`/threads/${thread.id}`)}
                        className="font-semibold text-heading flex items-center gap-2 text-left hover:underline"
                      >
                        <MessageSquare className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
                        <span>{thread.title}</span>
                      </button>
                      {thread.description && (
                        <div className="text-xs text-muted-foreground mt-0.5 pl-[22px] line-clamp-1">{thread.description}</div>
                      )}
                    </td>
                    <td className="text-muted-foreground whitespace-nowrap tabular-nums w-48">
                      {formatDateTime(thread.updated_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Dialog
        open={dialogOpen}
        onClose={() => {
          setDialogOpen(false)
          resetForm()
        }}
        title="New thread"
        className="max-w-xl"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault()
            createMutation.mutate()
          }}
          className="space-y-4"
        >
          <Input placeholder="Title" value={title} onChange={(e) => setTitle(e.target.value)} required />
          <Textarea
            placeholder="Description (optional)"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={2}
          />

          <div>
            <div className="form-label">Documents</div>
            <div className="max-h-40 overflow-auto rounded-md border border-border divide-y divide-border">
              {documents.length === 0 && (
                <div className="px-3 py-2 text-sm text-muted-foreground">No documents available.</div>
              )}
              {documents.map((doc) => (
                <label key={doc.id} className="flex items-center gap-2 px-3 py-2 text-sm cursor-pointer hover:bg-muted">
                  <input
                    type="checkbox"
                    checked={documentIds.includes(doc.id)}
                    onChange={(e) =>
                      setDocumentIds((ids) => (e.target.checked ? [...ids, doc.id] : ids.filter((id) => id !== doc.id)))
                    }
                  />
                  {doc.title}
                </label>
              ))}
            </div>
          </div>

          <div>
            <div className="form-label">Invite people (optional)</div>
            <UserPicker
              onSelect={(user) => {
                if (!participantUsers.some((u) => u.id === user.id)) setParticipantUsers((users) => [...users, user])
              }}
              placeholder="Search for a person to invite…"
            />
            {participantUsers.length > 0 && (
              <div className="flex flex-wrap gap-1.5 mt-2">
                {participantUsers.map((user) => (
                  <span key={user.id} className="tag-chip inline-flex items-center gap-1">
                    {user.full_name || user.email}
                    <button
                      type="button"
                      onClick={() => setParticipantUsers((users) => users.filter((u) => u.id !== user.id))}
                      className="hover:text-destructive"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          <div>
            <div className="form-label">Invite teams (optional)</div>
            <div className="flex gap-2">
              <Select value={selectedTeamId} onChange={(e) => setSelectedTeamId(e.target.value)}>
                <option value="">Select a team…</option>
                {teams
                  .filter((t) => !participantTeamIds.includes(t.id))
                  .map((team) => (
                    <option key={team.id} value={team.id}>
                      {team.name}
                    </option>
                  ))}
              </Select>
              <Button
                type="button"
                variant="outline"
                disabled={!selectedTeamId}
                onClick={() => {
                  setParticipantTeamIds((ids) => [...ids, selectedTeamId])
                  setSelectedTeamId('')
                }}
              >
                Add
              </Button>
            </div>
            {participantTeamIds.length > 0 && (
              <div className="flex flex-wrap gap-1.5 mt-2">
                {participantTeamIds.map((teamId) => (
                  <span key={teamId} className="tag-chip inline-flex items-center gap-1">
                    {teamsById[teamId]?.name ?? teamId}
                    <button
                      type="button"
                      onClick={() => setParticipantTeamIds((ids) => ids.filter((id) => id !== teamId))}
                      className="hover:text-destructive"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          <Button type="submit" loading={createMutation.isPending} disabled={documentIds.length === 0} className="w-full h-9">
            Create thread
          </Button>
        </form>
      </Dialog>
    </div>
  )
}
