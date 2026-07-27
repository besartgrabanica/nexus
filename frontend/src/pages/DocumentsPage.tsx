import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Search } from 'lucide-react'
import { useDocuments } from '@/hooks/useDocuments'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Badge, STATUS_VARIANT } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'
import { UploadDialog } from '@/components/documents/UploadDialog'
import { formatDate } from '@/lib/utils'

export function DocumentsPage() {
  const [q, setQ] = useState('')
  const [docType, setDocType] = useState('')
  const [uploadOpen, setUploadOpen] = useState(false)

  const { data: documents = [], isLoading } = useDocuments({ q: q || undefined, doc_type: docType || undefined })

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">Documents</h1>
        <Button onClick={() => setUploadOpen(true)}>
          <Plus className="w-4 h-4" /> Upload
        </Button>
      </div>

      <div className="flex gap-2 mb-4">
        <div className="relative flex-1">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <Input placeholder="Search by title…" value={q} onChange={(e) => setQ(e.target.value)} className="pl-9" />
        </div>
        <Input placeholder="Filter by type…" value={docType} onChange={(e) => setDocType(e.target.value)} className="w-56" />
      </div>

      <Card>
        {isLoading ? (
          <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>
        ) : documents.length === 0 ? (
          <div className="p-8 text-center text-sm text-muted-foreground">No documents found.</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground border-b border-border">
              <tr>
                <th className="px-5 py-3 font-medium">Title</th>
                <th className="px-5 py-3 font-medium">Type</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 font-medium">Tags</th>
                <th className="px-5 py-3 font-medium">Updated</th>
              </tr>
            </thead>
            <tbody>
              {documents.map((doc) => (
                <tr key={doc.id} className="border-b border-border last:border-0 hover:bg-accent/50">
                  <td className="px-5 py-3">
                    <Link to={`/documents/${doc.id}`} className="font-medium hover:text-primary">
                      {doc.title}
                    </Link>
                  </td>
                  <td className="px-5 py-3 text-muted-foreground">{doc.doc_type}</td>
                  <td className="px-5 py-3">
                    <Badge variant={STATUS_VARIANT[doc.status]}>{doc.status}</Badge>
                  </td>
                  <td className="px-5 py-3 text-muted-foreground">{doc.tags.join(', ')}</td>
                  <td className="px-5 py-3 text-muted-foreground">{formatDate(doc.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} />
    </div>
  )
}
