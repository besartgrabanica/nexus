import { PageHeader } from '@/components/layout/PageHeader'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { RotateCcw, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { formatDateTime } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { Document } from '@/types'

export function RecycleBinPage() {
  const queryClient = useQueryClient()
  const { data: documents = [], isLoading } = useQuery({
    queryKey: ['recycle-bin'],
    queryFn: async () => (await api.get<Document[]>('/documents/recycle-bin')).data,
  })

  const restoreMutation = useMutation({
    mutationFn: async (documentId: string) => api.post(`/documents/${documentId}/restore`),
    onSuccess: () => {
      toast('Document restored')
      queryClient.invalidateQueries({ queryKey: ['recycle-bin'] })
      queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
    onError: () => toast('Could not restore — check your permissions.', 'destructive'),
  })

  return (
    <div>
      <PageHeader title="Recycle bin" />
      <p className="page-lead">
        Deleted documents stay here until their purge date and can be restored until then.
      </p>

      <Card>
        {isLoading ? (
          <div className="empty-state">Loading…</div>
        ) : documents.length === 0 ? (
          <div className="empty-state">
            <Trash2 className="w-8 h-8 mx-auto mb-2 opacity-60" aria-hidden />
            Recycle bin is empty.
          </div>
        ) : (
          <div className="table-responsive">
          <table className="data-table">
            <thead>
              <tr>
                <th>Title</th>
                <th>Deleted by</th>
                <th>Purge date</th>
                <th className="text-right">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {documents.map((doc) => (
                <tr key={doc.id}>
                  <td>
                    <Link to={`/documents/${doc.id}`} className="font-semibold text-heading hover:text-primary hover:underline">
                      {doc.title}
                    </Link>
                  </td>
                  <td className="text-muted-foreground">{doc.deleted_by ?? '—'}</td>
                  <td className="text-muted-foreground whitespace-nowrap">{doc.purge_after ? formatDateTime(doc.purge_after) : '—'}</td>
                  <td className="text-right whitespace-nowrap">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => restoreMutation.mutate(doc.id)}
                      loading={restoreMutation.isPending}
                    >
                      <RotateCcw className="w-3.5 h-3.5" /> Restore
                    </Button>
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
