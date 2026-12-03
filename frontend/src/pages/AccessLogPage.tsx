import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import { isAdministrator, isAuditor } from '@/lib/roles'
import { useAuthStore } from '@/store/auth'
import { Badge } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'
import { Alert } from '@/components/ui/Alert'
import { PageHeader } from '@/components/layout/PageHeader'
import type { AccessEvent } from '@/types'

const EVENT_LABEL: Record<string, string> = {
  grant_created: 'Access given',
  grant_removed: 'Access removed',
  grant_changed: 'Access changed',
  item_restricted: 'Restricted',
  item_unrestricted: 'Opened up',
  link_created: 'Shown in another place',
  link_changed: 'Link changed',
  link_removed: 'Removed from a place',
  platform_role_changed: 'Tool-wide role',
  user_deactivated: 'Deactivated',
  user_activated: 'Reactivated',
  invitation_sent: 'Invitation',
}

export function AccessLogPage() {
  const currentUser = useAuthStore((s) => s.user)
  const canView = isAdministrator(currentUser) || isAuditor(currentUser)

  const { data: events = [], isLoading } = useQuery({
    queryKey: ['access-log'],
    queryFn: async () => (await api.get<AccessEvent[]>('/access-log', { params: { limit: 200 } })).data,
    enabled: canView,
  })

  if (!canView) {
    return (
      <div>
        <PageHeader title="Access log" />
        <Alert variant="info">Only Administrators and Auditors can view the access log.</Alert>
      </div>
    )
  }

  return (
    <div>
      <PageHeader title="Access log" />
      <p className="page-lead">
        Every change to who can do what: roles in departments and projects, access to single folders, files and
        wiki pages (including restricting them and showing a file in another place), tool-wide roles, invitations
        and deactivations. Most recent first.
      </p>
      <Card>
        {isLoading ? (
          <div className="empty-state">Loading…</div>
        ) : events.length === 0 ? (
          <div className="empty-state">Nothing has been recorded yet.</div>
        ) : (
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>When</th>
                  <th>Type</th>
                  <th>What changed</th>
                  <th>Changed by</th>
                </tr>
              </thead>
              <tbody>
                {events.map((event) => (
                  <tr key={event.id}>
                    <td className="text-muted-foreground whitespace-nowrap tabular-nums">
                      {new Date(event.created_at).toLocaleString()}
                    </td>
                    <td className="whitespace-nowrap font-medium">{EVENT_LABEL[event.event_type] ?? event.event_type}</td>
                    <td>
                      {event.summary}
                      {event.details?.self_granted === true && (
                        <Badge variant="warning" className="ml-2">
                          gave themselves access
                        </Badge>
                      )}
                    </td>
                    <td className="text-muted-foreground">{event.actor_label}</td>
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
