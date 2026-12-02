import { useEffect, useMemo, useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import api from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { Select } from '@/components/ui/Input'
import { useInvalidateWiki, useWikiPages } from '@/hooks/useWiki'
import { apiErrorDetail, buildTree, scopeOfPage, subtreeIds, type WikiTreeNode } from '@/lib/wiki'
import { toast } from '@/store/toast'
import type { WikiPage } from '@/types'

function flatten(nodes: WikiTreeNode[], depth = 0): { id: string; label: string }[] {
  return nodes.flatMap((node) => [
    { id: node.id, label: `${'   '.repeat(depth)}${node.title}` },
    ...flatten(node.children, depth + 1),
  ])
}

/** Re-parents a page within its own space. Its sub-pages move with it. */
export function MovePageDialog({ page, open, onClose }: { page: WikiPage; open: boolean; onClose: () => void }) {
  const invalidateWiki = useInvalidateWiki()
  const { data: pages = [] } = useWikiPages(open ? scopeOfPage(page) : null)
  const [parentId, setParentId] = useState(page.parent_page_id ?? '')

  useEffect(() => {
    if (open) setParentId(page.parent_page_id ?? '')
  }, [open, page.parent_page_id])

  // A page can't go under itself or anything beneath it.
  const options = useMemo(() => {
    const excluded = subtreeIds(pages, page.id)
    return flatten(buildTree(pages.filter((p) => !excluded.has(p.id))))
  }, [pages, page.id])

  const moveMutation = useMutation({
    mutationFn: async () =>
      api.post(`/wiki/pages/${page.id}/move`, { parent_page_id: parentId || null }),
    onSuccess: () => {
      toast('Page moved')
      invalidateWiki()
      onClose()
    },
    onError: (error) => toast(apiErrorDetail(error, 'Could not move the page'), 'destructive'),
  })

  return (
    <Dialog open={open} onClose={onClose} title={`Move "${page.title}"`}>
      <label className="block text-xs font-medium text-muted-foreground mb-1.5" htmlFor="wiki-move-parent">
        New parent page
      </label>
      <Select id="wiki-move-parent" value={parentId} onChange={(e) => setParentId(e.target.value)}>
        <option value="">(Top level of this space)</option>
        {options.map((option) => (
          <option key={option.id} value={option.id}>
            {option.label}
          </option>
        ))}
      </Select>
      <p className="mt-2 text-xs text-muted-foreground">Sub-pages move together with this page.</p>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button
          onClick={() => moveMutation.mutate()}
          loading={moveMutation.isPending}
          disabled={parentId === (page.parent_page_id ?? '')}
        >
          Move
        </Button>
      </div>
    </Dialog>
  )
}
