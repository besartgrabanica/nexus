import { useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { useAuthStore } from '@/store/auth'

/** Landing page for a finished single-sign-on round trip. The backend
 * redirects here with the Nexus tokens in the URL fragment
 * (`#access_token=…&refresh_token=…`), which never reaches any server. */
export function SsoCallbackPage() {
  const navigate = useNavigate()
  const completeSso = useAuthStore((s) => s.completeSso)
  const handled = useRef(false)

  useEffect(() => {
    if (handled.current) return // React StrictMode runs effects twice in dev
    handled.current = true

    const params = new URLSearchParams(window.location.hash.replace(/^#/, ''))
    const accessToken = params.get('access_token')
    const refreshToken = params.get('refresh_token')
    // Take the tokens out of the address bar and the history entry at once.
    window.history.replaceState(null, '', window.location.pathname)

    if (!accessToken || !refreshToken) {
      navigate('/login?sso_error=session_expired', { replace: true })
      return
    }
    completeSso(accessToken, refreshToken)
      .then(() => navigate('/documents', { replace: true }))
      .catch(() => navigate('/login?sso_error=session_expired', { replace: true }))
  }, [completeSso, navigate])

  return (
    <AuthLayout>
      <p className="login-intro flex items-center justify-center gap-2">
        <Loader2 className="w-4 h-4 animate-spin" /> Signing you in…
      </p>
    </AuthLayout>
  )
}
