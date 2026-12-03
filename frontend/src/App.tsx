import { useEffect } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { useAuthStore } from '@/store/auth'
import { Layout } from '@/components/layout/Layout'
import { LoginPage } from '@/pages/LoginPage'
import { SsoCallbackPage } from '@/pages/SsoCallbackPage'
import { ForgotPasswordPage } from '@/pages/ForgotPasswordPage'
import { ResetPasswordPage } from '@/pages/ResetPasswordPage'
import { AcceptInvitePage } from '@/pages/AcceptInvitePage'
import { AiQueryPage } from '@/pages/AiQueryPage'
import { HomePage } from '@/pages/HomePage'
import { DocumentsPage } from '@/pages/DocumentsPage'
import { DocumentDetailPage } from '@/pages/DocumentDetailPage'
import { RecycleBinPage } from '@/pages/RecycleBinPage'
import { SubscriptionsPage } from '@/pages/SubscriptionsPage'
import { SharedDocumentPage } from '@/pages/SharedDocumentPage'
import { DepartmentsPage } from '@/pages/DepartmentsPage'
import { ProjectsPage } from '@/pages/ProjectsPage'
import { TeamsPage } from '@/pages/TeamsPage'
import { ThreadsPage } from '@/pages/ThreadsPage'
import { ThreadDetailPage } from '@/pages/ThreadDetailPage'
import { PlannerPage } from '@/pages/PlannerPage'
import { PlannerCalendarPage } from '@/pages/PlannerCalendarPage'
import { PlannerGanttPage } from '@/pages/PlannerGanttPage'
import { PlannerRaciPage } from '@/pages/PlannerRaciPage'
import { PlaneConnectionPage } from '@/pages/PlaneConnectionPage'
import { SharedWithMePage } from '@/pages/SharedWithMePage'
import { ManageAccessPage } from '@/pages/ManageAccessPage'
import { AccessDirectoryPage } from '@/pages/AccessDirectoryPage'
import { AccessLogPage } from '@/pages/AccessLogPage'
import { UsersPage } from '@/pages/UsersPage'
import { WikiHomePage } from '@/pages/WikiHomePage'
import { WikiSpacePage } from '@/pages/WikiSpacePage'
import { WikiPageView } from '@/pages/WikiPageView'
import { WikiEditPage } from '@/pages/WikiEditPage'
import { WikiHistoryPage } from '@/pages/WikiHistoryPage'
import { WikiTemplateEditPage, WikiTemplatesPage } from '@/pages/WikiTemplatesPage'
import { Toaster } from '@/components/ui/Toaster'

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuthStore()
  if (isLoading) return <div className="flex items-center justify-center h-screen text-muted-foreground">Loading…</div>
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

export default function App() {
  const fetchMe = useAuthStore((s) => s.fetchMe)
  useEffect(() => {
    fetchMe()
  }, [fetchMe])

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/sso/callback" element={<SsoCallbackPage />} />
        <Route path="/share/:token" element={<SharedDocumentPage />} />
        <Route path="/invite/:token" element={<AcceptInvitePage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password/:token" element={<ResetPasswordPage />} />
        <Route
          path="/"
          element={
            <RequireAuth>
              <Layout />
            </RequireAuth>
          }
        >
          <Route index element={<Navigate to="/home" replace />} />
          <Route path="home" element={<HomePage />} />
          <Route path="documents" element={<DocumentsPage />} />
          <Route path="documents/:documentId" element={<DocumentDetailPage />} />
          <Route path="shared" element={<SharedWithMePage />} />
          <Route path="access" element={<AccessDirectoryPage />} />
          <Route path="access/:kind/:id" element={<ManageAccessPage />} />
          <Route path="wiki" element={<WikiHomePage />} />
          <Route path="wiki/new" element={<WikiEditPage />} />
          <Route path="wiki/space/:scopeType/:scopeId" element={<WikiSpacePage />} />
          <Route path="wiki/templates" element={<WikiTemplatesPage />} />
          <Route path="wiki/templates/new" element={<WikiTemplateEditPage />} />
          <Route path="wiki/templates/:templateId/edit" element={<WikiTemplateEditPage />} />
          <Route path="wiki/:pageId" element={<WikiPageView />} />
          <Route path="wiki/:pageId/edit" element={<WikiEditPage />} />
          <Route path="wiki/:pageId/history" element={<WikiHistoryPage />} />
          <Route path="ai-query" element={<AiQueryPage />} />
          <Route path="threads" element={<ThreadsPage />} />
          <Route path="threads/:threadId" element={<ThreadDetailPage />} />
          <Route path="planner" element={<PlannerPage />} />
          <Route path="planner/calendar" element={<PlannerCalendarPage />} />
          <Route path="planner/gantt" element={<PlannerGanttPage />} />
          <Route path="planner/raci" element={<PlannerRaciPage />} />
          <Route path="integrations/plane" element={<PlaneConnectionPage />} />
          <Route path="recycle-bin" element={<RecycleBinPage />} />
          <Route path="subscriptions" element={<SubscriptionsPage />} />
          <Route path="departments" element={<DepartmentsPage />} />
          <Route path="projects" element={<ProjectsPage />} />
          <Route path="teams" element={<TeamsPage />} />
          <Route path="users" element={<UsersPage />} />
          <Route path="access-log" element={<AccessLogPage />} />
        </Route>
      </Routes>
      <Toaster />
    </BrowserRouter>
  )
}
