import { Link, useParams } from 'react-router-dom'
import { ExternalLink } from 'lucide-react'
import { useItemAccess } from '@/hooks/useAccess'
import { AccessPanel, RestrictedBadge } from '@/components/access/AccessPanel'
import { PageHeader } from '@/components/layout/PageHeader'
import { Alert } from '@/components/ui/Alert'
import { Card, CardContent } from '@/components/ui/Card'
import { KIND_LABEL, KIND_NOUN, itemPath } from '@/lib/access'
import type { AccessKind } from '@/types'

const KINDS: AccessKind[] = ['folder', 'document', 'page']

/** The access list of one folder, file or wiki page on a page of its own.
 * This is how Administrators manage access: they decide who gets in, but
 * can't open (or browse to) the content itself — so they arrive here by a
 * link, or when they open an item's address directly. */
export function ManageAccessPage() {
  const { kind, id } = useParams<{ kind: string; id: string }>()
  const validKind = KINDS.includes(kind as AccessKind) ? (kind as AccessKind) : null
  const { data: access } = useItemAccess(validKind ?? 'folder', id, Boolean(validKind))

  if (!validKind || !id) {
    return (
      <div>
        <PageHeader title="Access" />
        <Alert variant="warning">This address does not point to a folder, file or wiki page.</Alert>
      </div>
    )
  }

  return (
    <div>
      <PageHeader
        title={
          access ? (
            <>
              {access.name} {access.restricted && <RestrictedBadge kind={validKind} label className="ml-1.5" />}
            </>
          ) : (
            'Access'
          )
        }
        documentTitle={access ? `Access to ${access.name}` : 'Access'}
        parents={[{ label: `Access to ${KIND_NOUN[validKind]}` }]}
      />
      <Card className="max-w-3xl">
        <CardContent>
          <AccessPanel kind={validKind} id={id} />
          {access?.my_role && (
            <p className="mt-4 pt-3 border-t border-border text-sm">
              <Link to={itemPath(validKind, id)} className="inline-flex items-center gap-1.5 text-primary hover:underline">
                <ExternalLink className="w-3.5 h-3.5" aria-hidden /> Open this {KIND_LABEL[validKind].toLowerCase()}
              </Link>
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
