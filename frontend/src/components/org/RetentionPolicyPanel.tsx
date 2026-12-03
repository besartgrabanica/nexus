import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { toast } from '@/store/toast'

interface RetentionPolicy {
  id: string
  name: string
  retire_after_days: number | null
  delete_after_days: number | null
}

export function RetentionPolicyPanel({ scopeType, scopeId }: { scopeType: 'department' | 'project'; scopeId: string }) {
  const queryClient = useQueryClient()
  const scopeParam = { [`${scopeType}_id`]: scopeId }
  const { data: policies = [] } = useQuery({
    queryKey: ['retention-policies', scopeParam],
    queryFn: async () => (await api.get<RetentionPolicy[]>('/retention-policies', { params: scopeParam })).data,
  })

  const [name, setName] = useState('')
  const [retireAfter, setRetireAfter] = useState('')
  const [deleteAfter, setDeleteAfter] = useState('')

  const createMutation = useMutation({
    mutationFn: async () =>
      api.post('/retention-policies', {
        name,
        retire_after_days: retireAfter ? Number(retireAfter) : null,
        delete_after_days: deleteAfter ? Number(deleteAfter) : null,
        ...scopeParam,
      }),
    onSuccess: () => {
      toast('Retention policy created')
      setName('')
      setRetireAfter('')
      setDeleteAfter('')
      queryClient.invalidateQueries({ queryKey: ['retention-policies'] })
    },
    onError: () => toast('Could not create policy — check your permissions', 'destructive'),
  })

  const deleteMutation = useMutation({
    mutationFn: async (id: string) => api.delete(`/retention-policies/${id}`),
    onSuccess: () => {
      toast('Policy removed')
      queryClient.invalidateQueries({ queryKey: ['retention-policies'] })
    },
    onError: () => toast('Could not remove policy', 'destructive'),
  })

  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        {policies.length === 0 && <p className="text-sm text-muted-foreground">No retention policy defined.</p>}
        {policies.map((policy) => (
          <div key={policy.id} className="flex items-center justify-between gap-3 px-3 py-2 rounded-md border border-border text-sm">
            <span>
              {policy.name}{' '}
              <span className="text-muted-foreground">
                {policy.retire_after_days != null && `· retire after ${policy.retire_after_days}d`}
                {policy.delete_after_days != null && ` · recycle after ${policy.delete_after_days}d`}
              </span>
            </span>
            <button onClick={() => deleteMutation.mutate(policy.id)} className="shrink-0 p-1 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10">
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault()
          createMutation.mutate()
        }}
        className="grid grid-cols-3 gap-2"
      >
        <Input placeholder="Policy name" value={name} onChange={(e) => setName(e.target.value)} required />
        <Input
          type="number"
          placeholder="Retire after (days)"
          value={retireAfter}
          onChange={(e) => setRetireAfter(e.target.value)}
        />
        <Input
          type="number"
          placeholder="Delete after (days)"
          value={deleteAfter}
          onChange={(e) => setDeleteAfter(e.target.value)}
        />
        <Button type="submit" className="col-span-3 justify-self-start" loading={createMutation.isPending} disabled={!name.trim()}>
          <Plus className="w-3.5 h-3.5" /> Add policy
        </Button>
      </form>
    </div>
  )
}
