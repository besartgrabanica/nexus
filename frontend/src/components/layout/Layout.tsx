import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  Home,
  FileText,
  BookOpen,
  Building2,
  Briefcase,
  Users,
  Users2,
  LogOut,
  Trash2,
  Bell,
  Sparkles,
  MessageSquare,
  ListTodo,
  Calendar,
  GanttChartSquare,
  Table2,
  Plug,
  KeyRound,
  ScrollText,
  CircleUserRound,
  Menu,
  Share2,
  Sun,
  MoonStar,
} from 'lucide-react'
import type { PlatformRole } from '@/types'
import { useAuthStore } from '@/store/auth'
import { cn } from '@/lib/utils'
import { PLATFORM_ROLE_LABEL } from '@/lib/roles'
import { useTheme } from '@/lib/theme'
import { TopbarContext, type TopbarSlots } from '@/components/layout/PageHeader'
import { Wordmark } from '@/components/layout/AuthLayout'
import logo from '@/assets/kikxxl-logo.png'

interface NavItem {
  to: string
  label: string
  icon: typeof Home
  /** Shown only to these tool-wide roles. */
  platformRoles?: PlatformRole[]
  end?: boolean
}

/** The sidebar, as plain data: add a page by adding an item (or a group) here.
 * `label: null` renders a group without a section label. */
const navGroups: { label: string | null; items: NavItem[] }[] = [
  {
    label: null,
    items: [{ to: '/home', label: 'Home', icon: Home }],
  },
  {
    label: 'Workspace',
    items: [
      { to: '/documents', label: 'Documents', icon: FileText },
      { to: '/shared', label: 'Shared with me', icon: Share2 },
      { to: '/wiki', label: 'Wiki', icon: BookOpen },
      { to: '/ai-query', label: 'Ask AI', icon: Sparkles },
      { to: '/threads', label: 'Threads', icon: MessageSquare },
    ],
  },
  {
    label: 'Planning',
    items: [
      { to: '/planner', label: 'Planner', icon: ListTodo, end: true },
      { to: '/planner/calendar', label: 'Calendar', icon: Calendar },
      { to: '/planner/gantt', label: 'Gantt', icon: GanttChartSquare },
      { to: '/planner/raci', label: 'RACI', icon: Table2 },
    ],
  },
  {
    label: 'Integrations',
    items: [{ to: '/integrations/plane', label: 'Connect Plane', icon: Plug }],
  },
  {
    label: 'Maintenance',
    items: [
      { to: '/recycle-bin', label: 'Recycle bin', icon: Trash2 },
      { to: '/subscriptions', label: 'Subscriptions', icon: Bell },
    ],
  },
  {
    label: 'Organization',
    items: [
      { to: '/departments', label: 'Departments', icon: Building2 },
      { to: '/projects', label: 'Projects', icon: Briefcase },
      { to: '/teams', label: 'Teams', icon: Users2 },
    ],
  },
  {
    label: 'Administration',
    items: [
      { to: '/users', label: 'Users', icon: Users, platformRoles: ['administrator', 'auditor'] },
      { to: '/access', label: 'Item access', icon: KeyRound, platformRoles: ['administrator'] },
      { to: '/access-log', label: 'Access log', icon: ScrollText, platformRoles: ['administrator', 'auditor'] },
    ],
  },
]

