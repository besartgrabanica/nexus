import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Bell, BellOff, BellRing, Check, ChevronDown } from 'lucide-react'
import api from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { DropdownMenu, DropdownMenuItem } from '@/components/ui/DropdownMenu'
import { useWikiWatch, wikiWatchKey } from '@/hooks/useWiki'
import { apiErrorDetail } from '@/lib/wiki'
import { toast } from '@/store/toast'
import type { WikiWatchStatus } from '@/types'

/** Watch / Watching: be told by e-mail when the page changes, gets a
 * sub-page or a comment. Watching a page "with its sub-pages" covers
 * everything beneath it, which those pages then show as inherited. */
export function WikiWatchButton({ pageId }: { pageId: string }) {
  const queryClient = useQueryClient()
  const { data: status } = useWikiWatch(pageId)

  const refreshLists = () => queryClient.invalidateQueries({ queryKey: ['wiki', 'watches'] })

  const watchMutation = useMutation({
    mutationFn: async (includeSubpages: boolean) =>
      (await api.put<WikiWatchStatus>(`/wiki/pages/${pageId}/watch`, { include_subpages: includeSubpages })).data,
    onSuccess: (updated) => {
      queryClient.setQueryData(wikiWatchKey(pageId), updated)
      // Sub-pages inherit from this page, so their own status may have changed.
      queryClient.invalidateQueries({ queryKey: ['wiki', 'watch'] })
      refreshLists()
      toast(updated.include_subpages ? 'Watching this page and its sub-pages' : 'Watching this page')
    },
    onError: (err) => toast(apiErrorDetail(err, 'Could not start watching this page'), 'destructive'),
  })

  const stopMutation = useMutation({
    mutationFn: async () => api.delete(`/wiki/pages/${pageId}/watch`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['wiki', 'watch'] })
      refreshLists()
      toast('Stopped watching this page')
    },
    onError: (err) => toast(apiErrorDetail(err, 'Could not stop watching this page'), 'destructive'),
  })

  if (!status) return null
  const busy = watchMutation.isPending || stopMutation.isPending
  const own = status.watching
  const mark = (on: boolean) => (on ? <Check className="w-4 h-4 !text-primary" /> : <span className="w-4 shrink-0" />)

  return (
    <DropdownMenu
      trigger={
        <Button variant="outline" loading={busy} aria-label={status.effective ? 'Watching — change' : 'Watch this page'} data-testid="wiki-watch">
          {!busy && (status.effective ? <BellRing className="w-4 h-4" /> : <Bell className="w-4 h-4" />)}
          {status.effective ? 'Watching' : 'Watch'}
          <ChevronDown className="w-3.5 h-3.5 opacity-70" />
        </Button>
      }
    >
      <div className="w-[270px]" data-testid="wiki-watch-menu">
        {status.inherited_from && (
          <p className="px-2.5 pt-1 pb-2 mb-1.5 border-b border-border text-xs text-foreground whitespace-normal" data-testid="wiki-watch-inherited">
            Watching because you watch “{status.inherited_from.title}” and its sub-pages.
          </p>
        )}
        <DropdownMenuItem onClick={() => watchMutation.mutate(false)} disabled={busy}>
          {mark(own && !status.include_subpages)} This page only
        </DropdownMenuItem>
        <DropdownMenuItem onClick={() => watchMutation.mutate(true)} disabled={busy}>
          {mark(own && status.include_subpages)} This page and its sub-pages
        </DropdownMenuItem>
        <DropdownMenuItem onClick={() => stopMutation.mutate()} disabled={busy || !own}>
          <BellOff className="w-4 h-4" /> Stop watching
        </DropdownMenuItem>
        {status.inherited_from && !own && (
          <p className="px-2.5 pt-1 text-xs text-muted-foreground whitespace-normal">
            To stop, stop watching “{status.inherited_from.title}”.
          </p>
        )}
        <p className="px-2.5 pt-2 pb-1 mt-1.5 border-t border-border text-xs text-muted-foreground whitespace-normal">
          You get an e-mail when the page changes, gets a sub-page or a comment.
        </p>
      </div>
    </DropdownMenu>
  )
}
