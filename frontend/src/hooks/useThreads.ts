import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { Thread, ThreadMessage } from '@/types'

export function useThreads() {
  return useQuery({
    queryKey: ['threads'],
    queryFn: async () => (await api.get<Thread[]>('/threads')).data,
  })
}

export function useThread(id: string | undefined) {
  return useQuery({
    queryKey: ['thread', id],
    queryFn: async () => (await api.get<Thread>(`/threads/${id}`)).data,
    enabled: Boolean(id),
  })
}

export function useThreadMessages(threadId: string | undefined) {
  return useQuery({
    queryKey: ['thread-messages', threadId],
    queryFn: async () => (await api.get<ThreadMessage[]>(`/threads/${threadId}/messages`)).data,
    enabled: Boolean(threadId),
  })
}
