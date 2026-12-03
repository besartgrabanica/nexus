import { useState } from 'react'
import { File, LayoutTemplate } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader, CardTitle } from '@/components/ui/Card'
import { WikiMarkdown } from '@/components/wiki/WikiMarkdown'
import { useWikiTemplate } from '@/hooks/useWiki'
import { cn } from '@/lib/utils'
import type { WikiTemplate, WikiTemplateSummary } from '@/types'

export function templateScopeLabel(template: Pick<WikiTemplateSummary, 'scope'>) {
  return template.scope === 'global' ? 'Company-wide' : 'This space'
}

/** First step of "New page": start blank, or from one of the templates
 * offered here (the company-wide ones and this space's own). */
export function TemplateChooser({
  templates,
  onChoose,
}: {
  templates: WikiTemplateSummary[]
  /** null = a blank page. */
  onChoose: (template: WikiTemplate | null) => void
}) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const { data: template, isLoading, isError } = useWikiTemplate(selectedId)
  const selected = templates.find((t) => t.id === selectedId)

  const option = (id: string | null, icon: typeof File, name: string, description: string, tag?: string) => (
    <li key={id ?? 'blank'}>
      <button
        type="button"
        onClick={() => setSelectedId(id)}
        onDoubleClick={() => id === null && onChoose(null)}
        aria-pressed={selectedId === id}
        className={cn(
          'w-full text-left px-4 py-3 flex items-start gap-3 border-b border-border hover:bg-muted',
          selectedId === id && 'bg-primary-light shadow-[inset_2px_0_0_var(--primary)] hover:bg-primary-light',
        )}
      >
        {(() => {
          const Icon = icon
          return <Icon className="w-4 h-4 mt-0.5 text-muted-foreground shrink-0" aria-hidden />
        })()}
        <span className="flex-1 min-w-0">
          <span className="flex items-center gap-2">
            <span className="font-semibold text-sm text-heading truncate">{name}</span>
            {tag && <span className="tag-chip shrink-0">{tag}</span>}
          </span>
          {description && <span className="block text-xs text-muted-foreground mt-0.5">{description}</span>}
        </span>
      </button>
    </li>
  )

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-4 items-start" data-testid="template-chooser">
      <Card className="lg:col-span-2 overflow-hidden">
        <CardHeader>
          <CardTitle>Start from</CardTitle>
        </CardHeader>
        <ul className="max-h-[calc(100vh-290px)] min-h-[120px] overflow-y-auto [&>li:last-child>button]:border-b-0">
          {option(null, File, 'Blank page', 'Start with an empty page.')}
          {templates.map((t) => option(t.id, LayoutTemplate, t.name, t.description, templateScopeLabel(t)))}
        </ul>
      </Card>

      <Card className="lg:col-span-3">
        <CardHeader>
          <CardTitle>{selected ? `Preview of “${selected.name}”` : 'Blank page'}</CardTitle>
          <Button
            onClick={() => onChoose(selectedId === null ? null : (template ?? null))}
            disabled={selectedId !== null && !template}
            loading={selectedId !== null && isLoading}
          >
            {selectedId === null ? 'Start with a blank page' : 'Use this template'}
          </Button>
        </CardHeader>
        <div className="p-5 max-h-[calc(100vh-290px)] overflow-y-auto">
          {selectedId === null ? (
            <p className="text-sm text-muted-foreground">
              An empty page. Pick a template on the left to start with headings and text already in place — you can change
              everything afterwards.
            </p>
          ) : isError ? (
            <p className="text-sm text-destructive">This template can’t be opened. Choose another one.</p>
          ) : !template ? (
            <p className="text-sm text-muted-foreground">Loading…</p>
          ) : template.content.trim() ? (
            <WikiMarkdown content={template.content} />
          ) : (
            <p className="text-sm text-muted-foreground italic">This template is empty.</p>
          )}
        </div>
      </Card>
    </div>
  )
}
