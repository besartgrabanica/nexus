import { Link } from 'react-router-dom'
import { BookOpen, FileText, Folder as FolderIcon } from 'lucide-react'
import { useSharedWithMe } from '@/hooks/useAccess'
import { PageHeader } from '@/components/layout/PageHeader'
import { Alert } from '@/components/ui/Alert'
import { Badge, ROLE_VARIANT } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'
import { KIND_LABEL, capitalize, itemPath } from '@/lib/access'
import { ROLE_HINT, ROLE_LABEL } from '@/lib/roles'
import { formatDate } from '@/lib/utils'
import type { AccessKind } from '@/types'

const KIND_ICON: Record<AccessKind, typeof FileText> = {
  folder: FolderIcon,
  document: FileText,
  page: BookOpen,
}

/** Folders, files and wiki pages that were given to me (or one of my teams)
 * directly — the way in to things inside units I otherwise can't browse. */
export function SharedWithMePage() {
  const { data: items = [], isLoading, error } = useSharedWithMe()

  return (
    <div>
      <PageHeader title="Shared with me" />
      <p className="page-lead">
        Folders, files and wiki pages that someone gave to you or to one of your teams directly — including ones in
        departments and projects you are not a member of.
      </p>
      {error ? (
        <Alert variant="danger">Could not load what is shared with you. Please try again.</Alert>
      ) : (
        <Card>
          {isLoading ? (
            <div className="empty-state">Loading…</div>
          ) : items.length === 0 ? (
            <div className="empty-state">
              <div className="font-semibold text-heading mb-1">Nothing has been shared with you yet</div>
              When a colleague adds you to a folder, a file or a wiki page, it shows up here.
            </div>
          ) : (
            <div className="table-responsive">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Type</th>
                    <th>Your role</th>
                    <th>Download</th>
                    <th>Where it lives</th>
                    <th>Shared</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => {
                    const Icon = KIND_ICON[item.kind]
                    return (
                      <tr key={`${item.kind}:${item.id}`}>
                        <td>
                          <Link
                            to={itemPath(item.kind, item.id)}
                            className="inline-flex items-center gap-2 font-semibold text-heading hover:text-primary hover:underline"
                          >
                            <Icon className="w-4 h-4 shrink-0 text-muted-foreground" aria-hidden />
                            {item.name}
                          </Link>
                        </td>
                        <td className="text-muted-foreground whitespace-nowrap">{KIND_LABEL[item.kind]}</td>
                        <td>
                          <Badge variant={ROLE_VARIANT[item.role]} title={ROLE_HINT[item.role]}>
                            {ROLE_LABEL[item.role]}
                          </Badge>
                        </td>
                        <td className="whitespace-nowrap">
                          {item.can_download ? (
                            <Badge dot variant="success">
                              Yes
                            </Badge>
                          ) : (
                            <Badge dot variant="muted" title="You can read it here, with your name shown on it, but not take a copy">
                              No — view only
                            </Badge>
                          )}
                        </td>
                        <td className="text-muted-foreground">{capitalize(item.location)}</td>
                        <td className="text-muted-foreground whitespace-nowrap">{formatDate(item.shared_at)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  )
}
