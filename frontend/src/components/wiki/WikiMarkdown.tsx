import { Children, isValidElement } from 'react'
import { Link } from 'react-router-dom'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { MARKDOWN_CONTENT_CLASSES } from '@/lib/preview'
import { slugify } from '@/lib/wiki'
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
    // page" outline can scroll to it.
    return (
      <Tag id={slugify(nodeText(children))} className="scroll-mt-6">
        {children}
      </Tag>
    )
  }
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
}

/** Renders wiki markdown. Raw HTML in the source is not rendered (no
 * rehype-raw), so page content can't inject markup or scripts. */
export function WikiMarkdown({ content, className }: { content: string; className?: string }) {
  return (
    <div
      className={cn(
        MARKDOWN_CONTENT_CLASSES,
        '[&_li]:mb-1 [&_hr]:my-5 [&_hr]:border-border [&_img]:max-w-full [&_img]:rounded-md [&_th]:bg-muted [&_th]:text-left [&_table]:w-full [&_input]:mr-1.5',
        className,
      )}
    >
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
    </div>
  )
}
