import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import type { AxiosError } from 'axios'
import { Plus, X } from 'lucide-react'
import api from '@/lib/api'
import { useDepartments, useDivisions, useProjects } from '@/hooks/useOrg'
import { useTeams } from '@/hooks/useTeams'
import { PLATFORM_ROLES, PLATFORM_ROLE_HINT, PLATFORM_ROLE_LABEL, ROLES, ROLE_HINT, ROLE_LABEL } from '@/lib/roles'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { Input, Select } from '@/components/ui/Input'
import { toast } from '@/store/toast'
import type { Department, GrantRole, PlatformRole, Project } from '@/types'

interface Row {
  key: number
  unit: string // "department:<id>" | "project:<id>" | ""
  division: string
  role: GrantRole
}

let nextKey = 1
const emptyRow = (role: GrantRole): Row => ({ key: nextKey++, unit: '', division: '', role })

function problemText(error: unknown): string {
  const detail = (error as AxiosError<{ detail?: unknown }>).response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const message = (detail[0] as { msg?: string } | undefined)?.msg
    return message ? message.replace(/^Value error, /, '') : 'Please check what you entered.'
  }
  return 'The invitation could not be sent. Please try again.'
}

function UnitRow({
  row,
  roles,
  departments,
  projects,
  taken,
  onChange,
  onRemove,
}: {
  row: Row
  roles: GrantRole[]
  departments: Department[]
  projects: Project[]
  taken: Set<string>
  onChange: (patch: Partial<Row>) => void
  onRemove: () => void
}) {
  const [unitKind, unitId] = row.unit ? row.unit.split(':') : ['', '']
  const { data: divisions = [] } = useDivisions(
    unitKind === 'department' ? { department_id: unitId } : unitKind === 'project' ? { project_id: unitId } : {},
  )
  const free = (value: string) => value === row.unit || !taken.has(value)
  return (
    <div className="grid gap-2 sm:grid-cols-[1fr_11rem_auto] items-start">
      <div>
        <Select aria-label="Department or project" value={row.unit} onChange={(e) => onChange({ unit: e.target.value, division: '' })}>
          <option value="">Choose a department or project…</option>
          {departments.length > 0 && (
            <optgroup label="Departments">
              {departments.map((item) => (
                <option key={item.id} value={`department:${item.id}`} disabled={!free(`department:${item.id}`)}>
                  {item.name}
                </option>
              ))}
            </optgroup>
          )}
          {projects.length > 0 && (
            <optgroup label="Projects">
              {projects.map((item) => (
                <option key={item.id} value={`project:${item.id}`} disabled={!free(`project:${item.id}`)}>
                  {item.name}
                </option>
              ))}
            </optgroup>
          )}
        </Select>
        {row.unit && divisions.length > 0 && (
          <Select className="mt-1.5" aria-label="Division" value={row.division} onChange={(e) => onChange({ division: e.target.value })}>
            <option value="">The whole {unitKind}</option>
            {divisions.map((item) => (
              <option key={item.id} value={item.id}>
                Only division: {item.name}
              </option>
            ))}
          </Select>
        )}
      </div>
      <div>
        <Select aria-label="Role there" value={row.role} onChange={(e) => onChange({ role: e.target.value as GrantRole })}>
          {roles.map((item) => (
            <option key={item} value={item}>
              {ROLE_LABEL[item]}
            </option>
          ))}
        </Select>
        <p className="mt-1 text-xs text-muted-foreground">{ROLE_HINT[row.role]}</p>
      </div>
      <Button type="button" variant="outline" size="sm" className="mt-1" onClick={onRemove} aria-label="Remove this role">
        <X className="w-3.5 h-3.5" aria-hidden />
      </Button>
    </div>
  )
}

/** Invite someone by e-mail and decide everything they start with: a
 * tool-wide role, a role in each department or project, and teams. */
