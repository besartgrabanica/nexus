import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Settings } from 'lucide-react'
import api from '@/lib/api'
import { useAuthStore } from '@/store/auth'
import { useDepartments, useProjects } from '@/hooks/useOrg'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Dialog } from '@/components/ui/Dialog'
import { Badge } from '@/components/ui/Badge'
import { DivisionsPanel } from '@/components/org/DivisionsPanel'
import { GrantsPanel } from '@/components/org/GrantsPanel'
import { MetadataFieldsPanel } from '@/components/org/MetadataFieldsPanel'
import { RetentionPolicyPanel } from '@/components/org/RetentionPolicyPanel'
import { toast } from '@/store/toast'
import type { Project } from '@/types'

export function ProjectsPage() {
  const user = useAuthStore((s) => s.user)
  const queryClient = useQueryClient()
  const { data: projects = [], isLoading } = useProjects()
  const { data: departments = [] } = useDepartments()
  const [newName, setNewName] = useState('')
  const [managing, setManaging] = useState<Project | null>(null)

  const departmentsById = Object.fromEntries(departments.map((d) => [d.id, d]))

  const createMutation = useMutation({
    mutationFn: async () => api.post('/projects', { name: newName }),
    onSuccess: () => {
      toast('Project created — filed under Operations by default')
      setNewName('')
      queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
    onError: () => toast('Could not create project.', 'destructive'),
  })

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <h1 className="text-xl font-bold mb-6">Projects</h1>

      {user?.is_superadmin && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            createMutation.mutate()
          }}
          className="flex gap-2 mb-4"
        >
          <Input placeholder="New project name…" value={newName} onChange={(e) => setNewName(e.target.value)} required />
          <Button type="submit" loading={createMutation.isPending}>
            <Plus className="w-4 h-4" /> Create
          </Button>
        </form>
      )}

      <Card>
        {isLoading ? (
          <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
        ) : (
          <ul>
            {projects.map((project) => (
              <li key={project.id} className="flex items-center justify-between px-5 py-3 border-b border-border last:border-0">
                <div>
                  <div className="font-medium text-sm">{project.name}</div>
                  <div className="flex gap-1 mt-1">
                    {project.department_ids.map((id) => (
                      <Badge key={id} variant="muted">
                        {departmentsById[id]?.name ?? id}
                      </Badge>
                    ))}
                  </div>
                </div>
                <Button size="sm" variant="outline" onClick={() => setManaging(project)}>
                  <Settings className="w-3.5 h-3.5" /> Manage
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {managing && (
        <Dialog open onClose={() => setManaging(null)} title={managing.name} className="max-w-xl">
          <div className="space-y-6">
            <section>
              <h3 className="text-xs font-bold uppercase text-muted-foreground mb-2">Divisions</h3>
              <DivisionsPanel scopeType="project" scopeId={managing.id} />
            </section>
            <section>
              <h3 className="text-xs font-bold uppercase text-muted-foreground mb-2">Access</h3>
              <GrantsPanel scopeType="project" scopeId={managing.id} />
            </section>
            <section>
              <h3 className="text-xs font-bold uppercase text-muted-foreground mb-2">Custom metadata fields</h3>
              <MetadataFieldsPanel scopeType="project" scopeId={managing.id} />
            </section>
            <section>
              <h3 className="text-xs font-bold uppercase text-muted-foreground mb-2">Retention policy</h3>
              <RetentionPolicyPanel scopeType="project" scopeId={managing.id} />
            </section>
          </div>
        </Dialog>
      )}
    </div>
  )
}
