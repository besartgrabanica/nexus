import { useMemo, useState } from 'react'
import { ChevronRight, ChevronDown, Folder as FolderIcon, FolderOpen, FolderPlus, Lock } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Folder } from '@/types'

const DOCUMENT_DND_TYPE = 'application/x-nexus-document'
const FOLDER_DND_TYPE = 'application/x-nexus-folder'

interface FolderTreeProps {
  folders: Folder[]
  selectedFolderId: string | null
  onSelect: (folderId: string | null) => void
  onMoveFolder: (folderId: string, newParentId: string | null) => void
  onMoveDocument: (documentId: string, folderId: string | null) => void
  onCreateFolder: (parentFolderId: string | null) => void
}

interface TreeNode {
  folder: Folder
  children: TreeNode[]
}

function buildTree(folders: Folder[]): TreeNode[] {
  const byParent = new Map<string | null, Folder[]>()
  // A folder whose parent isn't in the list (the person was given this folder
  // but not the one above it) is shown at the top level rather than dropped.
  const known = new Set(folders.map((f) => f.id))
  for (const f of folders) {
    const key = f.parent_folder_id && known.has(f.parent_folder_id) ? f.parent_folder_id : null
    if (!byParent.has(key)) byParent.set(key, [])
    byParent.get(key)!.push(f)
  }
  const build = (parentId: string | null): TreeNode[] =>
    (byParent.get(parentId) ?? [])
      .sort((a, b) => a.name.localeCompare(b.name))
      .map((folder) => ({ folder, children: build(folder.id) }))
  return build(null)
}

export function FolderTree({ folders, selectedFolderId, onSelect, onMoveFolder, onMoveDocument, onCreateFolder }: FolderTreeProps) {
  const tree = useMemo(() => buildTree(folders), [folders])

  return (
    <div className="text-sm">
      <RootRow selected={selectedFolderId === null} onSelect={() => onSelect(null)} onMoveDocument={onMoveDocument} onMoveFolder={onMoveFolder} />
      {tree.map((node) => (
        <TreeRow
          key={node.folder.id}
          node={node}
          depth={0}
          selectedFolderId={selectedFolderId}
          onSelect={onSelect}
          onMoveFolder={onMoveFolder}
          onMoveDocument={onMoveDocument}
        />
      ))}
      <button
        onClick={() => onCreateFolder(selectedFolderId)}
        className="flex items-center gap-1.5 mt-2 pt-2 px-2 pb-1 w-full border-t border-border text-xs font-medium text-muted-foreground hover:text-heading"
      >
        <FolderPlus className="w-3.5 h-3.5" /> New folder
      </button>
    </div>
  )
}

function RootRow({
  selected,
  onSelect,
  onMoveDocument,
  onMoveFolder,
}: {
  selected: boolean
  onSelect: () => void
  onMoveDocument: (documentId: string, folderId: string | null) => void
  onMoveFolder: (folderId: string, newParentId: string | null) => void
}) {
  const [dragOver, setDragOver] = useState(false)
  return (
    <div
      onClick={onSelect}
      onDragOver={(e) => {
        if (e.dataTransfer.types.includes(DOCUMENT_DND_TYPE) || e.dataTransfer.types.includes(FOLDER_DND_TYPE)) {
          e.preventDefault()
          setDragOver(true)
        }
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragOver(false)
        const docId = e.dataTransfer.getData(DOCUMENT_DND_TYPE)
        const folderId = e.dataTransfer.getData(FOLDER_DND_TYPE)
        if (docId) onMoveDocument(docId, null)
        else if (folderId) onMoveFolder(folderId, null)
      }}
      className={cn(
        'flex items-center gap-1.5 px-2 py-1.5 rounded-md cursor-pointer transition-colors',
        selected ? 'bg-primary-light text-heading font-semibold shadow-[inset_2px_0_0_var(--primary)]' : 'hover:bg-accent',
        dragOver && 'ring-2 ring-primary',
      )}
    >
      <FolderOpen className="w-4 h-4 text-muted-foreground" /> All documents
    </div>
  )
}

function TreeRow({
  node,
  depth,
  selectedFolderId,
  onSelect,
  onMoveFolder,
  onMoveDocument,
}: {
  node: TreeNode
  depth: number
  selectedFolderId: string | null
  onSelect: (folderId: string | null) => void
  onMoveFolder: (folderId: string, newParentId: string | null) => void
  onMoveDocument: (documentId: string, folderId: string | null) => void
}) {
  const [expanded, setExpanded] = useState(depth < 1)
  const [dragOver, setDragOver] = useState(false)
  const selected = selectedFolderId === node.folder.id
  const hasChildren = node.children.length > 0

  return (
    <div>
      <div
        draggable
        onDragStart={(e) => e.dataTransfer.setData(FOLDER_DND_TYPE, node.folder.id)}
        onDragOver={(e) => {
          if (e.dataTransfer.types.includes(DOCUMENT_DND_TYPE) || e.dataTransfer.types.includes(FOLDER_DND_TYPE)) {
            e.preventDefault()
            setDragOver(true)
          }
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragOver(false)
          const docId = e.dataTransfer.getData(DOCUMENT_DND_TYPE)
          const folderId = e.dataTransfer.getData(FOLDER_DND_TYPE)
          if (docId) onMoveDocument(docId, node.folder.id)
          else if (folderId && folderId !== node.folder.id) onMoveFolder(folderId, node.folder.id)
        }}
        onClick={() => onSelect(node.folder.id)}
        style={{ paddingLeft: `${depth * 16 + 8}px` }}
        className={cn(
          'flex items-center gap-1 py-1.5 pr-2 rounded-md cursor-pointer transition-colors',
          selected ? 'bg-primary-light text-heading font-semibold shadow-[inset_2px_0_0_var(--primary)]' : 'hover:bg-accent',
          dragOver && 'ring-2 ring-primary',
        )}
      >
        <button
          onClick={(e) => {
            e.stopPropagation()
            setExpanded((v) => !v)
          }}
          className={cn('w-4 h-4 flex items-center justify-center text-muted-foreground', !hasChildren && 'invisible')}
        >
          {expanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
        </button>
        <FolderIcon className="w-4 h-4 text-muted-foreground shrink-0" />
        <span className="truncate">{node.folder.name}</span>
        {node.folder.restricted && (
          <span className="ml-auto shrink-0 text-muted-foreground" title="Restricted — only the people listed on this folder can get in">
            <Lock className="w-3 h-3" aria-hidden />
            <span className="sr-only">Restricted</span>
          </span>
        )}
      </div>
      {expanded &&
        node.children.map((child) => (
          <TreeRow
            key={child.folder.id}
            node={child}
            depth={depth + 1}
            selectedFolderId={selectedFolderId}
            onSelect={onSelect}
            onMoveFolder={onMoveFolder}
            onMoveDocument={onMoveDocument}
          />
        ))}
    </div>
  )
}

export const FOLDER_DND = { DOCUMENT_DND_TYPE, FOLDER_DND_TYPE }
