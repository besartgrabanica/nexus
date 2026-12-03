import { cn } from '@/lib/utils'

/** On/off switch for a setting that takes effect as a state ("Restricted"),
 * as opposed to a checkbox inside a form. */
export function Switch({
  checked,
  onChange,
  disabled,
  label,
  id,
}: {
  checked: boolean
  onChange: (checked: boolean) => void
  disabled?: boolean
  /** Accessible name; render the visible label yourself. */
  label: string
  id?: string
}) {
  return (
    <button
      id={id}
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        'relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors',
        'focus-visible:outline-none focus-visible:shadow-[0_0_0_0.2rem_rgba(var(--primary-rgb),0.25)]',
        'disabled:opacity-60 disabled:cursor-not-allowed',
        checked ? 'bg-primary border-primary' : 'bg-muted border-border',
      )}
    >
      <span
        className={cn(
          'inline-block h-3.5 w-3.5 rounded-full shadow-sm transition-transform',
          checked ? 'translate-x-[18px] bg-white' : 'translate-x-[3px] bg-muted-foreground',
        )}
      />
    </button>
  )
}
