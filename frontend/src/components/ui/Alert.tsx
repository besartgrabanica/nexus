import { AlertTriangle, CheckCircle2, Info } from 'lucide-react'
import { cn } from '@/lib/utils'

const icons = {
  info: Info,
  success: CheckCircle2,
  warning: AlertTriangle,
  danger: AlertTriangle,
}

/** LevelCheck's alert: card surface with a 3px coloured left border and an icon. */
export function Alert({
  variant = 'info',
  children,
  className,
  icon = true,
}: {
  variant?: keyof typeof icons
  children: React.ReactNode
  className?: string
  icon?: boolean
}) {
  const Icon = icons[variant]
  return (
    <div role={variant === 'danger' ? 'alert' : 'status'} className={cn('alert', `alert-${variant}`, className)}>
      {icon && <Icon aria-hidden />}
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}
