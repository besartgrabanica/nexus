import { Link } from 'react-router-dom'
import { ChevronDown, ChevronRight, FileText, Plus } from 'lucide-react'
import type { WikiTreeNode } from '@/lib/wiki'
import { useWikiTreeStore } from '@/store/wikiTree'
import { cn } from '@/lib/utils'

export function WikiTree({
  nodes,
  activeId,
  onAddChild,
  depth = 0,
}: {
  nodes: WikiTreeNode[]
  activeId?: string
  /** Shown as a hover "+" on each row when provided (i.e. the user can edit). */
  onAddChild?: (parentId: string) => void
  depth?: number
}) {
  const collapsed = useWikiTreeStore((s) => s.collapsed)
  const toggle = useWikiTreeStore((s) => s.toggle)

  return (
    <ul>
      {nodes.map((node) => {
        const hasChildren = node.children.length > 0
        const isCollapsed = Boolean(collapsed[node.id])
        const isActive = node.id === activeId
        return (
          <li key={node.id}>
            <div
              className={cn(
                'group flex items-center gap-1 rounded-md pr-1 text-[0.84rem]',
                isActive
                  ? 'bg-primary-light text-heading font-semibold shadow-[inset_2px_0_0_var(--primary)]'
                  : 'text-foreground hover:bg-accent',
              )}
              style={{ paddingLeft: `${depth * 14 + 4}px` }}
            >
              {hasChildren ? (
                <button
                  type="button"
                  onClick={() => toggle(node.id)}
                  className="p-0.5 text-muted-foreground hover:text-foreground shrink-0"
                  aria-label={isCollapsed ? `Expand ${node.title}` : `Collapse ${node.title}`}
                >
                  {isCollapsed ? <ChevronRight className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                </button>
              ) : (
                <FileText className="w-3.5 h-3.5 m-0.5 text-muted-foreground shrink-0" />
              )}
              <Link to={`/wiki/${node.id}`} className="flex-1 min-w-0 truncate py-1.5" title={node.title}>
                {node.title}
              </Link>
              {onAddChild && (
                <button
                  type="button"
                  onClick={() => onAddChild(node.id)}
                  className="p-0.5 rounded text-muted-foreground opacity-0 group-hover:opacity-100 focus:opacity-100 hover:text-primary shrink-0"
                  title={`Add a page under "${node.title}"`}
                  aria-label={`Add a page under ${node.title}`}
                >
                  <Plus className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
            {hasChildren && !isCollapsed && (
              <WikiTree nodes={node.children} activeId={activeId} onAddChild={onAddChild} depth={depth + 1} />
            )}
          </li>
        )
      })}
    </ul>
  )
}
