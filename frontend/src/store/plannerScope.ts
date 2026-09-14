import { create } from 'zustand'
import type { ScopeRef } from '@/types'

interface PlannerScopeState {
  scope: ScopeRef | null
  setScope: (scope: ScopeRef | null) => void
}

/** Planner's To-Do/Calendar/Gantt/RACI views are now separate sidebar pages
 * (not tabs of one page), so the scope selection lives here instead of local
 * page state — otherwise switching sidebar items would silently reset it. */
export const usePlannerScopeStore = create<PlannerScopeState>((set) => ({
  scope: null,
  setScope: (scope) => set({ scope }),
}))
