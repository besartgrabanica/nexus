import { cn } from '@/lib/utils'
import { Loader2 } from 'lucide-react'

/* LevelCheck's buttons: navy primary, outlined secondary actions; `default`
 * is its usual small button, `sm` its extra-small one for table rows. */
const variants = {
  default: 'bg-primary text-white border border-primary hover:bg-[var(--primary-hover)] hover:border-[var(--primary-hover)]',
  secondary: 'bg-card text-foreground border border-border hover:bg-accent',
  destructive: 'bg-destructive text-white border border-destructive hover:brightness-90',
  outline: 'bg-transparent text-primary border border-primary hover:bg-primary hover:text-white',
  ghost: 'border border-transparent text-muted-foreground hover:bg-accent hover:text-heading',
}

const sizes = {
  default: 'h-8 px-3 text-sm rounded-md',
  sm: 'h-[26px] px-2 text-xs rounded',
  lg: 'h-10 px-5 text-sm rounded-md',
  icon: 'h-8 w-8 rounded-md',
}

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: keyof typeof variants
  size?: keyof typeof sizes
  loading?: boolean
}

export function Button({
  variant = 'default',
  size = 'default',
  loading,
  className,
  children,
  disabled,
  ...props
}: ButtonProps) {
  return (
    <button
      className={cn(
        'inline-flex items-center justify-center gap-1.5 font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:shadow-[0_0_0_0.2rem_rgba(var(--primary-rgb),0.25)] disabled:pointer-events-none disabled:opacity-60',
        variants[variant],
        sizes[size],
        className,
      )}
      disabled={disabled || loading}
      {...props}
    >
      {loading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
      {children}
    </button>
  )
}
