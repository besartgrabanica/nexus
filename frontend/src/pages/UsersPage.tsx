import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import type { AxiosError } from 'axios'
import api from '@/lib/api'
import { PLATFORM_ROLES, PLATFORM_ROLE_HINT, PLATFORM_ROLE_LABEL, isAdministrator, isAuditor } from '@/lib/roles'
import { useAuthStore } from '@/store/auth'
import { ShieldCheck, UserPlus } from 'lucide-react'
import { InviteUserDialog } from '@/components/org/InviteUserDialog'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Alert } from '@/components/ui/Alert'
import { PageHeader } from '@/components/layout/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'
import { toast } from '@/store/toast'
import type { PlatformRole, User } from '@/types'

function errorDetail(error: unknown, fallback: string): string {
  const detail = (error as AxiosError<{ detail?: unknown }>).response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

export function UsersPage() {
  const currentUser = useAuthStore((s) => s.user)
  const fetchMe = useAuthStore((s) => s.fetchMe)
  const queryClient = useQueryClient()
  const canManage = isAdministrator(currentUser)
  const canView = canManage || isAuditor(currentUser)
  const [inviting, setInviting] = useState(false)

  const { data: users = [], isLoading } = useQuery({
    queryKey: ['all-users'],
    queryFn: async () => (await api.get<User[]>('/users')).data,
    enabled: canView,
  })

  const toggleActive = useMutation({
    mutationFn: async ({ id, is_active }: { id: string; is_active: boolean }) =>
      api.patch(`/users/${id}`, { is_active }),
    onSuccess: () => {
      toast('User updated')
      queryClient.invalidateQueries({ queryKey: ['all-users'] })
    },
    onError: (error) => toast(errorDetail(error, 'Could not update the user'), 'destructive'),
  })

  const changeRole = useMutation({
    mutationFn: async ({ id, platform_role }: { id: string; platform_role: PlatformRole }) =>
      api.patch(`/users/${id}/platform-role`, { platform_role }),
    onSuccess: (_data, variables) => {
      toast('Tool-wide role changed')
      queryClient.invalidateQueries({ queryKey: ['all-users'] })
      // Changing your own role changes what this very screen may show.
      if (variables.id === currentUser?.id) fetchMe()
    },
    onError: (error) => toast(errorDetail(error, 'Could not change the role'), 'destructive'),
  })

  if (!canView) {
    return (
      <div>
        <PageHeader title="Users" />
        <Alert variant="info">
          Only Administrators and Auditors can view the full user directory. Ask a Manager of the department or project
          to invite you where you need access.
        </Alert>
      </div>
    )
  }

  return (
    <div>
      <PageHeader
        title="Users"
        actions={
          canManage && (
            <Button onClick={() => setInviting(true)}>
              <UserPlus className="w-4 h-4" aria-hidden /> Invite someone
            </Button>
          )
        }
      />
      <InviteUserDialog open={inviting} onClose={() => setInviting(false)} />
      <Card className="mb-4">
        <CardHeader>
          <CardTitle>
            <ShieldCheck className="w-4 h-4 text-muted-foreground" /> Tool-wide roles
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-muted-foreground mb-3">
            The tool-wide role is separate from what someone can do inside a department or project — that is set on
            the department or project itself.
          </p>
          <dl className="grid gap-x-3 gap-y-2 sm:grid-cols-[9rem_1fr]">
            {PLATFORM_ROLES.map((role) => (
              <div key={role} className="contents">
                <dt className="font-semibold text-muted-foreground">{PLATFORM_ROLE_LABEL[role]}</dt>
                <dd>{PLATFORM_ROLE_HINT[role]}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
      </Card>
      <Card>
        {isLoading ? (
          <div className="empty-state">Loading…</div>
        ) : (
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Email</th>
                  <th>Tool-wide role</th>
                  <th>Status</th>
                  <th>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id} className={u.is_active ? undefined : '[&>td]:opacity-60'}>
                    <td className="font-semibold text-heading whitespace-nowrap">
                      {u.full_name}
                      {u.id === currentUser?.id && <span className="tag-chip ml-2">you</span>}
                    </td>
                    <td>{u.email}</td>
                    <td>
                      {canManage ? (
                        <Select
                          aria-label={`Tool-wide role of ${u.full_name}`}
                          className="w-40"
                          value={u.platform_role}
                          disabled={changeRole.isPending}
                          onChange={(e) => changeRole.mutate({ id: u.id, platform_role: e.target.value as PlatformRole })}
                        >
                          {PLATFORM_ROLES.map((role) => (
                            <option key={role} value={role}>
                              {PLATFORM_ROLE_LABEL[role]}
                            </option>
                          ))}
                        </Select>
                      ) : (
                        <Badge
                          variant={u.platform_role === 'member' ? 'muted' : 'default'}
                          title={PLATFORM_ROLE_HINT[u.platform_role]}
                        >
                          {PLATFORM_ROLE_LABEL[u.platform_role]}
                        </Badge>
                      )}
                    </td>
                    <td className="whitespace-nowrap">
                      <Badge dot variant={u.is_active ? 'success' : 'destructive'}>
                        {u.is_active ? 'Active' : 'Deactivated'}
                      </Badge>
                    </td>
                    <td className="text-right whitespace-nowrap">
                      {canManage && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => toggleActive.mutate({ id: u.id, is_active: !u.is_active })}
                        >
                          {u.is_active ? 'Deactivate' : 'Reactivate'}
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
