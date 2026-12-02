import { useState } from 'react'
import { Link } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Sparkles } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Textarea } from '@/components/ui/Input'
import { Card } from '@/components/ui/Card'
import { ScopePicker } from '@/components/org/ScopePicker'
import { useAiQuery } from '@/hooks/useAiQuery'
import { MARKDOWN_CONTENT_CLASSES } from '@/lib/preview'
import { cn } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { AiQueryResponse, ScopeRef } from '@/types'

export function AiQueryPage() {
  const [question, setQuestion] = useState('')
  const [scope, setScope] = useState<ScopeRef | null>(null)
  const [result, setResult] = useState<AiQueryResponse | null>(null)
  const aiQuery = useAiQuery()

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!question.trim()) return
    aiQuery.mutate(
      { question: question.trim(), scope },
      {
        onSuccess: setResult,
        onError: () => toast('Could not get an answer — please try again', 'destructive'),
      },
    )
  }

  return (
    <div className="p-6 max-w-7xl">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">Ask AI</h1>
      </div>

      <Card className="p-5 mb-6">
        <form onSubmit={handleSubmit} className="space-y-3">
          <Textarea
            placeholder="Ask a question about the documents and wiki pages you have access to…"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            rows={3}
          />
          <div className="flex items-end justify-between gap-4">
            <div className="w-80">
              <div className="text-xs font-medium text-muted-foreground mb-1.5">Scope (optional)</div>
              <ScopePicker value={scope} onChange={setScope} />
            </div>
            <Button type="submit" loading={aiQuery.isPending} disabled={!question.trim()}>
              <Sparkles className="w-4 h-4" /> Ask
            </Button>
          </div>
        </form>
      </Card>

      {aiQuery.isPending ? (
        <Card className="p-8 text-center text-sm text-muted-foreground">Thinking…</Card>
      ) : result ? (
        <Card className="p-5">
          <div className={cn(MARKDOWN_CONTENT_CLASSES)}>
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{result.answer}</ReactMarkdown>
          </div>
          {result.citations.length > 0 && (
            <div className="mt-5 pt-4 border-t border-border">
              <div className="text-xs font-medium text-muted-foreground mb-2">Sources</div>
              <ul className="space-y-1.5">
                {result.citations.map((citation, i) => (
                  <li key={`${citation.page_id ?? citation.document_id}-${citation.chunk_index}-${i}`} className="text-sm">
                    <Link
                      to={citation.source_type === 'page' ? `/wiki/${citation.page_id}` : `/documents/${citation.document_id}`}
                      className="font-medium hover:text-primary"
                    >
                      {citation.document_title}
                    </Link>
                    {citation.source_type === 'page' && (
                      <span className="ml-2 text-xs text-muted-foreground">Wiki page</span>
                    )}
                    <div className="text-xs text-muted-foreground line-clamp-1">{citation.snippet}</div>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Card>
      ) : null}
    </div>
  )
}
