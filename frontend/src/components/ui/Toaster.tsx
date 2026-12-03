import { useToastStore } from '@/store/toast'
import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import { cn } from '@/lib/utils'

export function Toaster() {
  const toasts = useToastStore((s) => s.toasts)
  const dismiss = useToastStore((s) => s.dismiss)

  return (
    <div className="fixed bottom-4 right-4 z-[1100] flex flex-col gap-2 max-w-[min(24rem,calc(100vw-2rem))]">
      {toasts.map((t) => (
        <div
          key={t.id}
          role={t.variant === 'destructive' ? 'alert' : 'status'}
          onClick={() => dismiss(t.id)}
          className={cn(
            'alert cursor-pointer shadow-menu',
            t.variant === 'destructive' ? 'alert-danger' : 'alert-success',
          )}
        >
          {t.variant === 'destructive' ? <AlertTriangle aria-hidden /> : <CheckCircle2 aria-hidden />}
          <span className="min-w-0">{t.message}</span>
        </div>
      ))}
    </div>
  )
}
