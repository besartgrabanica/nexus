import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown, ChevronRight, Download, ExternalLink, EyeOff } from 'lucide-react'
import { FileTypeIcon } from '@/components/documents/FileTypeIcon'
import { PreviewPane } from '@/components/documents/preview/PreviewPane'
import { ProtectedPreview } from '@/components/documents/preview/ProtectedPreview'
import { Button } from '@/components/ui/Button'
import { downloadVersion } from '@/lib/download'
import { previewKindForMime } from '@/lib/preview'
import { fileSize } from '@/lib/utils'
import type { WikiEmbedResolved } from '@/types'

function Placeholder({ children, testId }: { children: React.ReactNode; testId: string }) {
  return (
    <div
      className="flex items-center gap-2 rounded-lg border border-dashed border-border px-4 py-3 text-sm text-muted-foreground"
      data-testid={testId}
    >
      {children}
    </div>
  )
}

/** True once the element has come close to the visible part of the page —
 * previews are only fetched then. */
function useNearViewport<T extends Element>() {
  const ref = useRef<T>(null)
  const [near, setNear] = useState(false)
  useEffect(() => {
    const element = ref.current
    if (!element || near) return
    if (typeof IntersectionObserver === 'undefined') {
      setNear(true)
      return
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) setNear(true)
      },
      { rootMargin: '300px' },
    )
    observer.observe(element)
    return () => observer.disconnect()
  }, [near])
  return [ref, near] as const
}

/**
 * A file shown inside a wiki page (`![[document:…]]`). The page asks once for
 * everything it embeds; `file` is this embed's answer. Someone who can't open
 * the file gets the same neutral box whether it exists or not — no name, no id.
 */
export function WikiEmbedCard({
  file,
  pinned,
  loading,
  failed,
}: {
  file: WikiEmbedResolved | undefined
  /** Written with a version number: stays on that version. */
  pinned: boolean
  loading: boolean
  failed: boolean
}) {
  if (!file) {
    if (failed) return <Placeholder testId="wiki-embed-error">The file embedded here can’t be shown right now.</Placeholder>
    if (loading) return <Placeholder testId="wiki-embed-loading">Loading the embedded file…</Placeholder>
    return <Placeholder testId="wiki-embed-loading">Loading the embedded file…</Placeholder>
  }
  if (!file.accessible) {
    return (
      <Placeholder testId="wiki-embed-hidden">
        <EyeOff className="w-4 h-4 shrink-0" aria-hidden />
        A file is embedded here that you don’t have access to.
      </Placeholder>
    )
  }
  return <AccessibleEmbed file={file} pinned={pinned} />
}

function AccessibleEmbed({ file, pinned }: { file: Extract<WikiEmbedResolved, { accessible: true }>; pinned: boolean }) {
  const kind = previewKindForMime(file.mime_type)
  // Pictures and PDFs are what people embed to be looked at; everything
  // else starts folded so a page with many attachments stays readable.
  const [open, setOpen] = useState(kind === 'image' || kind === 'pdf')
  const [downloading, setDownloading] = useState(false)
  const [holder, near] = useNearViewport<HTMLDivElement>()
  // Without the download right every type is shown as watermarked pages.
  const hasPreview = !file.can_download || (kind !== 'unsupported' && kind !== 'odp')
  const outdated = pinned && !file.is_current

  return (
    <div ref={holder} className="rounded-lg border border-border bg-card overflow-hidden" data-testid="wiki-embed">
      <div className="flex items-center gap-3 px-3 py-2.5 flex-wrap">
        <FileTypeIcon mimeType={file.mime_type} />
        <div className="flex-1 min-w-[10rem]">
          <Link to={`/documents/${file.document_id}`} className="block truncate text-sm font-semibold text-heading hover:text-primary">
            {file.title}
          </Link>
          <div className="flex items-center gap-x-2 gap-y-0.5 flex-wrap text-xs text-muted-foreground">
            {!pinned ? (
              <span data-testid="wiki-embed-version">Latest version</span>
            ) : outdated ? (
              <span className="tag-chip !text-warning !border-warning" data-testid="wiki-embed-version">
                Version {file.version_number} — a newer one exists
              </span>
            ) : (
              <span data-testid="wiki-embed-version">Version {file.version_number}</span>
            )}
            {!outdated && <span aria-hidden>·</span>}
            <span>{fileSize(file.size_bytes)}</span>
          </div>
        </div>
        <div className="flex items-center gap-1.5 flex-wrap">
          {hasPreview && (
            <Button size="sm" variant="ghost" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
              {open ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              {open ? 'Hide preview' : 'Show preview'}
            </Button>
          )}
          <Link to={`/documents/${file.document_id}`}>
            <Button size="sm" variant="outline" type="button" tabIndex={-1}>
              <ExternalLink className="w-3.5 h-3.5" /> Open file
            </Button>
          </Link>
          {file.can_download && (
            <Button
              size="sm"
              variant="outline"
              loading={downloading}
              onClick={async () => {
                setDownloading(true)
                await downloadVersion(file.document_id, file.version_id, file.title)
                setDownloading(false)
              }}
            >
              {!downloading && <Download className="w-3.5 h-3.5" />} Download
            </Button>
          )}
        </div>
      </div>
      {hasPreview && open && (
        <div className="border-t border-border p-3" data-testid="wiki-embed-preview">
          {!near ? (
            <div className="empty-state">Loading preview…</div>
          ) : file.can_download ? (
            // A whole A4 page is taller than most screens; keep the card compact and let it scroll.
            <div className="max-h-[560px] overflow-y-auto rounded-md">
              <PreviewPane documentId={file.document_id} versionId={file.version_id} mimeType={file.mime_type} />
            </div>
          ) : (
            <ProtectedPreview documentId={file.document_id} versionId={file.version_id} />
          )}
        </div>
      )}
    </div>
  )
}
