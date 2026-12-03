import type { WikiEmbedRef } from '@/types'

/** How a wiki page's markdown is cut up for display: ordinary markdown, the
 * three "live blocks" and embedded files. The spellings are shared with the
 * back end (its PDF export reads the same ones), so don't change them:
 *
 *   {{toc}}   {{children}}   {{files:<folder uuid>}}
 *   ![[document:<uuid>]]     ![[document:<uuid>@<version number>]]
 */
export type WikiSegment =
  | { type: 'markdown'; text: string; /** 0-based line of the page source this text starts at. */ startLine: number }
  | { type: 'toc' }
  | { type: 'children' }
  | { type: 'files'; folderId: string }
  | ({ type: 'embed' } & WikiEmbedRef)

const UUID = '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
const LIVE_BLOCK_RE = new RegExp(`^\\s*\\{\\{\\s*(toc|children|files)\\s*(?::\\s*(${UUID})\\s*)?\\}\\}\\s*$`)
const EMBED_SOURCE = `!\\[\\[document:(${UUID})(?:@(\\d{1,9}))?\\]\\]`
const FENCE_RE = /^\s*(```|~~~)/

export const TOC_BLOCK = '{{toc}}'
export const CHILDREN_BLOCK = '{{children}}'
export const filesBlock = (folderId: string) => `{{files:${folderId}}}`
export const embedBlock = (documentId: string, versionNumber: number | null) =>
  `![[document:${documentId}${versionNumber ? `@${versionNumber}` : ''}]]`

function insideInlineCode(line: string, index: number) {
  return (line.slice(0, index).match(/`/g)?.length ?? 0) % 2 === 1
}

export function splitWikiContent(markdown: string): WikiSegment[] {
  const segments: WikiSegment[] = []
  const lines = markdown.split('\n')
  let buffer: string[] = []
  let bufferStart = 0
  let inFence = false

  const flush = () => {
    if (buffer.some((line) => line.trim())) segments.push({ type: 'markdown', text: buffer.join('\n'), startLine: bufferStart })
    buffer = []
  }
  const keep = (line: string, index: number) => {
    if (buffer.length === 0) bufferStart = index
    buffer.push(line)
  }

  lines.forEach((line, index) => {
    if (FENCE_RE.test(line)) {
      inFence = !inFence
      keep(line, index)
      return
    }
    if (inFence) {
      keep(line, index)
      return
    }

    const block = LIVE_BLOCK_RE.exec(line)
    if (block && (block[1] === 'files') === Boolean(block[2])) {
      flush()
      if (block[1] === 'toc') segments.push({ type: 'toc' })
      else if (block[1] === 'children') segments.push({ type: 'children' })
      else segments.push({ type: 'files', folderId: block[2].toLowerCase() })
      return
    }

    // Embeds normally sit on their own line; one written inside a sentence
    // still becomes a card, between the text before and after it.
    const embedRe = new RegExp(EMBED_SOURCE, 'g')
    let match: RegExpExecArray | null
    let cursor = 0
    let found = false
    while ((match = embedRe.exec(line)) !== null) {
      if (insideInlineCode(line, match.index)) continue
      const before = line.slice(cursor, match.index)
      if (before.trim()) {
        // Later pieces of a split line can't be mapped back to a source
        // line reliably, which only matters for task checkboxes.
        keep(before, index)
      }
      flush()
      segments.push({
        type: 'embed',
        document_id: match[1].toLowerCase(),
        version_number: match[2] ? Number(match[2]) : null,
      })
      cursor = match.index + match[0].length
      found = true
    }
    if (found) {
      const rest = line.slice(cursor)
      if (rest.trim()) keep(rest, index)
      return
    }
    keep(line, index)
  })
  flush()
  return segments
}

/** The distinct files a page embeds, in order of first appearance. */
export function embedRefs(segments: WikiSegment[]): WikiEmbedRef[] {
  const seen = new Set<string>()
  const refs: WikiEmbedRef[] = []
  for (const segment of segments) {
    if (segment.type !== 'embed') continue
    const key = embedKey(segment)
    if (seen.has(key)) continue
    seen.add(key)
    refs.push({ document_id: segment.document_id, version_number: segment.version_number })
  }
  return refs
}

export const embedKey = (ref: WikiEmbedRef) => `${ref.document_id}@${ref.version_number ?? ''}`

const TASK_LINE_RE = /^(\s*(?:>\s*)*(?:[-*+]|\d{1,9}[.)])\s+\[)([ xX])(\])/

/** Ticks or unticks the task written on one source line. Returns null when
 * that line isn't a task (the page changed under the reader). */
export function toggleTaskLine(markdown: string, lineIndex: number): string | null {
  const lines = markdown.split('\n')
  const line = lines[lineIndex]
  if (line === undefined || !TASK_LINE_RE.test(line)) return null
  lines[lineIndex] = line.replace(TASK_LINE_RE, (_all, before: string, mark: string, after: string) => `${before}${mark === ' ' ? 'x' : ' '}${after}`)
  return lines.join('\n')
}

export function hasChildrenBlock(markdown: string) {
  return splitWikiContent(markdown).some((segment) => segment.type === 'children')
}
