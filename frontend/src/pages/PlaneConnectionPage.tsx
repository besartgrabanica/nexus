import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, Plug, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { usePlaneConnection, usePlaneModules, usePlaneProjects } from '@/hooks/usePlane'
import { PageHeader } from '@/components/layout/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input, Select } from '@/components/ui/Input'
import { cn } from '@/lib/utils'
import { toast } from '@/store/toast'

/** Two-pill toggle, same pattern as DocumentSharePanel's person/team switch
 * and PlannerAssigneesPanel — "pick an existing X" vs. "create a new X". */
function ModeToggle({ mode, onChange }: { mode: 'existing' | 'create'; onChange: (m: 'existing' | 'create') => void }) {
  return (
    <div className="flex gap-1">
      <button
        type="button"
        onClick={() => onChange('existing')}
        className={cn(
          'text-xs px-2.5 py-1 rounded font-medium border transition-colors',
          mode === 'existing'
            ? 'bg-primary border-primary text-white'
            : 'border-border text-muted-foreground hover:bg-accent hover:text-heading',
        )}
      >
        Use existing
      </button>
      <button
        type="button"
        onClick={() => onChange('create')}
        className={cn(
          'text-xs px-2.5 py-1 rounded font-medium border transition-colors',
          mode === 'create'
            ? 'bg-primary border-primary text-white'
            : 'border-border text-muted-foreground hover:bg-accent hover:text-heading',
        )}
      >
        Create new
      </button>
    </div>
  )
}

function slugifyIdentifier(name: string): string {
  return name
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, '')
    .slice(0, 8) || 'PROJ'
}

