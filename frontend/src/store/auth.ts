import { create } from 'zustand'
import api from '@/lib/api'
import type { Me } from '@/types'

interface AuthState {
  user: Me | null
  isLoading: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => void
  fetchMe: () => Promise<void>
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  isLoading: true,

  login: async (email, password) => {
    const params = new URLSearchParams()
    params.append('username', email)
    params.append('password', password)
    const { data } = await api.post('/auth/token', params, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    })
    localStorage.setItem('access_token', data.access_token)
    localStorage.setItem('refresh_token', data.refresh_token)
    const me = await api.get<Me>('/auth/me')
    set({ user: me.data })
  },

  logout: () => {
    localStorage.removeItem('access_token')
    localStorage.removeItem('refresh_token')
    set({ user: null })
  },

  fetchMe: async () => {
    const token = localStorage.getItem('access_token')
    if (!token) {
      set({ isLoading: false })
      return
    }
    try {
      const { data } = await api.get<Me>('/auth/me')
      set({ user: data, isLoading: false })
    } catch {
      set({ user: null, isLoading: false })
    }
  },
}))

export function hasScopeRole(user: Me | null, minRankRole: string, scope: { type: string; id: string }): boolean {
  if (!user) return false
  if (user.is_superadmin) return true
  const rank: Record<string, number> = { viewer: 1, uploader: 2, editor: 3, admin: 4 }
  const grant = user.grants.find((g) => {
    if (scope.type === 'department') return g.department_id === scope.id
    if (scope.type === 'project') return g.project_id === scope.id
    return g.division_id === scope.id
  })
  if (!grant) return false
  return rank[grant.role] >= rank[minRankRole]
}
