import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import api from '@/lib/api'
import { useDivisions } from '@/hooks/useOrg'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { toast } from '@/store/toast'
import type { ScopeType } from '@/types'

export function DivisionsPanel({ scopeType, scopeId }: { scopeType: Extract<ScopeType, 'department' | 'project'>; scopeId: string }) {
  const queryClient = useQueryClient()
  const params = scopeType === 'department' ? { department_id: scopeId } : { project_id: scopeId }
  const { data: divisions = [] } = useDivisions(params)
  const [name, setName] = useState('')

  const mutation = useMutation({
    mutationFn: async () => api.post('/divisions', { name, ...params }),
    onSuccess: () => {
      toast('Division created')
      setName('')
      queryClient.invalidateQueries({ queryKey: ['divisions'] })
    },
    onError: () => toast('Could not create division.', 'destructive'),
  })

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">
        {divisions.length === 0 && <p className="text-sm text-muted-foreground">No divisions yet.</p>}
        {divisions.map((d) => (
          <span key={d.id} className="px-2.5 py-1 rounded-full bg-muted text-xs font-medium">
            {d.name}
          </span>
        ))}
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          mutation.mutate()
        }}
        className="flex gap-2"
      >
        <Input placeholder="New division name…" value={name} onChange={(e) => setName(e.target.value)} required />
        <Button type="submit" size="sm" loading={mutation.isPending}>
          <Plus className="w-3.5 h-3.5" /> Add
        </Button>
      </form>
    </div>
  )
}