export function PlaneConnectionPage() {
  const queryClient = useQueryClient()
  const { data: connection, isLoading } = usePlaneConnection()

  const [baseUrl, setBaseUrl] = useState('')
  const [workspaceSlug, setWorkspaceSlug] = useState('')
  const [apiToken, setApiToken] = useState('')

  const [projectMode, setProjectMode] = useState<'existing' | 'create'>('existing')
  const [selectedProjectId, setSelectedProjectId] = useState('')
  const [newProjectName, setNewProjectName] = useState('')
  const [newProjectIdentifier, setNewProjectIdentifier] = useState('')
  const [enableModules, setEnableModules] = useState(true)

  const [moduleMode, setModuleMode] = useState<'existing' | 'create'>('existing')
  const [selectedModuleId, setSelectedModuleId] = useState('')
  const [newModuleName, setNewModuleName] = useState('')
  // Purely local — "no module" is already a fully valid, unblocked backend
  // state (a push just lands the issue in the project). Modules are also an
  // optional per-project feature toggle in Plane itself, which a freshly
  // created project usually has off and Nexus can't turn on remotely — so
  // this step must never require a round trip to get past.
  const [moduleStepSkipped, setModuleStepSkipped] = useState(false)

  useEffect(() => {
    setModuleStepSkipped(false)
  }, [connection?.plane_project_id])

  const hasProject = Boolean(connection?.plane_project_id)
  const { data: projects = [], isLoading: projectsLoading } = usePlaneProjects(Boolean(connection) && !hasProject)
  const { data: modules = [], isLoading: modulesLoading } = usePlaneModules(hasProject)

  function invalidateConnection() {
    queryClient.invalidateQueries({ queryKey: ['plane-connection'] })
  }

  const connectMutation = useMutation({
    mutationFn: async () => api.post('/plane/connection', { base_url: baseUrl, workspace_slug: workspaceSlug, api_token: apiToken }),
    onSuccess: () => {
      toast('Connected to Plane')
      setApiToken('')
      invalidateConnection()
    },
    onError: () => toast('Could not connect — check the URL, workspace slug, and token.', 'destructive'),
  })

  const disconnectMutation = useMutation({
    mutationFn: async () => api.delete('/plane/connection'),
    onSuccess: () => {
      toast('Disconnected from Plane')
      invalidateConnection()
    },
  })

  const selectProjectMutation = useMutation({
    mutationFn: async () => {
      const project = projects.find((p) => p.id === selectedProjectId)
      return api.put('/plane/connection/project', { plane_project_id: selectedProjectId, plane_project_name: project?.name ?? '' })
    },
    onSuccess: () => {
      toast('Project connected')
      invalidateConnection()
    },
    onError: () => toast('Could not select that project.', 'destructive'),
  })

  const createProjectMutation = useMutation({
    mutationFn: async () =>
      api.post('/plane/connection/projects', { name: newProjectName, identifier: newProjectIdentifier, enable_modules: enableModules }),
    onSuccess: () => {
      toast('Plane project created')
      setNewProjectName('')
      setNewProjectIdentifier('')
      invalidateConnection()
    },
    onError: () => toast('Could not create the project — the identifier may already be in use.', 'destructive'),
  })

  const clearProjectMutation = useMutation({
    mutationFn: async () => api.delete('/plane/connection/project'),
    onSuccess: invalidateConnection,
  })

  const clearModuleMutation = useMutation({
    mutationFn: async () => api.delete('/plane/connection/module'),
    onSuccess: invalidateConnection,
  })

  const selectModuleMutation = useMutation({
    mutationFn: async () => {
      const module = modules.find((m) => m.id === selectedModuleId)
      return api.put('/plane/connection/module', { plane_module_id: selectedModuleId, plane_module_name: module?.name ?? '' })
    },
    onSuccess: () => {
      toast('Module connected')
      invalidateConnection()
    },
  })

  const createModuleMutation = useMutation({
    mutationFn: async () => api.post('/plane/connection/modules', { name: newModuleName }),
    onSuccess: () => {
      toast('Plane module created')
      setNewModuleName('')
      invalidateConnection()
    },
    onError: (err: any) => toast(err?.response?.data?.detail ?? 'Could not create the module.', 'destructive'),
  })

  if (isLoading) {
    return (
      <div className="text-muted-foreground">
        <PageHeader title="Connect Plane" />
        Loading…
      </div>
    )
  }

  return (
    <div className="max-w-3xl">
      <PageHeader title="Connect Plane" />
      <p className="page-lead">
        A private connection to your own Plane account — only you can see or use it. Pushing a Planner task creates or
        updates an issue in the project (and module, if set) you connect below.
      </p>

      {!connection ? (
        <Card>
          <CardHeader>
            <CardTitle>
              <Plug className="w-4 h-4 text-muted-foreground" /> Connect your Plane account
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                connectMutation.mutate()
              }}
              className="space-y-3"
            >
              <div>
                <div className="form-label">Plane URL</div>
                <Input placeholder="https://plane.example.com" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} required />
              </div>
              <div>
                <div className="form-label">Workspace slug</div>
                <Input placeholder="your-workspace" value={workspaceSlug} onChange={(e) => setWorkspaceSlug(e.target.value)} required />
              </div>
              <div>
                <div className="form-label">API token</div>
                <Input
                  type="password"
                  placeholder="plane_api_…"
                  value={apiToken}
                  onChange={(e) => setApiToken(e.target.value)}
                  required
                />
                <p className="text-xs text-muted-foreground mt-1">
                  From Plane: Profile Settings → API Tokens. Stored encrypted, never shown again after this.
                </p>
              </div>
              <Button type="submit" loading={connectMutation.isPending}>
                <Plug className="w-4 h-4" /> Connect
              </Button>
            </form>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>
                Connection <Badge dot variant="success" className="ml-1">Connected</Badge>
              </CardTitle>
              <Button variant="secondary" size="sm" onClick={() => disconnectMutation.mutate()} loading={disconnectMutation.isPending}>
                <Trash2 className="w-3.5 h-3.5" /> Disconnect
              </Button>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-[8rem_minmax(0,1fr)] gap-x-3 gap-y-2">
                <dt className="font-semibold text-muted-foreground">Instance</dt>
                <dd className="break-all">{connection.base_url}</dd>
                <dt className="font-semibold text-muted-foreground">Workspace</dt>
                <dd className="break-all">{connection.workspace_slug}</dd>
              </dl>
            </CardContent>
          </Card>

          {!hasProject ? (
            <Card>
              <CardHeader>
                <CardTitle>Choose a Plane project</CardTitle>
                <ModeToggle mode={projectMode} onChange={setProjectMode} />
              </CardHeader>
              <CardContent>
                {projectMode === 'existing' ? (
                  <div className="flex gap-2">
                    <Select value={selectedProjectId} onChange={(e) => setSelectedProjectId(e.target.value)} className="flex-1">
                      <option value="">{projectsLoading ? 'Loading…' : 'Select a project…'}</option>
                      {projects.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </Select>
                    <Button
                      disabled={!selectedProjectId}
                      loading={selectProjectMutation.isPending}
                      onClick={() => selectProjectMutation.mutate()}
                    >
                      Use this project
                    </Button>
                  </div>
                ) : (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault()
                      createProjectMutation.mutate()
                    }}
                    className="space-y-2"
                  >
                    <Input
                      placeholder="Project name"
                      value={newProjectName}
                      onChange={(e) => {
                        setNewProjectName(e.target.value)
                        if (!newProjectIdentifier) setNewProjectIdentifier(slugifyIdentifier(e.target.value))
                      }}
                      required
                    />
                    <Input
                      placeholder="Identifier (short code, e.g. NEXUS)"
                      value={newProjectIdentifier}
                      onChange={(e) => setNewProjectIdentifier(e.target.value.toUpperCase())}
                      required
                    />
                    <label className="flex items-center gap-2 text-sm cursor-pointer">
                      <input type="checkbox" checked={enableModules} onChange={(e) => setEnableModules(e.target.checked)} />
                      Enable Modules for this project
                    </label>
                    <Button type="submit" loading={createProjectMutation.isPending}>
                      Create project in Plane
                    </Button>
                  </form>
                )}
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Project</CardTitle>
                <Button variant="secondary" size="sm" onClick={() => clearProjectMutation.mutate()} loading={clearProjectMutation.isPending}>
                  Change
                </Button>
              </CardHeader>
              <CardContent className="font-semibold text-heading">{connection.plane_project_name}</CardContent>
            </Card>
          )}

          {hasProject && !connection.plane_module_id && moduleStepSkipped && (
            <Card>
              <CardContent className="flex items-center justify-between gap-3 py-3">
                <span className="text-muted-foreground">No module set — pushed tasks land directly in the project.</span>
                <Button variant="secondary" size="sm" onClick={() => setModuleStepSkipped(false)}>
                  Add a module
                </Button>
              </CardContent>
            </Card>
          )}

          {hasProject && !connection.plane_module_id && !moduleStepSkipped && (
            <Card>
              <CardHeader>
                <CardTitle>Choose a module (optional)</CardTitle>
                <ModeToggle mode={moduleMode} onChange={setModuleMode} />
              </CardHeader>
              <CardContent>
                {moduleMode === 'existing' ? (
                  <div className="flex gap-2">
                    <Select value={selectedModuleId} onChange={(e) => setSelectedModuleId(e.target.value)} className="flex-1">
                      <option value="">{modulesLoading ? 'Loading…' : 'Select a module…'}</option>
                      {modules.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name}
                        </option>
                      ))}
                    </Select>
                    <Button
                      disabled={!selectedModuleId}
                      loading={selectModuleMutation.isPending}
                      onClick={() => selectModuleMutation.mutate()}
                    >
                      Use this module
                    </Button>
                  </div>
                ) : (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault()
                      createModuleMutation.mutate()
                    }}
                    className="flex gap-2"
                  >
                    <Input
                      placeholder="Module name"
                      value={newModuleName}
                      onChange={(e) => setNewModuleName(e.target.value)}
                      className="flex-1"
                      required
                    />
                    <Button type="submit" loading={createModuleMutation.isPending}>
                      Create module
                    </Button>
                  </form>
                )}
                <div className="flex items-center justify-between gap-3 mt-3">
                  <p className="text-xs text-muted-foreground">
                    A module just groups pushed tasks further — not every Plane project has it enabled.
                  </p>
                  <Button type="button" variant="ghost" size="sm" onClick={() => setModuleStepSkipped(true)}>
                    Skip for now
                  </Button>
                </div>
              </CardContent>
            </Card>
          )}

          {hasProject && connection.plane_module_id && (
            <Card>
              <CardHeader>
                <CardTitle>Module</CardTitle>
                <Button variant="secondary" size="sm" onClick={() => clearModuleMutation.mutate()} loading={clearModuleMutation.isPending}>
                  Remove
                </Button>
              </CardHeader>
              <CardContent className="font-semibold text-heading flex items-center gap-1.5">
                {connection.plane_module_name}
                <a
                  href={`${connection.base_url}/${connection.workspace_slug}/projects/${connection.plane_project_id}/modules/${connection.plane_module_id}/`}
                  target="_blank"
                  rel="noreferrer"
                  className="text-muted-foreground hover:text-heading"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  )
}
