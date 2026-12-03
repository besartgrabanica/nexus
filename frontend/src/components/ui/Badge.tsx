import { cn } from '@/lib/utils'

/** LevelCheck's outlined pills (`role-badge`) and, with `dot`, its
 * dot + label status (`status-dot`). */
const variants = {
  default: 'role-badge--accent',
  success: 'role-badge--success',
  warning: 'role-badge--warning',
  destructive: 'role-badge--danger',
  muted: '',
}

const dots: Record<keyof typeof variants, string> = {
  default: 'status-dot--accent',
  success: 'status-dot--active',
  warning: 'status-dot--pending',
  destructive: 'status-dot--revoked',
  muted: 'status-dot--neutral',
}

/** Raw API values such as `in_review` read better as "in review". */
function humanize(children: React.ReactNode) {
  return typeof children === 'string' ? children.replace(/_/g, ' ') : children
}

export function Badge({
  children,
  variant = 'default',
  className,
  title,
  dot = false,
}: {
  children: React.ReactNode
  variant?: keyof typeof variants
  className?: string
  title?: string
  /** Show as a status (coloured dot + label) instead of an outlined pill. */
  dot?: boolean
}) {
  if (dot) {
    return (
      <span title={title} className={cn('status-label', className)}>
        <span className={cn('status-dot', dots[variant])} />
        {humanize(children)}
      </span>
    )
  }
  return (
    <span title={title} className={cn('role-badge', variants[variant], className)}>
      {humanize(children)}
    </span>
  )
}

export const STATUS_VARIANT: Record<string, keyof typeof variants> = {
  draft: 'muted',
  in_review: 'warning',
  approved: 'success',
  archived: 'destructive',
}

export const ROLE_VARIANT: Record<string, keyof typeof variants> = {
  reader: 'muted',
  author: 'default',
  editor: 'warning',
  manager: 'destructive',
}

export const RACI_VARIANT: Record<string, keyof typeof variants> = {
  responsible: 'default',
  accountable: 'destructive',
  consulted: 'warning',
  informed: 'muted',
}

export const PLANNER_STATUS_VARIANT: Record<string, keyof typeof variants> = {
  not_started: 'muted',
  in_progress: 'default',
  blocked: 'destructive',
  done: 'success',
  cancelled: 'muted',
}
