import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Settings } from 'lucide-react'
import api from '@/lib/api'
import { isAdministrator } from '@/lib/roles'
import { useAuthStore } from '@/store/auth'
import { useDepartments, useProjects } from '@/hooks/useOrg'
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
    <div>
      <PageHeader title="Projects" />

      {isAdministrator(user) && (
        <Card className="mb-4">
          <CardHeader>
            <CardTitle>
              <Plus className="w-4 h-4 text-muted-foreground" /> New project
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
                placeholder="New project name…"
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
        ) : projects.length === 0 ? (
          <div className="empty-state">No projects yet.</div>
        ) : (
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Departments</th>
                  <th>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {projects.map((project) => (
                  <tr key={project.id}>
                    <td className="font-semibold text-heading">{project.name}</td>
                    <td>
                      <div className="flex flex-wrap gap-1">
                        {project.department_ids.map((id) => (
                          <span key={id} className="tag-chip">
                            {departmentsById[id]?.name ?? id}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="text-right whitespace-nowrap">
                      <Button size="sm" variant="outline" onClick={() => setManaging(project)}>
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
              <DivisionsPanel scopeType="project" scopeId={managing.id} />
            </section>
            <section>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">Access</h3>
              <GrantsPanel scopeType="project" scopeId={managing.id} />
            </section>
            <section>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">Custom metadata fields</h3>
              <MetadataFieldsPanel scopeType="project" scopeId={managing.id} />
            </section>
            <section>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">Retention policy</h3>
              <RetentionPolicyPanel scopeType="project" scopeId={managing.id} />
            </section>
          </div>
        </Dialog>
      )}
    </div>
  )
}
