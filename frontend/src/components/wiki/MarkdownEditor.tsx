import { useRef, useState } from 'react'
import {
  Bold,
  BookOpen,
  Code,
  FileText,
  Heading2,
  Heading3,
  Italic,
  Link2,
  List,
  ListChecks,
  ListOrdered,
  Minus,
  Quote,
  Table,
} from 'lucide-react'
import { LinkPickerDialog, type LinkTarget } from '@/components/wiki/LinkPickerDialog'
import { WikiMarkdown } from '@/components/wiki/WikiMarkdown'
import { cn } from '@/lib/utils'

type Mode = 'write' | 'split' | 'preview'

interface Edit {
  text: string
  selectionStart: number
  selectionEnd: number
}

type Transform = (text: string, start: number, end: number) => Edit

function wrap(before: string, after: string, placeholder: string): Transform {
  return (text, start, end) => {
    const selected = text.slice(start, end) || placeholder
    return {
      text: text.slice(0, start) + before + selected + after + text.slice(end),
      selectionStart: start + before.length,
      selectionEnd: start + before.length + selected.length,
    }
  }
}

/** Prefixes every line touched by the selection (lists, quotes, headings). */
function prefixLines(prefix: (index: number) => string): Transform {
  return (text, start, end) => {
    const blockStart = text.lastIndexOf('\n', start - 1) + 1
    const nextBreak = text.indexOf('\n', end)
    const blockEnd = nextBreak === -1 ? text.length : nextBreak
    const block = text
      .slice(blockStart, blockEnd)
      .split('\n')
      .map((line, i) => prefix(i) + line)
      .join('\n')
    return {
      text: text.slice(0, blockStart) + block + text.slice(blockEnd),
      selectionStart: blockStart,
      selectionEnd: blockStart + block.length,
    }
  }
}

/** Inserts a standalone block, separated from surrounding text by blank lines. */
function insertBlock(block: string): Transform {
  return (text, start, end) => {
    const before = text.slice(0, start)
    const after = text.slice(end)
    const lead = before === '' || before.endsWith('\n\n') ? '' : before.endsWith('\n') ? '\n' : '\n\n'
    const trail = after === '' || after.startsWith('\n\n') ? '' : after.startsWith('\n') ? '\n' : '\n\n'
    const insertAt = before.length + lead.length
    return {
      text: before + lead + block + trail + after,
      selectionStart: insertAt,
      selectionEnd: insertAt + block.length,
    }
  }
}

function escapeLinkText(text: string) {
  return text.replace(/[[\]]/g, '\\$&')
}

const TABLE_TEMPLATE = '| Column A | Column B |\n| --- | --- |\n| Value | Value |'

/** Markdown source editor with a formatting toolbar and a live preview.
 * Pages are stored as markdown, so what is typed here is exactly what is
 * saved, searched and diffed. */
