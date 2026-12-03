import { PageHeader } from '@/components/layout/PageHeader'
import { useState } from 'react'
import { Building2, Briefcase, Plus } from 'lucide-react'
import { useDepartments, useProjects } from '@/hooks/useOrg'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { UploadDialog } from '@/components/documents/UploadDialog'
import { ScopedDocumentExplorer } from '@/components/documents/ScopedDocumentExplorer'
import type { ScopeRef } from '@/types'

export function HomePage() {
  const [scope, setScope] = useState<ScopeRef | null>(null)
  const [currentFolderId, setCurrentFolderId] = useState<string | null>(null)
  const [uploadOpen, setUploadOpen] = useState(false)

  const { data: departments = [] } = useDepartments()
  const { data: projects = [] } = useProjects()

  function enterScope(newScope: ScopeRef) {
    setScope(newScope)
    setCurrentFolderId(null)
  }

  function exitScope() {
    setScope(null)
    setCurrentFolderId(null)
  }

  const scopeName = scope
    ? (scope.type === 'department' ? departments : projects).find((s) => s.id === scope.id)?.name
    : null

  return (
    <div>
      {scope ? (
        <PageHeader
          title={scopeName ?? '…'}
          documentTitle={scopeName ?? 'Home'}
          parents={[{ label: 'Home' }]}
          actions={
            <Button onClick={() => setUploadOpen(true)}>
              <Plus className="w-4 h-4" /> Upload
            </Button>
          }
        />
      ) : (
        <PageHeader title="Home" />
      )}

      {scope ? (
        <ScopedDocumentExplorer
          scope={scope}
          currentFolderId={currentFolderId}
          onFolderChange={setCurrentFolderId}
          onExitScope={exitScope}
        />
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6 gap-4">
          {departments.map((d) => (
            <Card
              key={d.id}
              className="p-5 cursor-pointer transition-colors hover:border-primary flex flex-col items-center text-center gap-2"
              onClick={() => enterScope({ type: 'department', id: d.id })}
            >
              <Building2 className="w-8 h-8 text-primary" />
              <span className="font-semibold text-heading">{d.name}</span>
              <span className="tag-chip">Department</span>
            </Card>
          ))}
          {projects.map((p) => (
            <Card
              key={p.id}
              className="p-5 cursor-pointer transition-colors hover:border-primary flex flex-col items-center text-center gap-2"
              onClick={() => enterScope({ type: 'project', id: p.id })}
            >
              <Briefcase className="w-8 h-8 text-primary" />
              <span className="font-semibold text-heading">{p.name}</span>
              <span className="tag-chip">Project</span>
            </Card>
          ))}
          {departments.length === 0 && projects.length === 0 && (
            <Card className="col-span-full empty-state">No departments or projects yet.</Card>
          )}
        </div>
      )}

      {scope && (
        <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} defaultScope={scope} defaultFolderId={currentFolderId} />
      )}
    </div>
  )
}
