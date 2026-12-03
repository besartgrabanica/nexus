import { useDeferredValue, useRef, useState } from 'react'
import {
  Bold,
  BookOpen,
  ChevronDown,
  Code,
  FileText,
  FolderOpen,
  Heading1,
  Heading2,
  Heading3,
  Italic,
  Link2,
  List,
  ListChecks,
  ListOrdered,
  ListTree,
  Minus,
  Paperclip,
  Plus,
  Quote,
  Strikethrough,
  Table,
  TableOfContents,
} from 'lucide-react'
import { DropdownMenu, DropdownMenuItem } from '@/components/ui/DropdownMenu'
import { EmbedFileDialog, FolderPickerDialog } from '@/components/wiki/InsertDialogs'
import { LinkPickerDialog, type LinkTarget } from '@/components/wiki/LinkPickerDialog'
import { WikiMarkdown } from '@/components/wiki/WikiMarkdown'
import { CHILDREN_BLOCK, TOC_BLOCK, embedBlock, filesBlock } from '@/lib/wikiBlocks'
import { cn } from '@/lib/utils'
import type { ScopeRef } from '@/types'

type Mode = 'write' | 'split' | 'preview'

interface Edit {
  text: string
  selectionStart: number
  selectionEnd: number
}

type Transform = (text: string, start: number, end: number) => Edit

/** Wraps the selection in a marker (bold, italic, …); a second click on
 * text that is already wrapped takes the marker off again. */
function wrap(marker: string, placeholder: string): Transform {
  return (text, start, end) => {
    const n = marker.length
    const selected = text.slice(start, end)
    // "**word**" selected including its markers
    if (selected.length >= 2 * n && selected.startsWith(marker) && selected.endsWith(marker)) {
      const inner = selected.slice(n, -n)
      return { text: text.slice(0, start) + inner + text.slice(end), selectionStart: start, selectionEnd: start + inner.length }
    }
    // "word" selected, markers just outside
    if (text.slice(start - n, start) === marker && text.slice(end, end + n) === marker) {
      return {
        text: text.slice(0, start - n) + selected + text.slice(end + n),
        selectionStart: start - n,
        selectionEnd: end - n,
      }
    }
    const body = selected || placeholder
    return {
      text: text.slice(0, start) + marker + body + marker + text.slice(end),
      selectionStart: start + n,
      selectionEnd: start + n + body.length,
    }
  }
}

const LINE_PREFIX_RE = /^(\s*)(#{1,6}\s+|[-*+]\s+\[[ xX]\]\s+|[-*+]\s+|\d{1,9}[.)]\s+|>\s?)?/

/** Starts every line touched by the selection with a prefix (list, quote,
 * heading), replacing a prefix of another kind. Lines that all have it
 * already lose it instead. */
function prefixLines(prefix: (index: number) => string, same: RegExp): Transform {
  return (text, start, end) => {
    const blockStart = text.lastIndexOf('\n', start - 1) + 1
    const nextBreak = text.indexOf('\n', Math.max(end, blockStart))
    const blockEnd = nextBreak === -1 ? text.length : nextBreak
    const lines = text.slice(blockStart, blockEnd).split('\n')
    const filled = lines.filter((line) => line.trim())
    const remove = filled.length > 0 && filled.every((line) => same.test(line))
    let index = 0
    const block = lines
      .map((line) => {
        if (!line.trim() && lines.length > 1) return line
        const [, indent = '', existing = ''] = LINE_PREFIX_RE.exec(line) ?? []
        const rest = line.slice(indent.length + existing.length)
        return remove ? indent + rest : indent + prefix(index++) + rest
      })
      .join('\n')
    return {
      text: text.slice(0, blockStart) + block + text.slice(blockEnd),
      selectionStart: lines.length > 1 ? blockStart : blockStart + block.length,
      selectionEnd: blockStart + block.length,
    }
  }
}

/** Inserts a standalone block, separated from surrounding text by blank lines. */
function insertBlock(block: string, select?: [number, number]): Transform {
  return (text, start, end) => {
    const before = text.slice(0, start)
    const after = text.slice(end)
    const lead = before === '' || before.endsWith('\n\n') ? '' : before.endsWith('\n') ? '\n' : '\n\n'
    const trail = after === '' || after.startsWith('\n\n') ? '' : after.startsWith('\n') ? '\n' : '\n\n'
    const insertAt = before.length + lead.length
    return {
      text: before + lead + block + trail + after,
      selectionStart: insertAt + (select ? select[0] : block.length),
      selectionEnd: insertAt + (select ? select[1] : block.length),
    }
  }
}

const code: Transform = (text, start, end) => {
  const selected = text.slice(start, end)
  if (!selected.includes('\n')) return wrap('`', 'code')(text, start, end)
  const block = '```\n' + selected.replace(/\n$/, '') + '\n```'
  return insertBlock(block)(text, start, end)
}

const webLink: Transform = (text, start, end) => {
  const label = text.slice(start, end) || 'link text'
  const urlStart = start + label.length + 3
  return {
    text: `${text.slice(0, start)}[${label}](https://)${text.slice(end)}`,
    selectionStart: urlStart,
    selectionEnd: urlStart + 'https://'.length,
  }
}

function escapeLinkText(text: string) {
  return text.replace(/[[\]]/g, '\\$&')
}

const TABLE_TEMPLATE = '| Column A | Column B |\n| --- | --- |\n| Value | Value |\n| Value | Value |'
const TASKS_TEMPLATE = '- [ ] First task\n- [ ] Second task'

const bold = wrap('**', 'bold text')
const italic = wrap('*', 'italic text')
const strike = wrap('~~', 'crossed-out text')
const heading = (level: number) => prefixLines(() => `${'#'.repeat(level)} `, new RegExp(`^\\s*#{${level}}\\s`))
const bullets = prefixLines(() => '- ', /^\s*[-*+]\s+(?!\[[ xX]\]\s)/)
const numbers = prefixLines((i) => `${i + 1}. `, /^\s*\d{1,9}[.)]\s/)
const tasks = prefixLines(() => '- [ ] ', /^\s*[-*+]\s+\[[ xX]\]\s/)
const quote = prefixLines(() => '> ', /^\s*>/)

