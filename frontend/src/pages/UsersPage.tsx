import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import { useAuthStore } from '@/store/auth'
import { Card } from '@/components/ui/Card'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { toast } from '@/store/toast'
import type { User } from '@/types'

export function UsersPage() {
  const currentUser = useAuthStore((s) => s.user)
  const queryClient = useQueryClient()

  const { data: users = [], isLoading } = useQuery({
    queryKey: ['all-users'],
    queryFn: async () => (await api.get<User[]>('/users')).data,
    enabled: Boolean(currentUser?.is_superadmin),
  })

  const toggleActive = useMutation({
    mutationFn: async ({ id, is_active }: { id: string; is_active: boolean }) =>
      api.patch(`/users/${id}`, { is_active }),
    onSuccess: () => {
      toast('User updated')
      queryClient.invalidateQueries({ queryKey: ['all-users'] })
    },
  })

  const toggleSuperadmin = useMutation({
    mutationFn: async ({ id, is_superadmin }: { id: string; is_superadmin: boolean }) =>
      api.patch(`/users/${id}/superadmin`, { is_superadmin }),
    onSuccess: () => {
      toast('User updated')
      queryClient.invalidateQueries({ queryKey: ['all-users'] })
    },
  })

  if (!currentUser?.is_superadmin) {
    return (
      <div className="p-6 max-w-3xl mx-auto text-sm text-muted-foreground">
        Only a Superadmin can view the full user directory. Ask a Department or Project Admin to invite you where you
        need access.
      </div>
    )
  }

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <h1 className="text-xl font-bold mb-6">Users</h1>
      <Card>
        {isLoading ? (
          <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground border-b border-border">
              <tr>
                <th className="px-5 py-3 font-medium">Name</th>
                <th className="px-5 py-3 font-medium">Email</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 font-medium">Role</th>
                <th className="px-5 py-3 font-medium" />
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-b border-border last:border-0">
                  <td className="px-5 py-3 font-medium">{u.full_name}</td>
                  <td className="px-5 py-3 text-muted-foreground">{u.email}</td>
                  <td className="px-5 py-3">
                    <Badge variant={u.is_active ? 'success' : 'muted'}>{u.is_active ? 'active' : 'deactivated'}</Badge>
                  </td>
                  <td className="px-5 py-3">
                    {u.is_superadmin && <Badge variant="destructive">superadmin</Badge>}
                  </td>
                  <td className="px-5 py-3 text-right space-x-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => toggleActive.mutate({ id: u.id, is_active: !u.is_active })}
                    >
                      {u.is_active ? 'Deactivate' : 'Reactivate'}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => toggleSuperadmin.mutate({ id: u.id, is_superadmin: !u.is_superadmin })}
                    >
                      {u.is_superadmin ? 'Revoke superadmin' : 'Make superadmin'}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  )
}
