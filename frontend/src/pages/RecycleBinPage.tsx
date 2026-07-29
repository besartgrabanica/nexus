import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { RotateCcw } from 'lucide-react'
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
    <div className="p-6 max-w-4xl mx-auto">
      <h1 className="text-xl font-bold mb-6">Recycle bin</h1>

      <Card>
        {isLoading ? (
          <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
        ) : documents.length === 0 ? (
          <div className="p-8 text-center text-sm text-muted-foreground">Recycle bin is empty.</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground border-b border-border">
              <tr>
                <th className="px-5 py-3 font-medium">Title</th>
                <th className="px-5 py-3 font-medium">Deleted by</th>
                <th className="px-5 py-3 font-medium">Purge date</th>
                <th className="px-5 py-3 font-medium" />
              </tr>
            </thead>
            <tbody>
              {documents.map((doc) => (
                <tr key={doc.id} className="border-b border-border last:border-0">
                  <td className="px-5 py-3">
                    <Link to={`/documents/${doc.id}`} className="font-medium hover:text-primary">
                      {doc.title}
                    </Link>
                  </td>
                  <td className="px-5 py-3 text-muted-foreground">{doc.deleted_by ?? '—'}</td>
                  <td className="px-5 py-3 text-muted-foreground">{doc.purge_after ? formatDateTime(doc.purge_after) : '—'}</td>
                  <td className="px-5 py-3">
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
        )}
      </Card>
    </div>
  )
}
