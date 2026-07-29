import { useEffect, useMemo, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Document as PdfDocument, Page } from 'react-pdf'
import { renderAsync } from 'docx-preview'
import * as XLSX from 'xlsx'
import api from '@/lib/api'
import { MARKDOWN_CONTENT_CLASSES, fetchShareArrayBuffer, fetchShareBlob, fetchShareText, previewKindForMime } from '@/lib/preview'
import '@/lib/pdfWorker'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { cn } from '@/lib/utils'

interface ShareMeta {
  title: string
  doc_type: string
  mime_type: string
  requires_password: boolean
}

export function SharedDocumentPage() {
  const { token } = useParams<{ token: string }>()
  const [meta, setMeta] = useState<ShareMeta | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [password, setPassword] = useState('')
  const [unlockedPassword, setUnlockedPassword] = useState<string | undefined>(undefined)
  const [passwordError, setPasswordError] = useState(false)

  useEffect(() => {
    // Shared documents shouldn't leak this URL via outgoing links/analytics on the page.
    const meta = document.createElement('meta')
    meta.name = 'referrer'
    meta.content = 'no-referrer'
    document.head.appendChild(meta)
    return () => {
      document.head.removeChild(meta)
    }
  }, [])

  useEffect(() => {
    if (!token) return
    api
      .get<ShareMeta>(`/share/${token}`)
      .then((res) => setMeta(res.data))
      .catch(() => setError('This link is invalid, expired, or has been revoked.'))
  }, [token])

  async function handleUnlock(e: React.FormEvent) {
    e.preventDefault()
    setPasswordError(false)
    const res = await api.post<{ valid: boolean }>(`/share/${token}/verify-password`, { password })
    if (res.data.valid) setUnlockedPassword(password)
    else setPasswordError(true)
  }

  if (error) return <div className="min-h-screen flex items-center justify-center text-sm text-muted-foreground">{error}</div>
  if (!meta) return <div className="min-h-screen flex items-center justify-center text-sm text-muted-foreground">Loading…</div>

  if (meta.requires_password && unlockedPassword === undefined) {
    return (
      <div className="min-h-screen flex items-center justify-center p-4">
        <form onSubmit={handleUnlock} className="w-full max-w-sm space-y-3 p-6 rounded-xl border border-border bg-card">
          <h1 className="font-semibold text-sm">{meta.title}</h1>
          <p className="text-xs text-muted-foreground">This link is password protected.</p>
          <Input type="password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} autoFocus />
          {passwordError && <p className="text-xs text-destructive">Incorrect password.</p>}
          <Button type="submit" className="w-full">
            Unlock
          </Button>
        </form>
      </div>
    )
  }

  return (
    <div className="min-h-screen p-4 md:p-8">
      <div className="max-w-3xl mx-auto">
        <h1 className="font-semibold text-lg mb-4">{meta.title}</h1>
        <div className="rounded-xl border border-border bg-card overflow-hidden">
          <SharedPreview token={token!} mimeType={meta.mime_type} password={unlockedPassword} />
        </div>
      </div>
    </div>
  )
}

function SharedPreview({ token, mimeType, password }: { token: string; mimeType: string; password?: string }) {
  const kind = previewKindForMime(mimeType)
  const [text, setText] = useState<string | null>(null)
  const [imageUrl, setImageUrl] = useState<string | null>(null)
  const [pdfData, setPdfData] = useState<Uint8Array | null>(null)
  const [numPages, setNumPages] = useState(0)
  const [page, setPage] = useState(1)
  const [sheetRows, setSheetRows] = useState<unknown[][] | null>(null)
  const docxRef = useRef<HTMLDivElement>(null)
  const [loadError, setLoadError] = useState(false)
  // See PdfPreview.tsx for why this must be memoized rather than an inline
  // `{ data }` literal — react-pdf reloads on every new object reference,
  // and the second load throws on pdf.js's now-detached transferred buffer.
  const pdfFile = useMemo(() => (pdfData ? { data: pdfData } : null), [pdfData])

  useEffect(() => {
    setLoadError(false)
    if (kind === 'text' || kind === 'markdown' || kind === 'xml') {
      fetchShareText(token, password).then(setText).catch(() => setLoadError(true))
    } else if (kind === 'image') {
      fetchShareBlob(token, password)
        .then((blob) => setImageUrl(URL.createObjectURL(blob)))
        .catch(() => setLoadError(true))
    } else if (kind === 'pdf') {
      fetchShareArrayBuffer(token, password)
        .then((buf) => setPdfData(new Uint8Array(buf)))
        .catch(() => setLoadError(true))
    } else if (kind === 'docx') {
      fetchShareArrayBuffer(token, password)
        .then(async (buf) => {
          if (docxRef.current) await renderAsync(buf, docxRef.current, undefined, { ignoreWidth: true, ignoreHeight: true })
        })
        .catch(() => setLoadError(true))
    } else if (kind === 'xlsx') {
      fetchShareArrayBuffer(token, password)
        .then((buf) => {
          const wb = XLSX.read(buf, { type: 'array' })
          setSheetRows(XLSX.utils.sheet_to_json<unknown[]>(wb.Sheets[wb.SheetNames[0]], { header: 1, blankrows: false }))
        })
        .catch(() => setLoadError(true))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, kind, password])

  if (loadError) return <div className="p-6 text-sm text-destructive">Could not load this document.</div>

  if (kind === 'image') return imageUrl ? <img src={imageUrl} alt={mimeType} className="w-full h-auto" /> : <Loading />
  if (kind === 'markdown')
    return text !== null ? (
      <div className={cn('p-6', MARKDOWN_CONTENT_CLASSES)}>
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
      </div>
    ) : (
      <Loading />
    )
  if (kind === 'text' || kind === 'xml') return text !== null ? <pre className="p-6 text-xs overflow-auto whitespace-pre-wrap">{text}</pre> : <Loading />
  if (kind === 'docx') return <div ref={docxRef} className="p-4 text-sm max-h-[75vh] overflow-auto" />
  if (kind === 'xlsx')
    return sheetRows ? (
      <div className="overflow-auto max-h-[75vh]">
        <table className="text-xs border-collapse">
          <tbody>
            {sheetRows.map((row, ri) => (
              <tr key={ri}>
                {row.map((cell, ci) => (
                  <td key={ci} className="border border-border px-2 py-1 whitespace-nowrap">
                    {cell !== undefined ? String(cell) : ''}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    ) : (
      <Loading />
    )
  if (kind === 'pdf')
    return pdfFile ? (
      <div className="flex flex-col items-center p-4">
        <PdfDocument file={pdfFile} onLoadSuccess={({ numPages }) => setNumPages(numPages)}>
          <Page pageNumber={page} width={640} />
        </PdfDocument>
        {numPages > 1 && (
          <div className="flex items-center gap-3 mt-3 text-xs text-muted-foreground">
            <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              Prev
            </button>
            Page {page} of {numPages}
            <button disabled={page >= numPages} onClick={() => setPage((p) => p + 1)}>
              Next
            </button>
          </div>
        )}
      </div>
    ) : (
      <Loading />
    )
  return <div className="p-6 text-sm text-muted-foreground">No preview available for this file type.</div>
}

function Loading() {
  return <div className="p-6 text-sm text-muted-foreground">Loading…</div>
}
