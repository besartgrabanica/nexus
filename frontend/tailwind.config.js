/** Every colour is a LevelCheck design token (CSS variable in src/index.css),
 * so light/dark switch by `data-theme` on <html> with no per-class work.
 * `token()` keeps Tailwind's opacity modifiers (bg-primary/10) working on
 * plain hex variables. */
const token =
  (name) =>
  ({ opacityValue }) =>
    opacityValue === undefined
      ? `var(${name})`
      : `color-mix(in srgb, var(${name}) calc(${opacityValue} * 100%), transparent)`

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ['selector', '[data-theme="dark"]'],
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      },
      colors: {
        // Semantic names used all over the app → LevelCheck tokens.
        border: token('--card-border'),
        input: token('--card-border'),
        ring: token('--primary'),
        background: token('--content-bg'),
        foreground: token('--body-text'),
        heading: token('--heading-text'),
        primary: {
          DEFAULT: token('--primary'),
          foreground: '#ffffff',
          light: token('--primary-light'),
        },
        secondary: {
          DEFAULT: token('--content-bg'),
          foreground: token('--body-text'),
        },
        destructive: {
          DEFAULT: token('--danger'),
          foreground: '#ffffff',
        },
        muted: {
          DEFAULT: token('--content-bg'),
          foreground: token('--muted-text'),
        },
        // Tailwind's "accent" is the hover surface here (hover:bg-accent);
        // LevelCheck's brand accent (#1396d4) is `brand`.
        accent: {
          DEFAULT: token('--hover-bg'),
          foreground: token('--heading-text'),
        },
        brand: token('--accent'),
        card: {
          DEFAULT: token('--card-bg'),
          foreground: token('--body-text'),
        },
        success: {
          DEFAULT: token('--success'),
          foreground: '#ffffff',
        },
        warning: {
          DEFAULT: token('--warning'),
          foreground: '#ffffff',
        },
        sidebar: {
          DEFAULT: token('--sidebar-bg'),
          border: token('--sidebar-border'),
          foreground: token('--sidebar-text'),
          active: token('--sidebar-active-bg'),
          'active-foreground': token('--sidebar-active-text'),
        },
        topbar: {
          DEFAULT: token('--topbar-bg'),
          border: token('--topbar-border'),
        },
      },
      // Text in the primary colour (links, outlined badges) uses a lighter
      // tone in dark mode so it stays readable on dark cards.
      textColor: {
        primary: {
          DEFAULT: token('--primary-text'),
          foreground: '#ffffff',
        },
      },
      borderRadius: {
        xl: '10px', // LevelCheck card radius
        lg: 'var(--radius)',
        md: 'calc(var(--radius) - 2px)',
        sm: 'calc(var(--radius) - 4px)',
      },
      boxShadow: {
        card: 'var(--card-shadow)',
        menu: 'var(--menu-shadow)',
      },
    },
  },
  plugins: [],
}
