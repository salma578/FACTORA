import { useEffect, useMemo, useState } from 'react'
import { ThemeContext } from './theme'

export function ThemeProvider({ children }) {
  const [mode, setMode] = useState(
    () => localStorage.getItem('factora-theme') || 'system',
  )
  const [systemDark, setSystemDark] = useState(
    () => window.matchMedia('(prefers-color-scheme: dark)').matches,
  )
  const resolved = mode === 'system' ? (systemDark ? 'dark' : 'light') : mode

  useEffect(() => {
    localStorage.setItem('factora-theme', mode)
    document.documentElement.dataset.theme = resolved
  }, [mode, resolved])

  useEffect(() => {
    if (mode !== 'system') {
      return undefined
    }
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const update = () => setSystemDark(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [mode])

  const value = useMemo(
    () => ({ mode, resolved, setMode }),
    [mode, resolved],
  )
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}
