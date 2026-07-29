import { useEffect, useState } from 'react'
import { Select } from '@/components/ui/Input'
import { useDepartments, useDivisions, useProjects } from '@/hooks/useOrg'
import type { ScopeRef } from '@/types'

type ParentType = 'department' | 'project'

/** Lets the caller pick a Department or Project, then optionally narrow to
 * one of its Divisions. onChange always receives the final, exactly-one
 * scope node (department/project/division) that a document/grant attaches to. */
export function ScopePicker({ value, onChange }: { value: ScopeRef | null; onChange: (scope: ScopeRef | null) => void }) {
  const [parentType, setParentType] = useState<ParentType>('department')
  const [parentId, setParentId] = useState<string>('')

  // Sync from an externally-supplied value (e.g. a caller pre-filling a
  // default scope) — without this, the dropdowns silently show "Select…"
  // even though `value` (and therefore what actually gets submitted) is
  // already set, which is misleading rather than just cosmetic.
  useEffect(() => {
    if (!value || value.type === 'division') return // no parent info to resolve a division-only ref from
    setParentType(value.type)
    setParentId(value.id)
  }, [value])

  const { data: departments = [] } = useDepartments()
  const { data: projects = [] } = useProjects()
  const { data: divisions = [] } = useDivisions(
    parentType === 'department' ? { department_id: parentId } : { project_id: parentId },
  )

  function handleParentTypeChange(newType: ParentType) {
    setParentType(newType)
    setParentId('')
    onChange(null)
  }

  function handleParentIdChange(id: string) {
    setParentId(id)
    onChange(id ? { type: parentType, id } : null)
  }

  function handleDivisionChange(divisionId: string) {
    if (divisionId) {
      onChange({ type: 'division', id: divisionId })
    } else if (parentId) {
      onChange({ type: parentType, id: parentId })
    }
  }

  return (
    <div className="grid grid-cols-2 gap-2">
      <Select value={parentType} onChange={(e) => handleParentTypeChange(e.target.value as ParentType)}>
        <option value="department">Department</option>
        <option value="project">Project</option>
      </Select>
      <Select value={parentId} onChange={(e) => handleParentIdChange(e.target.value)}>
        <option value="">Select…</option>
        {(parentType === 'department' ? departments : projects).map((item) => (
          <option key={item.id} value={item.id}>
            {item.name}
          </option>
        ))}
      </Select>
      {parentId && divisions.length > 0 && (
        <Select className="col-span-2" value={value?.type === 'division' ? value.id : ''} onChange={(e) => handleDivisionChange(e.target.value)}>
          <option value="">(whole {parentType}, no specific division)</option>
          {divisions.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </Select>
      )}
    </div>
  )
}
