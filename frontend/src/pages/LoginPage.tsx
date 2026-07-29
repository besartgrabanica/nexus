import { useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { useAuthStore } from '@/store/auth'
import logo from '@/assets/kikxxl-logo.png'
import loginBackground from '@/assets/login-background.jpg'

export function LoginPage() {
  const user = useAuthStore((s) => s.user)
  const login = useAuthStore((s) => s.login)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  if (user) return <Navigate to="/documents" replace />

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await login(email, password)
    } catch {
      setError('Invalid email/username or password')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen relative flex items-center justify-center p-4 overflow-hidden">
      {/* Background photo */}
      <div className="absolute inset-0">
        <img src={loginBackground} alt="" className="w-full h-full object-cover" />
        <div className="absolute inset-0 bg-gradient-to-b from-[#0b1220]/80 via-[#0b1220]/70 to-[#0b1220]/85" />
      </div>

      <div className="relative w-full max-w-sm">
        {/* Card — logo, wordmark, and form all in one */}
        <div className="bg-white border border-[#dde3f0] rounded-[20px] shadow-[0_8px_32px_rgba(0,0,0,0.35)] p-8">
          {/* Brand */}
          <div className="flex flex-col items-center mb-6">
            <img src={logo} alt="KiKxxl Communication" className="h-20 w-auto mb-3" />
            <h1 className="text-3xl font-black tracking-tight leading-none">
              <span className="text-[#0f172a]">Ne</span>
              <span className="text-[#1396D4]">x</span>
              <span className="text-[#0f172a]">us</span>
            </h1>
            <div className="h-[3px] w-10 bg-gradient-to-r from-[#1396D4] to-[#38bdf8] mx-auto mt-2 rounded-full" />
            <p className="text-[#4b5563] text-[0.85rem] mt-3 font-medium text-center leading-snug">
              Every document, organized. Every version, secured.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-[0.76rem] font-semibold text-[#374151] mb-1.5">Email or username</label>
              <input
                type="text"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full h-9 px-3 rounded-[7px] border border-[#dde3f0] bg-[#f0f4ff] text-[0.87rem] text-[#111827] placeholder:text-[#9ca3af] focus:outline-none focus:border-[#1d4ed8] focus:bg-white focus:shadow-[0_0_0_3px_#dbeafe] transition-all"
                placeholder="you@company.com or username"
                required
                autoFocus
                autoCapitalize="off"
                autoCorrect="off"
              />
            </div>
            <div>
              <label className="block text-[0.76rem] font-semibold text-[#374151] mb-1.5">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full h-9 px-3 rounded-[7px] border border-[#dde3f0] bg-[#f0f4ff] text-[0.87rem] placeholder:text-[#9ca3af] focus:outline-none focus:border-[#1d4ed8] focus:bg-white focus:shadow-[0_0_0_3px_#dbeafe] transition-all"
                placeholder="••••••••"
                required
              />
              <div className="text-right mt-1.5">
                <Link to="/forgot-password" className="text-[0.72rem] text-primary hover:underline font-medium">
                  Forgot password?
                </Link>
              </div>
            </div>
            {error && <p className="text-[0.78rem] text-red-600 font-medium">{error}</p>}
            <button
              type="submit"
              disabled={loading}
              className="w-full h-9 rounded-[7px] bg-primary text-white text-[0.82rem] font-semibold hover:bg-[#1e40af] transition-colors disabled:opacity-50 flex items-center justify-center gap-2 shadow-sm mt-1"
            >
              {loading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Sign in
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
