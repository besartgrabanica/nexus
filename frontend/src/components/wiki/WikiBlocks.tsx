import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { FileText, Folder as FolderIcon, List, ListTree, Lock } from 'lucide-react'
import api from '@/lib/api'
import { FileTypeIcon } from '@/components/documents/FileTypeIcon'
import { useFolder } from '@/hooks/useFolders'
import { useWikiChildren } from '@/hooks/useWiki'
import { itemPath } from '@/lib/access'
import { cn, formatDate } from '@/lib/utils'
import type { Heading } from '@/lib/wiki'
import type { Document } from '@/types'

/** Shared frame of the live blocks: a quiet box with a small caption. */
function BlockFrame({
  icon: Icon,
  caption,
  children,
  testId,
}: {
  icon: typeof List
  caption: React.ReactNode
  children: React.ReactNode
  testId: string
}) {
  return (
    <section className="rounded-lg border border-border bg-muted/50 px-4 py-3" data-testid={testId}>
      <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.04em] text-muted-foreground mb-1.5">
        <Icon className="w-3.5 h-3.5 shrink-0" aria-hidden />
        <span className="min-w-0 truncate normal-case tracking-normal text-[0.8rem] text-heading">{caption}</span>
      </h4>
      {children}
    </section>
  )
}

function BlockNote({ children }: { children: React.ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>
}

/** `{{toc}}` — the page's headings, as links. */
export function WikiTocBlock({ headings, onJump }: { headings: Heading[]; onJump: (slug: string) => void }) {
  const top = headings.reduce((min, h) => Math.min(min, h.level), 3)
  return (
    <BlockFrame icon={List} caption="Contents" testId="wiki-toc">
      {headings.length === 0 ? (
        <BlockNote>The headings of this page will be listed here.</BlockNote>
      ) : (
        <ul>
          {headings.map((heading, i) => (
            <li key={`${heading.slug}-${i}`} style={{ paddingLeft: `${(heading.level - top) * 16}px` }}>
              <button
                type="button"
                onClick={() => onJump(heading.slug)}
                className="py-0.5 text-left text-sm text-primary hover:underline"
              >
                {heading.text}
              </button>
            </li>
          ))}
        </ul>
      )}
    </BlockFrame>
  )
}

/** `{{children}}` — the sub-pages the reader can open. */
export function WikiChildrenBlock({ pageId }: { pageId?: string }) {
  const { data: children, isLoading, isError } = useWikiChildren(pageId)
  return (
    <BlockFrame icon={ListTree} caption="Sub-pages" testId="wiki-children">
      {!pageId ? (
        <BlockNote>The sub-pages will be listed here once this page has been saved.</BlockNote>
      ) : isLoading ? (
        <BlockNote>Loading…</BlockNote>
      ) : isError || !children ? (
        <BlockNote>The sub-pages can’t be shown right now.</BlockNote>
      ) : children.length === 0 ? (
        <BlockNote>This page has no sub-pages yet.</BlockNote>
      ) : (
        <ul className="grid grid-cols-1 sm:grid-cols-2 gap-x-6">
          {children.map((child) => (
            <li key={child.id} className="min-w-0">
              <Link to={`/wiki/${child.id}`} className="flex items-center gap-2 py-1 text-sm text-primary hover:underline">
                <FileText className="w-3.5 h-3.5 text-muted-foreground shrink-0" aria-hidden />
                <span className="truncate">{child.title}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </BlockFrame>
  )
}

/** `{{files:<folder>}}` — the files in one folder, each linking to its own page. */
export function WikiFilesBlock({ folderId }: { folderId: string }) {
  const { data: folder, isLoading: folderLoading, isError: folderHidden } = useFolder(folderId)
  const {
    data: documents,
    isLoading: documentsLoading,
    isError: documentsHidden,
  } = useQuery({
    queryKey: ['documents', { folder_id: folderId }],
    queryFn: async () => (await api.get<Document[]>('/documents', { params: { folder_id: folderId } })).data,
    enabled: Boolean(folder),
    retry: false,
  })

  if (folderLoading) {
    return (
      <BlockFrame icon={FolderIcon} caption="Files" testId="wiki-files">
        <BlockNote>Loading…</BlockNote>
      </BlockFrame>
    )
  }
  if (folderHidden || !folder || documentsHidden) {
    return (
      <div
        className="flex items-center gap-2 rounded-lg border border-dashed border-border px-4 py-3 text-sm text-muted-foreground"
        data-testid="wiki-files-hidden"
      >
        <Lock className="w-4 h-4 shrink-0" aria-hidden />
        The files of a folder are listed here, but you don’t have access to that folder.
      </div>
    )
  }

  return (
    <BlockFrame
      icon={FolderIcon}
      caption={
        <>
          Files in{' '}
          <Link to={itemPath('folder', folder.id)} className="text-primary hover:underline">
            {folder.name}
          </Link>
        </>
      }
      testId="wiki-files"
    >
      {documentsLoading || !documents ? (
        <BlockNote>Loading…</BlockNote>
      ) : documents.length === 0 ? (
        <BlockNote>There are no files in this folder yet.</BlockNote>
      ) : (
        <ul>
          {documents.map((document, i) => (
            <li key={document.id} className={cn('min-w-0', i > 0 && 'border-t border-border')}>
              <Link to={`/documents/${document.id}`} className="group flex items-center gap-2.5 py-1.5 text-sm">
                <FileTypeIcon mimeType={document.current_version_mime_type} className="w-5 h-5 text-[0.6rem] [&_svg]:w-4 [&_svg]:h-4" />
                <span className="flex-1 min-w-0 truncate text-primary group-hover:underline">{document.title}</span>
                <span className="shrink-0 text-xs text-muted-foreground">{formatDate(document.updated_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </BlockFrame>
  )
}
