import { FileText, FileCode, FileImage, File } from 'lucide-react'
import { previewKindForMime, PREVIEW_KIND_LABEL, type PreviewKind } from '@/lib/preview'
import { cn } from '@/lib/utils'

/** Branded badges (colored square = Microsoft Office formats, colored circle
 * = LibreOffice/ODF formats — shape is the primary distinguishing signal,
 * since both suites' apps use similar blue/green brand colors and a single
 * letter mark alone wouldn't read as clearly different at a glance). */
const BADGE_BY_KIND: Partial<Record<PreviewKind, { letter: string; className: string; shape: 'square' | 'circle' }>> = {
  docx: { letter: 'W', className: 'bg-[#2B579A]', shape: 'square' },
  xlsx: { letter: 'X', className: 'bg-[#217346]', shape: 'square' },
  odt: { letter: 'W', className: 'bg-teal-700', shape: 'circle' },
  ods: { letter: 'C', className: 'bg-orange-600', shape: 'circle' },
  odp: { letter: 'I', className: 'bg-amber-700', shape: 'circle' },
}

const ICON_BY_KIND: Partial<Record<PreviewKind, { Icon: typeof File; className: string }>> = {
  pdf: { Icon: FileText, className: 'text-red-600 dark:text-red-400' },
  xml: { Icon: FileCode, className: 'text-purple-600 dark:text-purple-400' },
  markdown: { Icon: FileText, className: 'text-primary' },
  text: { Icon: FileText, className: 'text-muted-foreground' },
  image: { Icon: FileImage, className: 'text-amber-600 dark:text-amber-400' },
}

/** File-type "logo" shown in document lists. Word/Excel get square Microsoft
 * badges, OpenDocument Text/Spreadsheet/Presentation get round LibreOffice
 * badges (both suites' brand colors are similar blues/greens, so shape does
 * the real distinguishing work, not just color); everything else falls back
 * to a plain lucide icon. Sized bigger than a typical inline icon so it
 * reads clearly as a "logo," not decoration. */
export function FileTypeIcon({ mimeType, className }: { mimeType: string | null; className?: string }) {
  const kind = mimeType ? previewKindForMime(mimeType) : 'unsupported'
  const label = PREVIEW_KIND_LABEL[kind]
  const badge = BADGE_BY_KIND[kind]

  if (badge) {
    return (
      <div
        title={label}
        className={cn(
          'w-7 h-7 shrink-0 flex items-center justify-center text-white text-xs font-bold',
          badge.shape === 'circle' ? 'rounded-full' : 'rounded-md',
          badge.className,
          className,
        )}
      >
        {badge.letter}
      </div>
    )
  }

  const { Icon, className: colorClassName } = ICON_BY_KIND[kind] ?? { Icon: File, className: 'text-muted-foreground' }
  return (
    <div title={label} className={cn('w-7 h-7 shrink-0 flex items-center justify-center', className)}>
      <Icon className={cn('w-6 h-6', colorClassName)} />
    </div>
  )
}
