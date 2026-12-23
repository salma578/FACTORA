import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  History,
  Bookmark,
  Home,
  Menu,
  Moon,
  Newspaper,
  Settings,
  ShieldCheck,
  Sun,
  X,
  BarChart3,
  LayoutDashboard,
  UserCircle,
  LogOut,
} from 'lucide-react'
import { useTheme } from '../../context/theme'
import { useAuth } from '../../context/AuthContext'
import Logo from './Logo'

function AppLayout() {
  const [open, setOpen] = useState(false)
  const [logoutError, setLogoutError] = useState('')
  const { resolved, setMode } = useTheme()
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const visibleLinks = user
    ? [
        { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, end: true },
        { to: '/verify', label: 'Verify News', icon: ShieldCheck },
        { to: '/live-news', label: 'Live News', icon: Newspaper },
        { to: '/history', label: 'History', icon: History },
        { to: '/bookmarks', label: 'Bookmarks', icon: Bookmark },
        { to: '/analytics', label: 'Analytics', icon: BarChart3 },
        { to: '/profile', label: 'Profile', icon: UserCircle },
        { to: '/settings', label: 'Settings', icon: Settings },
        ...(user.role === 'admin'
          ? [{ to: '/admin', label: 'Admin', icon: Settings }]
          : []),
      ]
    : [
        { to: '/', label: 'Home', icon: Home, end: true },
        { to: '/about', label: 'About', icon: ShieldCheck },
        { to: '/login', label: 'Login', icon: UserCircle },
        { to: '/register', label: 'Register', icon: UserCircle },
      ]

  async function handleLogout() {
    setLogoutError('')
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch (error) {
      setLogoutError(error.message)
    }
  }

  function toggleTheme() {
    setMode(resolved === 'dark' ? 'light' : 'dark')
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <Logo />
        <button
          type="button"
          className="nav-toggle"
          aria-label={open ? 'Close navigation' : 'Open navigation'}
          onClick={() => setOpen((current) => !current)}
        >
          {open ? <X /> : <Menu />}
        </button>
        <nav className={open ? 'nav-open' : ''} aria-label="Primary navigation">
          {visibleLinks.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setOpen(false)}
            >
              <Icon size={18} />
              {label}
            </NavLink>
          ))}
        </nav>
        {user && (
          <button
            type="button"
            className="theme-toggle"
            aria-label="Logout"
            onClick={handleLogout}
          >
            <LogOut />
          </button>
        )}
        <button
          type="button"
          className="theme-toggle"
          aria-label={`Switch to ${resolved === 'dark' ? 'light' : 'dark'} theme`}
          onClick={toggleTheme}
        >
          {resolved === 'dark' ? <Sun /> : <Moon />}
        </button>
      </header>
      {logoutError && <p className="error-banner" role="alert">{logoutError}</p>}
      <main className="page-container">
        <Outlet />
      </main>
      <footer>
        <Logo compact />
        <p>FACTORA assists news verification but does not guarantee factual truth.</p>
        <small>Academic project · AI predictions are not definitive fact-checks.</small>
      </footer>
    </div>
  )
}

export default AppLayout