export function InviteUserDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { data: departments = [] } = useDepartments()
  const { data: projects = [] } = useProjects()
  const { data: teams = [] } = useTeams()
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [platformRole, setPlatformRole] = useState<PlatformRole>('member')
  const [rows, setRows] = useState<Row[]>([])
  const [teamIds, setTeamIds] = useState<string[]>([])
  const [problem, setProblem] = useState<string | null>(null)

  const isAdmin = platformRole === 'administrator'
  // An Auditor reads everything already, so only roles that allow more are worth adding.
  const roles = platformRole === 'auditor' ? ROLES.filter((role) => role !== 'reader') : ROLES
  const firstRole = roles[0]
  const filled = rows.filter((row) => row.unit)
  const taken = new Set(rows.filter((row) => !row.division).map((row) => row.unit))
  const noUnits = departments.length === 0 && projects.length === 0

  const close = () => {
    setEmail('')
    setFullName('')
    setPlatformRole('member')
    setRows([])
    setTeamIds([])
    setProblem(null)
    onClose()
  }

  const changePlatformRole = (value: PlatformRole) => {
    setPlatformRole(value)
    if (value === 'auditor') setRows((current) => current.map((row) => (row.role === 'reader' ? { ...row, role: 'author' } : row)))
  }

  const invite = useMutation({
    mutationFn: async () =>
      api.post('/invitations', {
        email: email.trim(),
        full_name: fullName.trim() || undefined,
        platform_role: platformRole,
        assignments: isAdmin
          ? []
          : filled.map((row) => {
              const [kind, id] = row.unit.split(':')
              return row.division ? { division_id: row.division, role: row.role } : { [`${kind}_id`]: id, role: row.role }
            }),
        team_ids: isAdmin ? [] : teamIds,
      }),
    onSuccess: () => {
      toast(`Invitation sent to ${email.trim()}`)
      close()
    },
    onError: (error) => setProblem(problemText(error)),
  })

  const hasSomething = platformRole !== 'member' || filled.length > 0 || teamIds.length > 0
  const ready = email.trim() !== '' && hasSomething

  return (
    <Dialog open={open} onClose={close} title="Invite someone" className="max-w-2xl">
      <form
        className="space-y-5 text-sm"
        onSubmit={(e) => {
          e.preventDefault()
          setProblem(null)
          if (ready) invite.mutate()
        }}
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="form-label" htmlFor="invite-email">
              E-mail address
            </label>
            <Input id="invite-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
          </div>
          <div>
            <label className="form-label" htmlFor="invite-name">
              Name <span className="font-normal text-muted-foreground">(optional)</span>
            </label>
            <Input id="invite-name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </div>
        </div>

        <div>
          <label className="form-label" htmlFor="invite-platform-role">
            Across the whole tool
          </label>
          <Select
            id="invite-platform-role"
            className="sm:w-64"
            value={platformRole}
            onChange={(e) => changePlatformRole(e.target.value as PlatformRole)}
          >
            {PLATFORM_ROLES.map((role) => (
              <option key={role} value={role}>
                {PLATFORM_ROLE_LABEL[role]}
              </option>
            ))}
          </Select>
          <p className="mt-1 text-muted-foreground">{PLATFORM_ROLE_HINT[platformRole]}</p>
        </div>

        {isAdmin ? (
          <Alert variant="info">
            An Administrator already manages every department, project and team, so there is nothing more to choose
            here.
          </Alert>
        ) : (
          <>
            <div>
              <div className="form-label">In departments and projects</div>
              {platformRole === 'auditor' && (
                <p className="mb-2 text-muted-foreground">
                  An Auditor can already read everything. Add a department or project only where they should also be
                  able to add or change things.
                </p>
              )}
              {noUnits ? (
                <p className="text-muted-foreground">There are no departments or projects yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {rows.map((row) => (
                    <UnitRow
                      key={row.key}
                      row={row}
                      roles={roles}
                      departments={departments}
                      projects={projects}
                      taken={taken}
                      onChange={(patch) => setRows((current) => current.map((r) => (r.key === row.key ? { ...r, ...patch } : r)))}
                      onRemove={() => setRows((current) => current.filter((r) => r.key !== row.key))}
                    />
                  ))}
                  <Button type="button" variant="outline" size="sm" onClick={() => setRows((current) => [...current, emptyRow(firstRole)])}>
                    <Plus className="w-3.5 h-3.5" aria-hidden /> {rows.length === 0 ? 'Add a department or project' : 'Add another'}
                  </Button>
                </div>
              )}
            </div>

            {teams.length > 0 && (
              <div>
                <div className="form-label">Teams</div>
                <p className="mb-2 text-muted-foreground">
                  A team has no roles of its own: its members get whatever has been shared with the team.
                </p>
                <div className="flex flex-wrap gap-x-5 gap-y-1.5">
                  {teams.map((team) => (
                    <label key={team.id} className="inline-flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={teamIds.includes(team.id)}
                        onChange={(e) =>
                          setTeamIds((current) => (e.target.checked ? [...current, team.id] : current.filter((id) => id !== team.id)))
                        }
                      />
                      {team.name}
                    </label>
                  ))}
                </div>
              </div>
            )}
          </>
        )}

        {!hasSomething && (
          <p className="text-muted-foreground">Choose a tool-wide role, or at least one department, project or team.</p>
        )}
        {problem && <Alert variant="danger">{problem}</Alert>}
        <div className="flex items-center justify-between gap-3">
          <span className="text-muted-foreground">They get an e-mail with a link to set their password.</span>
          <span className="flex gap-2">
            <Button type="button" variant="outline" onClick={close}>
              Cancel
            </Button>
            <Button type="submit" disabled={!ready || invite.isPending}>
              {invite.isPending ? 'Sending…' : 'Send invitation'}
            </Button>
          </span>
        </div>
      </form>
    </Dialog>
  )
}
