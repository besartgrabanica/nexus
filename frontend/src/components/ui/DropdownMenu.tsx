import { useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/utils'

/** Lightweight click-outside-to-close menu — matches this app's hand-rolled
 * component style (no Radix). Used to tuck less-frequent document actions
 * (Share link, New version, Legal hold, Archive) behind a single trigger
 * instead of cramming every action into one row, which is what caused
 * multi-word button labels to wrap mid-word in a squeezed flex row. */
export function DropdownMenu({
  trigger,
  children,
  align = 'end',
}: {
  trigger: React.ReactNode
  children: React.ReactNode
  align?: 'start' | 'end'
}) {
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    function handleClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [open])

  return (
    <div className="relative" ref={containerRef}>
      <div onClick={() => setOpen((o) => !o)}>{trigger}</div>
      {/* Always mounted (visibility toggled via CSS, not conditional
          rendering) — some items (e.g. LegalHoldControl) own their own
          dialog/state internally, which would be destroyed and lose that
          state the instant the menu closes if this unmounted its children
          on every close, which happens on the very same click that opens
          a menu item's own dialog. */}
      <div
        onClick={() => setOpen(false)}
        className={cn(
          'absolute z-20 mt-1 min-w-[210px] rounded-xl border border-border bg-card shadow-menu p-1.5 text-left',
          align === 'end' ? 'right-0' : 'left-0',
          open ? 'block' : 'hidden',
        )}
      >
        {children}
      </div>
    </div>
  )
}

export function DropdownMenuItem({
  onClick,
  children,
  className,
  disabled,
}: {
  onClick?: () => void
  children: React.ReactNode
  className?: string
  disabled?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={cn(
        'w-full text-left px-2.5 py-[7px] rounded-md text-[0.85rem] text-foreground flex items-center gap-2.5 whitespace-nowrap hover:bg-muted [&>svg]:text-muted-foreground [&>svg]:shrink-0 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-transparent',
        className,
      )}
    >
      {children}
    </button>
  )
}
