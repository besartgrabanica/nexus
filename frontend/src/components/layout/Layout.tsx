import { NavLink, Outlet } from 'react-router-dom'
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
} from 'lucide-react'
import { useAuthStore } from '@/store/auth'
import { cn } from '@/lib/utils'
import logo from '@/assets/kikxxl-logo.png'

interface NavItem {
  to: string
  label: string
  icon: typeof Home
  superadminOnly?: boolean
  end?: boolean
}

const navGroups: { label: string | null; items: NavItem[] }[] = [
  {
    label: null,
    items: [{ to: '/home', label: 'Home', icon: Home }],
  },
  {
    label: 'Workspace',
    items: [
      { to: '/documents', label: 'Documents', icon: FileText },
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
    items: [{ to: '/users', label: 'Users', icon: Users, superadminOnly: true }],
  },
]

export function Layout() {
  const user = useAuthStore((s) => s.user)
  const logout = useAuthStore((s) => s.logout)

  return (
    <div className="flex h-screen">
      <aside className="w-56 shrink-0 border-r border-border bg-card flex flex-col">
        <div className="border-b border-border">
          <div className="px-8 pt-4">
            <img src={logo} alt="KiKxxl Communication" className="w-full h-auto block" />
          </div>
          <div className="text-center py-3.5">
            <p className="text-[1.7rem] font-black tracking-tight leading-none">
              <span className="text-[#0f172a]">Ne</span>
              <span className="text-[#1396D4]">x</span>
              <span className="text-[#0f172a]">us</span>
            </p>
            <div className="h-[3px] w-9 bg-gradient-to-r from-primary to-[#38bdf8] mx-auto mt-2 rounded-full" />
          </div>
        </div>
        <nav className="flex-1 px-3 py-4 space-y-4 overflow-y-auto">
          {navGroups.map((group, gi) => {
            const visibleItems = group.items.filter((item) => !item.superadminOnly || user?.is_superadmin)
            if (visibleItems.length === 0) return null
            return (
              <div key={gi}>
                {group.label && (
                  <p className="px-3 mb-1 text-xs font-semibold uppercase tracking-widest text-muted-foreground/60">
                    {group.label}
                  </p>
                )}
                <div className="space-y-0.5">
                  {visibleItems.map((item) => (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.end}
                      className={({ isActive }) =>
                        cn(
                          'flex items-center gap-2.5 px-3 py-2 rounded-md text-sm font-medium transition-colors',
                          isActive ? 'bg-primary text-white' : 'text-muted-foreground hover:bg-accent hover:text-foreground',
                        )
                      }
                    >
                      <item.icon className="w-4 h-4" />
                      {item.label}
                    </NavLink>
                  ))}
                </div>
              </div>
            )
          })}
        </nav>
        <div className="px-3 py-4 border-t border-border">
          <div className="px-3 mb-2 text-xs text-muted-foreground truncate">{user?.email}</div>
          <button
            onClick={logout}
            className="flex items-center gap-2.5 px-3 py-2 rounded-md text-sm font-medium text-muted-foreground hover:bg-accent hover:text-foreground w-full"
          >
            <LogOut className="w-4 h-4" />
            Log out
          </button>
        </div>
      </aside>
      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}
