import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { BookOpen, ChevronDown, ChevronRight, FileText, Folder as FolderIcon } from 'lucide-react'
import api from '@/lib/api'
import { useDepartments, useDivisions, useProjects } from '@/hooks/useOrg'
import { RestrictedBadge } from '@/components/access/AccessPanel'
import { PageHeader } from '@/components/layout/PageHeader'
import { Alert } from '@/components/ui/Alert'
import { Card, CardContent } from '@/components/ui/Card'
import type { AccessKind } from '@/types'

interface DirectoryEntry {
  kind: AccessKind
  id: string
  name: string
  restricted: boolean
  has_children: boolean
}

type Params = Record<string, string>

const ICON: Record<AccessKind, typeof FileText> = { folder: FolderIcon, document: FileText, page: BookOpen }

function useDirectory(params: Params | null) {
  return useQuery({
    queryKey: ['access-directory', params],
    queryFn: async () => (await api.get<DirectoryEntry[]>('/access/directory', { params: params ?? {} })).data,
    enabled: params !== null,
  })
}

function Level({ params, depth }: { params: Params; depth: number }) {
  const { data: entries = [], isLoading, error } = useDirectory(params)
  if (isLoading) return <div className="py-1.5 text-sm text-muted-foreground" style={{ paddingLeft: depth * 20 + 26 }}>Loading…</div>
  if (error) return <div className="py-1.5 text-sm text-danger" style={{ paddingLeft: depth * 20 + 26 }}>Could not load this level.</div>
  if (entries.length === 0) {
    return <div className="py-1.5 text-sm text-muted-foreground" style={{ paddingLeft: depth * 20 + 26 }}>Nothing here yet.</div>
  }
  return (
    <>
      {entries.map((entry) => (
        <Row key={`${entry.kind}-${entry.id}`} entry={entry} depth={depth} />
      ))}
    </>
  )
}

function Row({ entry, depth }: { entry: DirectoryEntry; depth: number }) {
  const [open, setOpen] = useState(false)
  const Icon = ICON[entry.kind]
  return (
    <>
      <div className="flex items-center gap-2 py-1.5 border-b border-border last:border-b-0" style={{ paddingLeft: depth * 20 }}>
        {entry.has_children ? (
          <button
            type="button"
            onClick={() => setOpen((value) => !value)}
            className="w-5 h-5 inline-flex items-center justify-center rounded text-muted-foreground hover:text-heading"
            aria-label={open ? `Close ${entry.name}` : `Open ${entry.name}`}
            aria-expanded={open}
          >
            {open ? <ChevronDown className="w-4 h-4" aria-hidden /> : <ChevronRight className="w-4 h-4" aria-hidden />}
          </button>
        ) : (
          <span className="w-5" />
        )}
        <Icon className="w-4 h-4 text-muted-foreground shrink-0" aria-hidden />
        <span className="text-sm text-heading truncate">{entry.name}</span>
        {entry.restricted && <RestrictedBadge kind={entry.kind} label />}
        <Link to={`/access/${entry.kind}/${entry.id}`} className="ml-auto text-sm text-primary hover:underline whitespace-nowrap">
          Manage access
        </Link>
      </div>
      {open && <Level params={entry.kind === 'page' ? { page_id: entry.id } : { folder_id: entry.id }} depth={depth + 1} />}
    </>
  )
}

/** Administrators decide who gets into every folder, file and wiki page,
 * but can't open any of them. This is how they find one: names only. */
export function AccessDirectoryPage() {
  const { data: departments = [] } = useDepartments()
  const { data: projects = [] } = useProjects()
  const [unit, setUnit] = useState('')
  const [division, setDivision] = useState('')
  const [unitKind, unitId] = unit ? unit.split(':') : ['', '']
  const { data: divisions = [] } = useDivisions(
    unitKind === 'department' ? { department_id: unitId } : unitKind === 'project' ? { project_id: unitId } : {},
  )
  const params: Params | null = division ? { division_id: division } : unit ? { [`${unitKind}_id`]: unitId } : null

  return (
    <div>
      <PageHeader title="Folders, files and pages" parents={[{ label: 'Access' }]} />
      <p className="page-lead">
        Find a folder, file or wiki page to change who has access to it. You see names only — as an Administrator you
        can't open the content itself.
      </p>
      <div className="filter-bar">
        <label className="form-label mb-0" htmlFor="directory-unit">
          Look in
        </label>
        <select
          id="directory-unit"
          className="form-control w-auto"
          value={unit}
          onChange={(event) => {
            setUnit(event.target.value)
            setDivision('')
          }}
        >
          <option value="">Choose a department or project…</option>
          {departments.length > 0 && (
            <optgroup label="Departments">
              {departments.map((item) => (
                <option key={item.id} value={`department:${item.id}`}>
                  {item.name}
                </option>
              ))}
            </optgroup>
          )}
          {projects.length > 0 && (
            <optgroup label="Projects">
              {projects.map((item) => (
                <option key={item.id} value={`project:${item.id}`}>
                  {item.name}
                </option>
              ))}
            </optgroup>
          )}
        </select>
        {unit && divisions.length > 0 && (
          <select
            className="form-control w-auto"
            value={division}
            onChange={(event) => setDivision(event.target.value)}
            aria-label="Division"
          >
            <option value="">Top level (not a division)</option>
            {divisions.map((item) => (
              <option key={item.id} value={item.id}>
                Division: {item.name}
              </option>
            ))}
          </select>
        )}
      </div>
      {params === null ? (
        <Alert variant="info">Choose a department or project to see what is in it.</Alert>
      ) : (
        <Card className="max-w-3xl">
          <CardContent>
            <Level key={JSON.stringify(params)} params={params} depth={0} />
          </CardContent>
        </Card>
      )}
    </div>
  )
}
