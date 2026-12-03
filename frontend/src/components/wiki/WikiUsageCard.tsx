import { Link } from 'react-router-dom'
import { BookOpen } from 'lucide-react'
import { Card, CardHeader, CardTitle } from '@/components/ui/Card'
import { useDocumentWikiPages } from '@/hooks/useWiki'

/** "Used in wiki pages" on a file's own page: the wiki pages (that the
 * viewer can read) which show the file or link to it. Hidden when there are none. */
export function WikiUsageCard({ documentId }: { documentId: string }) {
  const { data: pages = [] } = useDocumentWikiPages(documentId)
  if (pages.length === 0) return null
  return (
    <Card className="mb-4" data-testid="wiki-usage">
      <CardHeader>
        <CardTitle>
          <BookOpen className="w-4 h-4 text-muted-foreground" aria-hidden /> Used in wiki pages
        </CardTitle>
      </CardHeader>
      <ul>
        {pages.map((page) => (
          <li key={page.id} className="flex items-center gap-2 px-4 py-2 border-b border-border last:border-b-0">
            <Link to={`/wiki/${page.id}`} className="min-w-0 truncate text-sm font-semibold text-heading hover:text-primary hover:underline">
              {page.title}
            </Link>
            {page.embedded && (
              <span className="tag-chip tag-chip--accent" title="The file is shown inside this page">
                embedded
              </span>
            )}
            {page.linked && (
              <span className="tag-chip" title="This page has a link to the file">
                linked
              </span>
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}

