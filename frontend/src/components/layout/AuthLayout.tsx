import logo from '@/assets/kikxxl-logo.png'
import loginBackground from '@/assets/login-background.jpg'

/** The Nexus wordmark: "Ne" + accent "x" + "us". */
export function Wordmark({ darkClass, accentClass }: { darkClass: string; accentClass: string }) {
  return (
    <>
      <span className={darkClass}>Ne</span>
      <span className={accentClass}>x</span>
      <span className={darkClass}>us</span>
    </>
  )
}

/**
 * Shell of every signed-out page (sign-in, invitation, password reset, …):
 * LevelCheck's auth layout — background photo, one white card with the logo,
 * wordmark and tagline, the page's own content below. Always light.
 *
 * Inside, use the classes from index.css: `field-label`, `field-input`,
 * `submit-button` (+ `submit-button--outline`), `login-error`, `login-note`,
 * `login-intro`, `login-link`, `login-divider`.
 */
export function AuthLayout({ children, tagline }: { children: React.ReactNode; tagline?: string }) {
  return (
    <div className="auth-page">
      <div className="background-layer">
        <img src={loginBackground} alt="" className="background-image" />
        <div className="background-overlay" />
      </div>

      <div className="login-wrap">
        <div className="login-card">
          <div className="brand-block">
            <img src={logo} alt="KiKxxl Communication" className="brand-logo" />
            <p className="wordmark-text">
              <Wordmark darkClass="wordmark-dark" accentClass="wordmark-accent" />
            </p>
            <div className="wordmark-underline" />
            <p className="tagline">{tagline ?? 'Every document, organized. Every version, secured.'}</p>
          </div>
          {children}
        </div>
        <p className="login-footer">&copy; {new Date().getFullYear()} KiKxxl-evroTarget</p>
      </div>
    </div>
  )
}
