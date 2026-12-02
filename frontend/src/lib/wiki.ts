import type { ScopeRef, WikiPageNode, WikiSpace } from '@/types'

export function scopeOfPage(page: Pick<WikiPageNode, 'department_id' | 'project_id' | 'division_id'>): ScopeRef {
  if (page.department_id) return { type: 'department', id: page.department_id }
  if (page.project_id) return { type: 'project', id: page.project_id }
  return { type: 'division', id: page.division_id as string }
}

export function scopeParams(scope: ScopeRef) {
  return { [`${scope.type}_id`]: scope.id }
}

export function spacePath(scope: ScopeRef) {
  return `/wiki/space/${scope.type}/${scope.id}`
}

export function findSpace(spaces: WikiSpace[], scope: ScopeRef | null) {
  if (!scope) return undefined
  return spaces.find((s) => s.type === scope.type && s.id === scope.id)
}

export function spaceLabel(space: WikiSpace) {
  return space.parent_name ? `${space.parent_name} / ${space.name}` : space.name
}

export interface WikiTreeNode extends WikiPageNode {
  children: WikiTreeNode[]
}

/** Builds the nested tree from the API's flat list. A page whose parent
 * isn't in the list is shown at the top level rather than dropped. */
export function buildTree(pages: WikiPageNode[]): WikiTreeNode[] {
  const byId = new Map<string, WikiTreeNode>(pages.map((p) => [p.id, { ...p, children: [] }]))
  const roots: WikiTreeNode[] = []
  for (const node of byId.values()) {
    const parent = node.parent_page_id ? byId.get(node.parent_page_id) : undefined
    if (parent) parent.children.push(node)
    else roots.push(node)
  }
  const sort = (nodes: WikiTreeNode[]) => {
    nodes.sort((a, b) => a.position - b.position || a.title.localeCompare(b.title))
    nodes.forEach((n) => sort(n.children))
  }
  sort(roots)
  return roots
}

/** Ids of a page and everything beneath it — the set a page can't be moved under. */
export function subtreeIds(pages: WikiPageNode[], rootId: string): Set<string> {
  const ids = new Set([rootId])
  let grew = true
  while (grew) {
    grew = false
    for (const page of pages) {
      if (page.parent_page_id && ids.has(page.parent_page_id) && !ids.has(page.id)) {
        ids.add(page.id)
        grew = true
      }
    }
  }
  return ids
}

export function slugify(text: string) {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, '-')
    .replace(/^-+|-+$/g, '')
}

export interface Heading {
  level: number
  text: string
  slug: string
}

/** Headings (levels 1–3) from markdown source, for the "On this page"
 * outline. Fenced code blocks are skipped so a `# comment` isn't a heading. */
export function extractHeadings(markdown: string): Heading[] {
  const headings: Heading[] = []
  let inFence = false
  for (const line of markdown.split('\n')) {
    if (/^\s*(```|~~~)/.test(line)) {
      inFence = !inFence
      continue
    }
    if (inFence) continue
    const match = /^(#{1,3})\s+(.+?)\s*#*\s*$/.exec(line)
    if (!match) continue
    const text = match[2]
      .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
      .replace(/[*_`~]/g, '')
      .trim()
    if (text) headings.push({ level: match[1].length, text, slug: slugify(text) })
  }
  return headings
}

export function apiErrorDetail(error: unknown, fallback: string): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

export function apiErrorStatus(error: unknown): number | undefined {
  return (error as { response?: { status?: number } })?.response?.status
}