const LIST_ITEM_RE = /^(\s*)(?:([-*+])\s+(\[[ xX]\]\s+)?|(\d{1,9})([.)])\s+)(.*)$/

type Picker = 'page' | 'document' | 'embed' | 'folder' | null

/**
 * The wiki's editor: the page's text on the left with a formatting toolbar,
 * and on the right the page exactly as readers will see it (the same
 * renderer as the page view). Pages are stored as markdown, so what is typed
 * here is what is saved, searched and compared in the history.
 */
export function MarkdownEditor({
  value,
  onChange,
  onSave,
  scope = null,
  pageId,
  heightClass = 'h-[calc(100vh-168px)]',
}: {
  value: string
  onChange: (value: string) => void
  onSave?: () => void
  /** The space the page belongs to: where the file and folder pickers look first. */
  scope?: ScopeRef | null
  /** The page being edited (none while it is being created), for the sub-pages block. */
  pageId?: string
  heightClass?: string
}) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const [mode, setMode] = useState<Mode>('split')
  const [picker, setPicker] = useState<Picker>(null)
  // The textarea loses its selection while a picker dialog is open.
  const savedSelection = useRef<{ start: number; end: number } | null>(null)
  const previewValue = useDeferredValue(value)

  /** Types the change into the textarea the way a keystroke would, so the
   * browser's own undo (Ctrl+Z) steps back through toolbar actions too. */
  function commit(edit: Edit) {
    const el = textareaRef.current
    const next = edit.text
    if (next !== value) {
      let typed = false
      if (el && el.offsetParent !== null && el.value === value) {
        let prefix = 0
        while (prefix < value.length && prefix < next.length && value[prefix] === next[prefix]) prefix++
        let suffix = 0
        while (
          suffix < value.length - prefix &&
          suffix < next.length - prefix &&
          value[value.length - 1 - suffix] === next[next.length - 1 - suffix]
        )
          suffix++
        const inserted = next.slice(prefix, next.length - suffix)
        el.focus()
        el.setSelectionRange(prefix, value.length - suffix)
        try {
          typed = inserted ? document.execCommand('insertText', false, inserted) : document.execCommand('delete')
        } catch {
          typed = false
        }
        typed = typed && el.value === next
      }
      if (!typed) onChange(next)
      // Typed in place: the caret can be put where it belongs right away.
      else el?.setSelectionRange(edit.selectionStart, edit.selectionEnd)
    }
    requestAnimationFrame(() => {
      const current = textareaRef.current
      if (!current) return
      current.focus()
      current.setSelectionRange(edit.selectionStart, edit.selectionEnd)
    })
  }

  function apply(transform: Transform, selection?: { start: number; end: number }) {
    const textarea = textareaRef.current
    const start = selection?.start ?? textarea?.selectionStart ?? value.length
    const end = selection?.end ?? textarea?.selectionEnd ?? value.length
    commit(transform(value, start, end))
  }

  function openPicker(kind: Exclude<Picker, null>) {
    const textarea = textareaRef.current
    savedSelection.current = textarea ? { start: textarea.selectionStart, end: textarea.selectionEnd } : null
    setPicker(kind)
  }

  /** Closes the picker and runs the insertion where the cursor was. */
  function finishPicker(transform: Transform) {
    const selection = savedSelection.current ?? undefined
    setPicker(null)
    if (mode === 'preview') setMode('split')
    // Let the dialog unmount and the textarea become visible before typing into it.
    requestAnimationFrame(() => apply(transform, selection))
  }

  function handlePickLink(target: LinkTarget) {
    finishPicker((text, start, end) => {
      const label = text.slice(start, end) || escapeLinkText(target.title)
      const link = `[${label}](${target.href})`
      return {
        text: text.slice(0, start) + link + text.slice(end),
        selectionStart: start + link.length,
        selectionEnd: start + link.length,
      }
    })
  }

  /** Enter inside a list starts the next item; Enter on an empty item ends the list. */
  function continueList(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    const el = e.currentTarget
    if (el.selectionStart !== el.selectionEnd) return false
    const caret = el.selectionStart
    const lineStart = value.lastIndexOf('\n', caret - 1) + 1
    const lineEndBreak = value.indexOf('\n', caret)
    const lineEnd = lineEndBreak === -1 ? value.length : lineEndBreak
    if (caret !== lineEnd) return false
    const match = LIST_ITEM_RE.exec(value.slice(lineStart, lineEnd))
    if (!match) return false
    const [, indent, bullet, box, number, delimiter, rest] = match
    if (!rest.trim()) {
      commit({ text: value.slice(0, lineStart) + value.slice(lineEnd), selectionStart: lineStart, selectionEnd: lineStart })
      return true
    }
    const marker = bullet ? `${bullet} ${box ? '[ ] ' : ''}` : `${Number(number) + 1}${delimiter} `
    const insert = `\n${indent}${marker}`
    commit({
      text: value.slice(0, caret) + insert + value.slice(caret),
      selectionStart: caret + insert.length,
      selectionEnd: caret + insert.length,
    })
    return true
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey && !e.nativeEvent.isComposing) {
      if (continueList(e)) e.preventDefault()
      return
    }
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return
    const key = e.key.toLowerCase()
    if (key === 'b') apply(bold)
    else if (key === 'i') apply(italic)
    else if (key === 'k') apply(webLink)
    else if (key === 's' && onSave) onSave()
    else return
    e.preventDefault()
  }

  const tools: { label: string; icon: typeof Bold; run: () => void; separatorBefore?: boolean }[] = [
    { label: 'Large heading', icon: Heading1, run: () => apply(heading(1)) },
    { label: 'Heading', icon: Heading2, run: () => apply(heading(2)) },
    { label: 'Small heading', icon: Heading3, run: () => apply(heading(3)) },
    { label: 'Bold (Ctrl+B)', icon: Bold, run: () => apply(bold), separatorBefore: true },
    { label: 'Italic (Ctrl+I)', icon: Italic, run: () => apply(italic) },
    { label: 'Strikethrough', icon: Strikethrough, run: () => apply(strike) },
    { label: 'Link (Ctrl+K)', icon: Link2, run: () => apply(webLink) },
    { label: 'Bulleted list', icon: List, run: () => apply(bullets), separatorBefore: true },
    { label: 'Numbered list', icon: ListOrdered, run: () => apply(numbers) },
    { label: 'Task list', icon: ListChecks, run: () => apply(tasks) },
    { label: 'Quote', icon: Quote, run: () => apply(quote), separatorBefore: true },
    { label: 'Code', icon: Code, run: () => apply(code) },
    { label: 'Table', icon: Table, run: () => apply(insertBlock(TABLE_TEMPLATE, [2, 10])) },
    { label: 'Divider line', icon: Minus, run: () => apply(insertBlock('---')) },
  ]

  const inserts: { label: string; hint: string; icon: typeof Bold; run: () => void }[] = [
    { label: 'Link to another page', hint: 'Pick a wiki page', icon: BookOpen, run: () => openPicker('page') },
    { label: 'Link to a file', hint: 'A link that opens the file', icon: FileText, run: () => openPicker('document') },
    { label: 'Show a file in the page', hint: 'With a preview', icon: Paperclip, run: () => openPicker('embed') },
    { label: 'Table of contents', hint: 'From this page’s headings', icon: TableOfContents, run: () => apply(insertBlock(TOC_BLOCK)) },
    { label: 'List of sub-pages', hint: 'Stays up to date', icon: ListTree, run: () => apply(insertBlock(CHILDREN_BLOCK)) },
    { label: 'Files from a folder', hint: 'Stays up to date', icon: FolderOpen, run: () => openPicker('folder') },
    { label: 'Task list', hint: 'Boxes people can tick', icon: ListChecks, run: () => apply(insertBlock(TASKS_TEMPLATE, [6, 16])) },
  ]

  const toolsDisabled = mode === 'preview'
  const modes: { key: Mode; label: string; className?: string }[] = [
    { key: 'write', label: 'Write' },
    // Side by side needs room; on narrow screens it is Write or Preview.
    { key: 'split', label: 'Side by side', className: 'hidden lg:block' },
    { key: 'preview', label: 'Preview' },
  ]

  return (
    <div
      className={cn('border border-border rounded-xl bg-card shadow-card flex flex-col min-h-[360px]', heightClass)}
      data-testid="wiki-editor"
    >
      <div className="flex items-center gap-0.5 px-2 py-1.5 border-b border-topbar-border rounded-t-xl bg-card flex-wrap" role="toolbar" aria-label="Formatting">
        {tools.map((tool) => (
          <span key={tool.label} className="flex items-center">
            {tool.separatorBefore && <span className="w-px h-5 bg-border mx-1.5" />}
            <button
              type="button"
              onMouseDown={(e) => e.preventDefault()}
              onClick={tool.run}
              disabled={toolsDisabled}
              title={tool.label}
              aria-label={tool.label}
              className="p-1.5 rounded text-muted-foreground hover:bg-accent hover:text-heading disabled:opacity-40 disabled:pointer-events-none"
            >
              <tool.icon className="w-4 h-4" />
            </button>
          </span>
        ))}
        <span className="w-px h-5 bg-border mx-1.5" />
        <DropdownMenu
          align="start"
          trigger={
            <button
              type="button"
              onMouseDown={(e) => e.preventDefault()}
              disabled={toolsDisabled}
              aria-label="Insert"
              className="inline-flex items-center gap-1 h-[26px] px-2 rounded border border-border text-xs font-medium text-foreground hover:bg-accent disabled:opacity-40 disabled:pointer-events-none"
            >
              <Plus className="w-3.5 h-3.5" /> Insert <ChevronDown className="w-3 h-3 text-muted-foreground" />
            </button>
          }
        >
          {inserts.map((item) => (
            <DropdownMenuItem key={item.label} onClick={item.run}>
              <item.icon className="w-4 h-4" />
              <span>
                {item.label}
                <span className="ml-2 text-xs text-muted-foreground">{item.hint}</span>
              </span>
            </DropdownMenuItem>
          ))}
        </DropdownMenu>

        <div className="ml-auto flex rounded-md border border-border overflow-hidden text-xs">
          {modes.map((m) => {
            // Below the side-by-side width, "split" behaves as Write.
            const pressed = mode === m.key
            return (
              <button
                key={m.key}
                type="button"
                onClick={() => setMode(m.key)}
                aria-pressed={pressed}
                className={cn(
                  'px-2.5 py-1 font-medium border-l border-border first:border-l-0',
                  pressed ? 'bg-primary text-white' : 'bg-card text-muted-foreground hover:bg-accent hover:text-heading',
                  m.key === 'write' && mode === 'split' && 'max-lg:bg-primary max-lg:text-white',
                  m.className,
                )}
              >
                {m.label}
              </button>
            )
          })}
        </div>
      </div>

      <div className="flex-1 min-h-0 flex rounded-b-xl overflow-hidden">
        <textarea
          ref={textareaRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          spellCheck
          aria-label="Page text"
          placeholder="Write the page here. Use the toolbar for headings, lists and tables, and Insert for links, files and lists that fill themselves in."
          className={cn(
            'h-full resize-none p-4 font-mono text-[0.82rem] leading-relaxed bg-card text-foreground focus:outline-none focus:shadow-[inset_0_0_0_2px_rgba(var(--primary-rgb),0.25)]',
            mode === 'preview' ? 'hidden' : mode === 'split' ? 'w-full lg:w-1/2 lg:border-r lg:border-border' : 'w-full',
          )}
        />
        <div
          className={cn(
            'h-full overflow-y-auto p-4',
            mode === 'write' ? 'hidden' : mode === 'split' ? 'hidden lg:block lg:w-1/2' : 'w-full',
          )}
          data-testid="wiki-editor-preview"
          aria-label="Preview"
        >
          {previewValue.trim() ? (
            <WikiMarkdown content={previewValue} pageId={pageId} />
          ) : (
            <p className="text-sm text-muted-foreground">Nothing to preview yet.</p>
          )}
        </div>
      </div>

      <LinkPickerDialog
        mode={picker === 'page' || picker === 'document' ? picker : null}
        onClose={() => setPicker(null)}
        onPick={handlePickLink}
      />
      <EmbedFileDialog
        open={picker === 'embed'}
        scope={scope}
        onClose={() => setPicker(null)}
        onPick={(documentId, versionNumber) => finishPicker(insertBlock(embedBlock(documentId, versionNumber)))}
      />
      <FolderPickerDialog
        open={picker === 'folder'}
        scope={scope}
        onClose={() => setPicker(null)}
        onPick={(folderId) => finishPicker(insertBlock(filesBlock(folderId)))}
      />
    </div>
  )
}
