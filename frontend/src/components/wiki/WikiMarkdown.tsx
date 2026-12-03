import { Children, createContext, isValidElement, memo, useContext, useMemo, useRef } from 'react'
import { Link } from 'react-router-dom'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { MARKDOWN_CONTENT_CLASSES } from '@/lib/preview'
import { extractHeadings, slugify } from '@/lib/wiki'
import { embedKey, embedRefs, splitWikiContent } from '@/lib/wikiBlocks'
import { useWikiEmbeds } from '@/hooks/useWiki'
import { WikiChildrenBlock, WikiFilesBlock, WikiTocBlock } from '@/components/wiki/WikiBlocks'
import { WikiEmbedCard } from '@/components/wiki/WikiEmbed'
import { cn } from '@/lib/utils'

function nodeText(node: React.ReactNode): string {
  return Children.toArray(node)
    .map((child) => {
      if (typeof child === 'string' || typeof child === 'number') return String(child)
      if (isValidElement<{ children?: React.ReactNode }>(child)) return nodeText(child.props.children)
      return ''
    })
    .join('')
}

/** An in-app route for links that point at a wiki page or a document
 * (relative, or absolute on this same origin); null for everything else. */
function internalPath(href: string): string | null {
  if (/^\/(wiki|documents)\//.test(href)) return href
  try {
    const url = new URL(href, window.location.origin)
    if (url.origin === window.location.origin && /^\/(wiki|documents)\//.test(url.pathname)) {
      return url.pathname + url.hash
    }
  } catch {
    // not a parseable URL — treat as external
  }
  return null
}

function heading(Tag: 'h1' | 'h2' | 'h3') {
  return function Heading({ children }: { children?: React.ReactNode }) {
    // The id matches extractHeadings() in lib/wiki.ts, so the "On this
    // page" outline and the {{toc}} block can scroll to it.
    return (
      <Tag id={slugify(nodeText(children))} className="scroll-mt-[72px]">
        {children}
      </Tag>
    )
  }
}

/** Ticking a task: which source line each checkbox belongs to, and what to
 * do when it is clicked. Without `onToggle` the boxes are read-only. */
interface TaskToggle {
  /** 0-based source line of the piece of markdown being rendered. */
  startLine: number
  onToggle?: (line: number) => void
  busy: boolean
}
const TaskToggleContext = createContext<TaskToggle>({ startLine: 0, busy: false })
/** 1-based line (within the piece being rendered) of the enclosing task item. */
const TaskLineContext = createContext<number | null>(null)

function TaskCheckbox({ checked }: { checked: boolean }) {
  const { startLine, onToggle, busy } = useContext(TaskToggleContext)
  const line = useContext(TaskLineContext)
  const canToggle = Boolean(onToggle) && line !== null
  return (
    <input
      type="checkbox"
      checked={checked}
      disabled={!canToggle || busy}
      onChange={() => canToggle && onToggle?.(startLine + (line as number) - 1)}
      aria-label={checked ? 'Done — click to reopen this task' : 'Click to mark this task as done'}
      className={cn('mr-2 h-3.5 w-3.5 align-[-2px] accent-[var(--primary)]', canToggle && !busy && 'cursor-pointer')}
    />
  )
}

const components: Components = {
  h1: heading('h1'),
  h2: heading('h2'),
  h3: heading('h3'),
  a({ href, children }) {
    if (!href) return <span>{children}</span>
    if (href.startsWith('#')) return <a href={href}>{children}</a>
    const path = internalPath(href)
    if (path) return <Link to={path}>{children}</Link>
    return (
      <a href={href} target="_blank" rel="noopener noreferrer">
        {children}
      </a>
    )
  },
  li({ node, className, children }) {
    if (!className?.includes('task-list-item')) return <li className={className}>{children}</li>
    return (
      <li className={className}>
        <TaskLineContext.Provider value={node?.position?.start.line ?? null}>{children}</TaskLineContext.Provider>
      </li>
    )
  },
  input({ type, checked }) {
    if (type !== 'checkbox') return null
    return <TaskCheckbox checked={Boolean(checked)} />
  },
}

const remarkPlugins = [remarkGfm]

// Blocks and embedded files sit between the pieces of markdown, outside
// these classes, so the text styling doesn't leak into them.
const PIECE_CLASSES = cn(
  MARKDOWN_CONTENT_CLASSES,
  '[&_li]:mb-1 [&_hr]:my-5 [&_hr]:border-border [&_img]:max-w-full [&_img]:rounded-md [&_table]:w-full',
  '[&_ul.contains-task-list]:list-none [&_ul.contains-task-list]:pl-1 [&_del]:text-muted-foreground',
)

/** One run of ordinary markdown. Memoised, so typing in the editor only
 * re-renders the piece that actually changed. */
const MarkdownPiece = memo(function MarkdownPiece({ text }: { text: string }) {
  return (
    <ReactMarkdown remarkPlugins={remarkPlugins} components={components}>
      {text}
    </ReactMarkdown>
  )
})

/**
 * Renders a wiki page: markdown, the live blocks ({{toc}}, {{children}},
 * {{files:<folder>}}) and embedded files (![[document:…]]). The page view,
 * the editor's preview and the history all use this one renderer.
 *
 * Raw HTML in the source is not rendered (no rehype-raw), so page content
 * can't inject markup or scripts.
 */
export function WikiMarkdown({
  content,
  className,
  pageId,
  onToggleTask,
  taskBusy = false,
}: {
  content: string
  className?: string
  /** The page being shown, for its list of sub-pages; leave out for a page that doesn't exist yet. */
  pageId?: string
  /** Given when the reader may edit: called with the 0-based source line of the ticked task. */
  onToggleTask?: (line: number) => void
  taskBusy?: boolean
}) {
  const rootRef = useRef<HTMLDivElement>(null)
  const segments = useMemo(() => splitWikiContent(content), [content])
  const refs = useMemo(() => embedRefs(segments), [segments])
  const headings = useMemo(() => (segments.some((s) => s.type === 'toc') ? extractHeadings(content) : []), [segments, content])
  const { data: resolved, isLoading: embedsLoading, isError: embedsFailed } = useWikiEmbeds(refs)

  // The answer comes back in request order; match it up by reference.
  const resolvedByKey = useMemo(() => {
    const map = new Map<string, NonNullable<typeof resolved>[number]>()
    if (resolved && resolved.length === refs.length) refs.forEach((ref, i) => map.set(embedKey(ref), resolved[i]))
    return map
  }, [resolved, refs])

  function scrollToHeading(slug: string) {
    const target = rootRef.current?.querySelector(`#${CSS.escape(slug)}`) ?? document.getElementById(slug)
    target?.scrollIntoView({ behavior: 'smooth' })
  }

  return (
    <div ref={rootRef} className={cn('space-y-3', className)}>
      {segments.map((segment, i) => {
        if (segment.type === 'markdown') {
          return (
            <TaskToggleContext.Provider
              key={`md-${i}`}
              value={{ startLine: segment.startLine, onToggle: onToggleTask, busy: taskBusy }}
            >
              <div className={PIECE_CLASSES}>
                <MarkdownPiece text={segment.text} />
              </div>
            </TaskToggleContext.Provider>
          )
        }
        if (segment.type === 'toc') return <WikiTocBlock key={`toc-${i}`} headings={headings} onJump={scrollToHeading} />
        if (segment.type === 'children') return <WikiChildrenBlock key={`children-${i}`} pageId={pageId} />
        if (segment.type === 'files') return <WikiFilesBlock key={`files-${i}-${segment.folderId}`} folderId={segment.folderId} />
        return (
          <WikiEmbedCard
            key={`embed-${i}-${embedKey(segment)}`}
            file={resolvedByKey.get(embedKey(segment))}
            pinned={segment.version_number !== null}
            loading={embedsLoading}
            failed={embedsFailed}
          />
        )
      })}
    </div>
  )
}
