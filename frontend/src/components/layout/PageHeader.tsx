import { createContext, useContext, useEffect } from 'react'
import { createPortal } from 'react-dom'
import { Link } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'

/** The two slots of the topbar that <Layout> renders. */
export interface TopbarSlots {
  title: HTMLElement | null
  actions: HTMLElement | null
}

export const TopbarContext = createContext<TopbarSlots | null>(null)

export interface Crumb {
  label: React.ReactNode
  /** Omit for a crumb that is not a link. */
  to?: string
}

/**
 * Puts a page's title and its primary actions into the app's topbar
 * (LevelCheck's `page_title` / `topbar_actions` blocks).
 *
 * Render it once, anywhere inside a page — it produces no markup in the page
 * body. Pages must not render their own <h1>.
 *
 *   <PageHeader title="Documents" actions={<Button>…</Button>} />
 *   <PageHeader title={page.title} parents={[{ label: 'Wiki', to: '/wiki' }]} />
 *
 * `actions` stay part of the page's React tree (they are portalled), so
 * they can use the page's state and handlers directly. Use default-size
 * <Button>s there (primary for the main action, `variant="outline"` for the rest).
 */
export function PageHeader({
  title,
  parents,
  actions,
  documentTitle,
}: {
  title: React.ReactNode
  /** Breadcrumb trail shown, muted, before the title. */
  parents?: Crumb[]
  actions?: React.ReactNode
  /** Browser-tab title; defaults to `title` when that is a plain string. */
  documentTitle?: string
}) {
  const slots = useContext(TopbarContext)
  const tabTitle = documentTitle ?? (typeof title === 'string' ? title : undefined)

  useEffect(() => {
    if (!tabTitle) return
    const previous = document.title
    document.title = `${tabTitle} — Nexus`
    return () => {
      document.title = previous
    }
  }, [tabTitle])

  if (!slots) return null
  return (
    <>
      {slots.title &&
        createPortal(
          <>
            {parents?.map((crumb, i) => (
              <span key={i} className="topbar-crumb-item">
                {crumb.to ? (
                  <Link to={crumb.to} className="topbar-crumb">
                    {crumb.label}
                  </Link>
                ) : (
                  <span className="topbar-crumb">{crumb.label}</span>
                )}
                <ChevronRight className="w-3.5 h-3.5 shrink-0 text-muted-foreground" aria-hidden />
              </span>
            ))}
            <h1 className="topbar-title-text">{title}</h1>
          </>,
          slots.title,
        )}
      {slots.actions && actions != null && actions !== false && createPortal(actions, slots.actions)}
    </>
  )
}
