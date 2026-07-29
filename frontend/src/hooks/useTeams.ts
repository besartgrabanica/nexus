import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { Team, TeamMember } from '@/types'

export function useTeams() {
  return useQuery({
    queryKey: ['teams'],
    queryFn: async () => (await api.get<Team[]>('/teams')).data,
  })
}

export function useTeamMembers(teamId: string | undefined) {
  return useQuery({
    queryKey: ['team-members', teamId],
    queryFn: async () => (await api.get<TeamMember[]>(`/teams/${teamId}/members`)).data,
    enabled: Boolean(teamId),
  })
}
