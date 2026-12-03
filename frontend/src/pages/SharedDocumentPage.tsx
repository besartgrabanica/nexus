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
import { LockOpen } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { AuthLayout, Wordmark } from '@/components/layout/AuthLayout'
import logo from '@/assets/kikxxl-logo.png'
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

  if (error) {
    return (
      <AuthLayout>
        <div className="login-error" role="alert">
          {error}
        </div>
      </AuthLayout>
    )
  }
  if (!meta) {
    return (
      <AuthLayout>
        <p className="login-intro">Loading…</p>
      </AuthLayout>
    )
  }

  if (meta.requires_password && unlockedPassword === undefined) {
    return (
      <AuthLayout>
        <form onSubmit={handleUnlock}>
          <h1 className="login-title break-words">{meta.title}</h1>
          <p className="login-intro mb-4">This link is password protected.</p>
          {passwordError && (
            <div className="login-error mb-3" role="alert">
              Incorrect password.
            </div>
          )}
          <label className="field-label" htmlFor="share-password">
            Password
          </label>
          <input
            id="share-password"
            type="password"
            className="field-input"
            placeholder="Enter the password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoFocus
          />
          <button type="submit" className="submit-button mt-4">
            <LockOpen className="w-4 h-4" /> Unlock
          </button>
        </form>
      </AuthLayout>
    )
  }

  return (
    <div className="min-h-screen bg-background">
      <header className="public-header">
        <div className="public-header-inner">
          <div className="public-brand">
            <img src={logo} alt="KiKxxl Communication" />
            <span className="brand-name">
              <Wordmark darkClass="brand-name-dark" accentClass="brand-name-accent" />
            </span>
          </div>
          <span className="tag-chip">Shared document</span>
        </div>
      </header>
      <main className="max-w-5xl mx-auto p-4 md:p-6">
        <Card>
          <CardHeader>
            <h1 className="font-semibold text-[0.95rem] min-w-0 break-words">{meta.title}</h1>
            {meta.doc_type && <Badge className="shrink-0">{meta.doc_type}</Badge>}
          </CardHeader>
          <div className="overflow-hidden rounded-b-xl">
            <SharedPreview token={token!} mimeType={meta.mime_type} password={unlockedPassword} />
          </div>
        </Card>
      </main>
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

  if (loadError) return <div className="empty-state text-destructive">Could not load this document.</div>

  if (kind === 'image') return imageUrl ? <img src={imageUrl} alt={mimeType} className="w-full h-auto" /> : <Loading />
  if (kind === 'markdown')
    return text !== null ? (
      <div className={cn('p-4 md:p-6', MARKDOWN_CONTENT_CLASSES)}>
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
      </div>
    ) : (
      <Loading />
    )
  if (kind === 'text' || kind === 'xml') return text !== null ? <pre className="p-4 md:p-6 text-xs font-mono text-foreground overflow-auto whitespace-pre-wrap">{text}</pre> : <Loading />
  if (kind === 'docx') return <div ref={docxRef} className="text-sm max-h-[75vh] overflow-auto bg-white text-black [color-scheme:light]" />
  if (kind === 'xlsx')
    return sheetRows ? (
      <div className="overflow-auto max-h-[75vh]">
        <table className="text-xs border-collapse m-4">
          <tbody>
            {sheetRows.map((row, ri) => (
              <tr key={ri}>
                {row.map((cell, ci) => (
                  <td key={ci} className={cn('border border-border px-2 py-1 whitespace-nowrap', ri === 0 && 'bg-muted font-semibold text-heading')}>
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
      <div className="flex flex-col items-center p-4 bg-muted overflow-auto">
        <PdfDocument file={pdfFile} onLoadSuccess={({ numPages }) => setNumPages(numPages)}>
          <Page pageNumber={page} width={640} className="shadow-card" />
        </PdfDocument>
        {numPages > 1 && (
          <div className="flex items-center gap-3 mt-3 text-xs text-muted-foreground">
            <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              Prev
            </Button>
            Page {page} of {numPages}
            <Button size="sm" variant="outline" disabled={page >= numPages} onClick={() => setPage((p) => p + 1)}>
              Next
            </Button>
          </div>
        )}
      </div>
    ) : (
      <Loading />
    )
  return <div className="empty-state">No preview available for this file type.</div>
}

function Loading() {
  return <div className="empty-state">Loading…</div>
}
