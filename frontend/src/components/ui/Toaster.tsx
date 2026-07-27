import { useToastStore } from '@/store/toast'
import { cn } from '@/lib/utils'

export function Toaster() {
  const toasts = useToastStore((s) => s.toasts)
  const dismiss = useToastStore((s) => s.dismiss)

  return (
    <div className="fixed bottom-4 right-4 z-[100] flex flex-col gap-2">
      {toasts.map((t) => (
        <div
          key={t.id}
          onClick={() => dismiss(t.id)}
          className={cn(
            'cursor-pointer rounded-md border px-4 py-2.5 text-sm shadow-md bg-card',
            t.variant === 'destructive' ? 'border-destructive text-destructive' : 'border-border text-foreground',
          )}
        >
          {t.message}
        </div>
      ))}
    </div>
  )
}
