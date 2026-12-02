import { create } from 'zustand'

/** Which tree nodes the user has collapsed. Kept outside the components so
 * it survives moving between the view, edit and history pages. */
interface WikiTreeState {
  collapsed: Record<string, boolean>
  toggle: (id: string) => void
  expand: (ids: string[]) => void
}

export const useWikiTreeStore = create<WikiTreeState>((set) => ({
  collapsed: {},
  toggle: (id) => set((s) => ({ collapsed: { ...s.collapsed, [id]: !s.collapsed[id] } })),
  expand: (ids) =>
    set((s) => {
      if (!ids.some((id) => s.collapsed[id])) return s
      const collapsed = { ...s.collapsed }
      ids.forEach((id) => delete collapsed[id])
      return { collapsed }
    }),
}))
