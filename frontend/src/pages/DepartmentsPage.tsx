import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Settings } from 'lucide-react'
import api from '@/lib/api'
import { isAdministrator } from '@/lib/roles'
import { useAuthStore } from '@/store/auth'
import { useDepartments } from '@/hooks/useOrg'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Dialog } from '@/components/ui/Dialog'
import { DivisionsPanel } from '@/components/org/DivisionsPanel'
import { GrantsPanel } from '@/components/org/GrantsPanel'
import { MetadataFieldsPanel } from '@/components/org/MetadataFieldsPanel'
import { RetentionPolicyPanel } from '@/components/org/RetentionPolicyPanel'
import { toast } from '@/store/toast'
import type { Department } from '@/types'

export function DepartmentsPage() {
  const user = useAuthStore((s) => s.user)
  const queryClient = useQueryClient()
  const { data: departments = [], isLoading } = useDepartments()
  const [newName, setNewName] = useState('')
  const [managing, setManaging] = useState<Department | null>(null)

  const createMutation = useMutation({
    mutationFn: async () => api.post('/departments', { name: newName }),
    onSuccess: () => {
      toast('Department created')
      setNewName('')
      queryClient.invalidateQueries({ queryKey: ['departments'] })
    },
    onError: () => toast('Could not create department.', 'destructive'),
  })

  return (
    <div>
      <PageHeader title="Departments" />

      {isAdministrator(user) && (
        <Card className="mb-4">
          <CardHeader>
            <CardTitle>
              <Plus className="w-4 h-4 text-muted-foreground" /> New department
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                createMutation.mutate()
              }}
              className="flex flex-wrap gap-2"
            >
              <Input
                placeholder="New department name…"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                required
                className="flex-1 min-w-[12rem] max-w-md"
              />
              <Button type="submit" loading={createMutation.isPending}>
                <Plus className="w-4 h-4" /> Create
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      <Card>
        {isLoading ? (
          <div className="empty-state">Loading…</div>
        ) : departments.length === 0 ? (
          <div className="empty-state">No departments yet.</div>
        ) : (
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Department</th>
                  <th>Description</th>
                  <th>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {departments.map((department) => (
                  <tr key={department.id}>
                    <td className="font-semibold text-heading">{department.name}</td>
                    <td className="text-muted-foreground">{department.description || '–'}</td>
                    <td className="text-right whitespace-nowrap">
                      <Button size="sm" variant="outline" onClick={() => setManaging(department)}>
                        <Settings className="w-3.5 h-3.5" /> Manage
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {managing && (
        <Dialog open onClose={() => setManaging(null)} title={managing.name} className="max-w-xl">
          <div className="[&>section+section]:border-t [&>section+section]:border-border [&>section+section]:pt-4 space-y-4">
            <section>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">Divisions</h3>
              <DivisionsPanel scopeType="department" scopeId={managing.id} />
            </section>
            <section>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">Access</h3>
              <GrantsPanel scopeType="department" scopeId={managing.id} />
            </section>
            <section>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">Custom metadata fields</h3>
              <MetadataFieldsPanel scopeType="department" scopeId={managing.id} />
            </section>
            <section>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">Retention policy</h3>
              <RetentionPolicyPanel scopeType="department" scopeId={managing.id} />
            </section>
          </div>
        </Dialog>
      )}
    </div>
  )
}
