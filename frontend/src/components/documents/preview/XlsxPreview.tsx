import { useEffect, useState } from 'react'
import * as XLSX from 'xlsx'
import { cn } from '@/lib/utils'
import { fetchVersionArrayBuffer } from '@/lib/preview'

export function XlsxPreview({ documentId, versionId }: { documentId: string; versionId: string }) {
  const [sheets, setSheets] = useState<{ name: string; rows: unknown[][] }[] | null>(null)
  const [activeSheet, setActiveSheet] = useState(0)
  const [error, setError] = useState(false)

  useEffect(() => {
    setSheets(null)
    setError(false)
    setActiveSheet(0)
    fetchVersionArrayBuffer(documentId, versionId)
      .then((buf) => {
        const workbook = XLSX.read(buf, { type: 'array' })
        setSheets(
          workbook.SheetNames.map((name) => ({
            name,
            rows: XLSX.utils.sheet_to_json<unknown[]>(workbook.Sheets[name], { header: 1, blankrows: false }),
          })),
        )
      })
      .catch(() => setError(true))
  }, [documentId, versionId])

  if (error) return <div className="p-6 text-sm text-destructive">Could not load preview.</div>
  if (!sheets) return <div className="p-6 text-sm text-muted-foreground">Loading preview…</div>

  const rows = sheets[activeSheet]?.rows ?? []
  const maxCols = rows.reduce((max, row) => Math.max(max, row.length), 0)

  return (
    <div>
      {sheets.length > 1 && (
        <div className="flex gap-1 px-4 pt-3 border-b border-border overflow-x-auto">
          {sheets.map((sheet, i) => (
            <button
              key={sheet.name}
              onClick={() => setActiveSheet(i)}
              className={cn(
                'px-3 py-1.5 text-xs rounded-t-md border-b-2',
                i === activeSheet ? 'border-primary text-foreground font-medium' : 'border-transparent text-muted-foreground',
              )}
            >
              {sheet.name}
            </button>
          ))}
        </div>
      )}
      <div className="overflow-auto max-h-[480px]">
        <table className="text-xs border-collapse">
          <tbody>
            {rows.map((row, ri) => (
              <tr key={ri}>
                {Array.from({ length: maxCols }).map((_, ci) => (
                  <td key={ci} className="border border-border px-2 py-1 whitespace-nowrap">
                    {row[ci] !== undefined ? String(row[ci]) : ''}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <div className="p-6 text-sm text-muted-foreground">Sheet is empty.</div>}
      </div>
    </div>
  )
}
