import { ChevronRight } from 'lucide-react'
import { useFolderBreadcrumb } from '@/hooks/useFolders'

export function Breadcrumb({ folderId, onNavigate }: { folderId: string | null; onNavigate: (folderId: string | null) => void }) {
  const { data: trail = [] } = useFolderBreadcrumb(folderId)

  return (
    <div className="flex items-center gap-1 text-sm text-muted-foreground mb-3 flex-wrap">
      <button onClick={() => onNavigate(null)} className="hover:text-foreground hover:underline">
        All documents
      </button>
      {trail.map((entry) => (
        <span key={entry.id} className="flex items-center gap-1">
          <ChevronRight className="w-3.5 h-3.5" />
          <button
            onClick={() => onNavigate(entry.id)}
            className="hover:text-foreground hover:underline last:text-foreground last:font-medium"
          >
            {entry.name}
          </button>
        </span>
      ))}
    </div>
  )
}