export function MarkdownEditor({
  value,
  onChange,
  onSave,
}: {
  value: string
  onChange: (value: string) => void
  onSave?: () => void
}) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const [mode, setMode] = useState<Mode>('split')
  const [picker, setPicker] = useState<'page' | 'document' | null>(null)
  // The textarea loses its selection while a picker dialog is open.
  const savedSelection = useRef<{ start: number; end: number } | null>(null)

  function apply(transform: Transform, selection?: { start: number; end: number }) {
    const textarea = textareaRef.current
    const start = selection?.start ?? textarea?.selectionStart ?? value.length
    const end = selection?.end ?? textarea?.selectionEnd ?? value.length
    const edit = transform(value, start, end)
    onChange(edit.text)
    requestAnimationFrame(() => {
      const el = textareaRef.current
      if (!el) return
      el.focus()
      el.setSelectionRange(edit.selectionStart, edit.selectionEnd)
    })
  }

  function openPicker(kind: 'page' | 'document') {
    const textarea = textareaRef.current
    savedSelection.current = textarea ? { start: textarea.selectionStart, end: textarea.selectionEnd } : null
    setPicker(kind)
  }

  function handlePick(target: LinkTarget) {
    const selection = savedSelection.current ?? undefined
    setPicker(null)
    if (mode === 'preview') setMode('split')
    apply((text, start, end) => {
      const label = text.slice(start, end) || escapeLinkText(target.title)
      const link = `[${label}](${target.href})`
      return {
        text: text.slice(0, start) + link + text.slice(end),
        selectionStart: start + link.length,
        selectionEnd: start + link.length,
      }
    }, selection)
  }

  const insertLink: Transform = (text, start, end) => {
    const label = text.slice(start, end) || 'link text'
    const urlStart = start + label.length + 3
    return {
      text: `${text.slice(0, start)}[${label}](https://)${text.slice(end)}`,
      selectionStart: urlStart,
      selectionEnd: urlStart + 'https://'.length,
    }
  }

  const tools: { label: string; icon: typeof Bold; run: () => void; separatorBefore?: boolean }[] = [
    { label: 'Bold (Ctrl+B)', icon: Bold, run: () => apply(wrap('**', '**', 'bold text')) },
    { label: 'Italic (Ctrl+I)', icon: Italic, run: () => apply(wrap('*', '*', 'italic text')) },
    { label: 'Heading', icon: Heading2, run: () => apply(prefixLines(() => '## ')), separatorBefore: true },
    { label: 'Sub-heading', icon: Heading3, run: () => apply(prefixLines(() => '### ')) },
    { label: 'Bulleted list', icon: List, run: () => apply(prefixLines(() => '- ')), separatorBefore: true },
    { label: 'Numbered list', icon: ListOrdered, run: () => apply(prefixLines((i) => `${i + 1}. `)) },
    { label: 'Checklist', icon: ListChecks, run: () => apply(prefixLines(() => '- [ ] ')) },
    { label: 'Quote', icon: Quote, run: () => apply(prefixLines(() => '> ')) },
    { label: 'Code', icon: Code, run: () => apply(wrap('`', '`', 'code')), separatorBefore: true },
    { label: 'Table', icon: Table, run: () => apply(insertBlock(TABLE_TEMPLATE)) },
    { label: 'Divider', icon: Minus, run: () => apply(insertBlock('---')) },
    { label: 'Web link (Ctrl+K)', icon: Link2, run: () => apply(insertLink), separatorBefore: true },
    { label: 'Link to a wiki page', icon: BookOpen, run: () => openPicker('page') },
    { label: 'Link to a document', icon: FileText, run: () => openPicker('document') },
  ]

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return
    const key = e.key.toLowerCase()
    if (key === 'b') apply(wrap('**', '**', 'bold text'))
    else if (key === 'i') apply(wrap('*', '*', 'italic text'))
    else if (key === 'k') apply(insertLink)
    else if (key === 's' && onSave) onSave()
    else return
    e.preventDefault()
  }

  return (
    <div className="border border-border rounded-xl bg-card overflow-hidden flex flex-col h-[calc(100vh-19rem)] min-h-[360px]">
      <div className="flex items-center gap-0.5 px-2 py-1.5 border-b border-border bg-muted/40 flex-wrap">
        {tools.map((tool) => (
          <span key={tool.label} className="flex items-center">
            {tool.separatorBefore && <span className="w-px h-5 bg-border mx-1.5" />}
            <button
              type="button"
              onClick={tool.run}
              disabled={mode === 'preview'}
              title={tool.label}
              aria-label={tool.label}
              className="p-1.5 rounded text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-40 disabled:pointer-events-none"
            >
              <tool.icon className="w-4 h-4" />
            </button>
          </span>
        ))}
        <div className="ml-auto flex rounded-md border border-border overflow-hidden text-xs">
          {(['write', 'split', 'preview'] as Mode[]).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              aria-pressed={mode === m}
              className={cn(
                'px-2.5 py-1 capitalize',
                mode === m ? 'bg-primary text-white' : 'bg-card text-muted-foreground hover:bg-accent',
              )}
            >
              {m}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 min-h-0 flex">
        {mode !== 'preview' && (
          <textarea
            ref={textareaRef}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            spellCheck
            aria-label="Page content (markdown)"
            placeholder="Write the page here. Use the toolbar, or type markdown directly."
            className={cn(
              'h-full resize-none p-4 font-mono text-[0.82rem] leading-relaxed bg-card focus:outline-none',
              mode === 'split' ? 'w-1/2 border-r border-border' : 'w-full',
            )}
          />
        )}
        {mode !== 'write' && (
          <div className={cn('h-full overflow-y-auto p-5', mode === 'split' ? 'w-1/2' : 'w-full')}>
            {value.trim() ? (
              <WikiMarkdown content={value} />
            ) : (
              <p className="text-sm text-muted-foreground">Nothing to preview yet.</p>
            )}
          </div>
        )}
      </div>

      <LinkPickerDialog mode={picker} onClose={() => setPicker(null)} onPick={handlePick} />
    </div>
  )
}
