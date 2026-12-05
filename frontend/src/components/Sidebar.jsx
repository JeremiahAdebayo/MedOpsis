import { NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import Icon from './Icon.jsx'

const navigation = [
  { label: 'Dashboard', to: '/', icon: 'dashboard', end: true },
  { label: 'AI Chat', to: '/chat', icon: 'chat' },
  { label: 'Voice Assistant', to: '/voice', icon: 'microphone' },
  { label: 'AI Avatar Consultation', to: '/avatar', icon: 'video' },
  { label: 'Conversation History', to: '/history', icon: 'history' },
  { label: 'Settings', to: '/settings', icon: 'settings' },
]

function SidebarContent({ onNavigate }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const initials = user?.full_name
    ?.split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  async function handleLogout() {
    const warning = await logout()
    onNavigate?.()
    navigate('/login', {
      replace: true,
      state: {
        notice: warning
          ? `You have been signed out on this device. ${warning}`
          : 'You have been signed out.',
      },
    })
  }

  return (
    <>
      <div className="flex h-[76px] items-center gap-3 border-b border-slate-100 px-6">
        <span className="grid size-10 place-items-center rounded-xl bg-teal-700 text-white">
          <Icon name="medical" size={22} />
        </span>
        <span className="text-lg font-bold tracking-tight text-slate-900">
          MedOpsis
        </span>
      </div>

      <nav aria-label="Main navigation" className="flex-1 space-y-1 px-3 py-6">
        <p className="mb-3 px-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
          Workspace
        </p>
        {navigation.map((item) => (
          <NavLink
            key={item.to}
            end={item.end}
            onClick={onNavigate}
            to={item.to}
            className={({ isActive }) =>
              `flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-teal-50 text-teal-800'
                  : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
              }`
            }
          >
            <Icon className="shrink-0" name={item.icon} size={19} />
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="m-3 rounded-xl border border-slate-200 bg-slate-50 p-3">
        <div className="flex items-center gap-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-slate-200 text-sm font-semibold text-slate-700">
            {initials || 'U'}
          </span>
          <span className="min-w-0">
            <span className="block truncate text-sm font-semibold text-slate-800">
              {user?.full_name || 'Account'}
            </span>
            <span className="block truncate text-xs text-slate-500">
              {user?.email || ''}
            </span>
          </span>
        </div>
        <button
          className="mt-3 flex min-h-10 w-full items-center gap-2 rounded-lg px-2 text-sm font-medium text-slate-600 transition-colors hover:bg-white hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-600"
          onClick={handleLogout}
          type="button"
        >
          <Icon name="logout" size={17} />
          Sign out
        </button>
      </div>
    </>
  )
}

function Sidebar({ mobileOpen, onClose }) {
  return (
    <>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-slate-200 bg-white lg:flex">
        <SidebarContent />
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button
            aria-label="Close navigation"
            className="absolute inset-0 size-full cursor-default bg-slate-950/30"
            onClick={onClose}
            type="button"
          />
          <aside className="absolute inset-y-0 left-0 flex w-[min(18rem,88vw)] flex-col border-r border-slate-200 bg-white shadow-xl">
            <SidebarContent onNavigate={onClose} />
          </aside>
        </div>
      )}
    </>
  )
}

export default Sidebar
