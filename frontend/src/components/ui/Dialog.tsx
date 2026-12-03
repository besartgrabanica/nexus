import { X } from 'lucide-react'
import { cn } from '@/lib/utils'

export function Dialog({
  open,
  onClose,
  title,
  children,
  className,
}: {
  open: boolean
  onClose: () => void
  title: string
  children: React.ReactNode
  className?: string
}) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-[1050] flex items-start sm:items-center justify-center overflow-y-auto bg-black/50 p-4" onClick={onClose}>
      <div
        className={cn('w-full max-w-lg rounded-xl bg-card border border-border shadow-menu my-auto', className)}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-3 px-4 py-3 border-b border-topbar-border">
          <h2 className="font-semibold text-[0.95rem] min-w-0 truncate">{title}</h2>
          <button onClick={onClose} className="text-muted-foreground hover:text-heading shrink-0" aria-label="Close">
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-4">{children}</div>
      </div>
    </div>
  )
}