export function Layout() {
  const user = useAuthStore((s) => s.user)
  const logout = useAuthStore((s) => s.logout)
  const [theme, setTheme] = useTheme()
  const location = useLocation()

  // Mobile: the sidebar slides in from the topbar toggle and closes on navigation.
  const [sidebarOpen, setSidebarOpen] = useState(false)
  useEffect(() => setSidebarOpen(false), [location.pathname])

  // The link list scrolls on short screens: keep the current page's link in view.
  const navRef = useRef<HTMLUListElement>(null)
  const revealActiveLink = useCallback(() => {
    navRef.current?.querySelector('.sidebar-link.active')?.scrollIntoView({ block: 'nearest' })
  }, [])
  useEffect(revealActiveLink, [location.pathname, revealActiveLink])

  // Topbar slots that <PageHeader> portals a page's title and actions into.
  const [titleSlot, setTitleSlot] = useState<HTMLElement | null>(null)
  const [actionsSlot, setActionsSlot] = useState<HTMLElement | null>(null)
  const slots = useMemo<TopbarSlots>(() => ({ title: titleSlot, actions: actionsSlot }), [titleSlot, actionsSlot])

  return (
    <TopbarContext.Provider value={slots}>
      <nav className={cn('sidebar', sidebarOpen && 'open')} id="sidebar" aria-label="Main">
        <div className="sidebar-brand">
          <div className="brand-logo-band">
            <img src={logo} alt="KiKxxl Communication" className="brand-logo-full" onLoad={revealActiveLink} />
          </div>
          <span className="brand-name">
            <Wordmark darkClass="brand-name-dark" accentClass="brand-name-accent" />
          </span>
        </div>

        <ul className="sidebar-nav" ref={navRef}>
          {navGroups.map((group, gi) => {
            const visibleItems = group.items.filter(
              (item) => !item.platformRoles || (user != null && item.platformRoles.includes(user.platform_role)),
            )
            if (visibleItems.length === 0) return null
            return (
              <li key={gi}>
                {group.label && <div className="nav-section-label">{group.label}</div>}
                <ul>
                  {visibleItems.map((item) => (
                    <li key={item.to}>
                      <NavLink
                        to={item.to}
                        end={item.end}
                        className={({ isActive }) => cn('sidebar-link', isActive && 'active')}
                      >
                        <item.icon aria-hidden />
                        <span>{item.label}</span>
                      </NavLink>
                    </li>
                  ))}
                </ul>
              </li>
            )
          })}
        </ul>

        <div className="sidebar-footer">
          <div className="flex items-center gap-2">
            <CircleUserRound className="w-[22px] h-[22px] shrink-0 sidebar-muted" strokeWidth={1.5} aria-hidden />
            <div className="flex-1 min-w-0">
              <div
                className="text-[0.8rem] font-semibold truncate text-sidebar-active-foreground"
                title={user?.email}
              >
                {user?.full_name || user?.email}
              </div>
              <div className="sidebar-muted truncate text-[0.7rem]" title={user?.email}>
                {user ? PLATFORM_ROLE_LABEL[user.platform_role] : ''}
              </div>
            </div>
            <button type="button" onClick={logout} className="logout-btn" title="Sign out" aria-label="Sign out">
              <LogOut className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="appearance-switcher" role="group" aria-label="Appearance">
            <button
              type="button"
              className={cn('appearance-btn', theme === 'light' && 'active')}
              onClick={() => setTheme('light')}
              title="Light"
              aria-label="Light appearance"
              aria-pressed={theme === 'light'}
            >
              <Sun className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              className={cn('appearance-btn', theme === 'dark' && 'active')}
              onClick={() => setTheme('dark')}
              title="Dark"
              aria-label="Dark appearance"
              aria-pressed={theme === 'dark'}
            >
              <MoonStar className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </nav>
      <div className={cn('sidebar-backdrop', sidebarOpen && 'open')} onClick={() => setSidebarOpen(false)} />

      <div className="main-wrapper">
        <header className="topbar">
          <button
            type="button"
            className="sidebar-toggle"
            onClick={() => setSidebarOpen((open) => !open)}
            aria-label="Menu"
            aria-controls="sidebar"
            aria-expanded={sidebarOpen}
          >
            <Menu className="w-[22px] h-[22px]" />
          </button>
          <div className="topbar-title" ref={setTitleSlot} />
          <div className="topbar-actions" ref={setActionsSlot} />
        </header>
        <main className="main-content">
          <Outlet />
        </main>
      </div>
    </TopbarContext.Provider>
  )
}
