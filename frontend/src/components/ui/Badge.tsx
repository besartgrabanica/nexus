import { cn } from '@/lib/utils'

const variants = {
  default: 'bg-primary/10 text-primary',
  success: 'bg-success/15 text-success',
  warning: 'bg-warning/15 text-warning',
  destructive: 'bg-destructive/15 text-destructive',
  muted: 'bg-muted text-muted-foreground',
}

export function Badge({
  children,
  variant = 'default',
  className,
}: {
  children: React.ReactNode
  variant?: keyof typeof variants
  className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center px-2 py-0.5 rounded text-[0.68rem] font-bold uppercase tracking-wide',
        variants[variant],
        className,
      )}
    >
      {children}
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
  viewer: 'muted',
  uploader: 'default',
  editor: 'warning',
  admin: 'destructive',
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
