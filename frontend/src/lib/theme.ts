import { useCallback, useEffect, useState } from 'react'

export type Theme = 'light' | 'dark'

/** Same per-browser key as LevelCheck. index.html applies it before first paint. */
const STORAGE_KEY = 'ui_theme'

function currentTheme(): Theme {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'
}

export function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme
  try {
    localStorage.setItem(STORAGE_KEY, theme)
  } catch {
    // private mode / storage disabled: the theme still applies for this page
  }
  document.dispatchEvent(new CustomEvent('themechange'))
}

/** The active theme and a setter. Colours themselves come from the CSS
 * variables in index.css, so components normally never need this — only
 * things that must pick a non-CSS theme (e.g. a code editor's theme). */
export function useTheme(): [Theme, (theme: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(currentTheme)
  useEffect(() => {
    const sync = () => setTheme(currentTheme())
    document.addEventListener('themechange', sync)
    return () => document.removeEventListener('themechange', sync)
  }, [])
  return [theme, useCallback((next: Theme) => applyTheme(next), [])]
}
