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
    <div className="p-6 max-w-7xl">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">{scope ? (scopeName ?? 'Home') : 'Home'}</h1>
        {scope && (
          <Button onClick={() => setUploadOpen(true)}>
            <Plus className="w-4 h-4" /> Upload
          </Button>
        )}
      </div>

      {scope ? (
        <ScopedDocumentExplorer
          scope={scope}
          currentFolderId={currentFolderId}
          onFolderChange={setCurrentFolderId}
          onExitScope={exitScope}
        />
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {departments.map((d) => (
            <Card
              key={d.id}
              className="p-5 cursor-pointer hover:border-primary flex flex-col items-center text-center gap-2"
              onClick={() => enterScope({ type: 'department', id: d.id })}
            >
              <Building2 className="w-8 h-8 text-primary" />
              <span className="text-sm font-medium">{d.name}</span>
            </Card>
          ))}
          {projects.map((p) => (
            <Card
              key={p.id}
              className="p-5 cursor-pointer hover:border-primary flex flex-col items-center text-center gap-2"
              onClick={() => enterScope({ type: 'project', id: p.id })}
            >
              <Briefcase className="w-8 h-8 text-primary" />
              <span className="text-sm font-medium">{p.name}</span>
            </Card>
          ))}
          {departments.length === 0 && projects.length === 0 && (
            <div className="col-span-full p-8 text-center text-sm text-muted-foreground">
              No departments or projects yet.
            </div>
          )}
        </div>
      )}

      {scope && (
        <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} defaultScope={scope} defaultFolderId={currentFolderId} />
      )}
    </div>
  )
}
