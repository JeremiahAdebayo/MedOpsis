import { useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import Icon from './Icon.jsx'

const pageDetails = {
  '/': {
    title: 'Dashboard',
    description: 'Your health support workspace',
  },
  '/chat': {
    title: 'AI Medical Chat',
    description: 'Explore health information in a supportive space',
  },
  '/voice': {
    title: 'Voice Assistant',
    description: 'A voice experience in your preferred language',
  },
  '/avatar': {
    title: 'AI Avatar Consultation',
    description: 'A real-time video conversation with MedOpsis',
  },
  '/history': {
    title: 'Conversation History',
    description: 'Review your past conversations',
  },
  '/settings': {
    title: 'Settings',
    description: 'Manage your application preferences',
  },
  '/not-found': {
    title: 'Page not found',
    description: 'The page you are looking for is unavailable',
  },
}

function Header({ onMenuClick }) {
  const { pathname } = useLocation()
  const { user } = useAuth()
  const page = pageDetails[pathname] || pageDetails['/not-found']
  const initials = user?.full_name
    ?.split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="flex min-h-[76px] items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button
            aria-label="Open navigation"
            className="grid size-10 shrink-0 place-items-center rounded-xl text-slate-600 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-600 lg:hidden"
            onClick={onMenuClick}
            type="button"
          >
            <Icon name="menu" />
          </button>
          <div className="min-w-0">
            <h1 className="truncate text-lg font-semibold tracking-tight text-slate-900 sm:text-xl">
              {page.title}
            </h1>
            <p className="hidden truncate text-sm text-slate-500 sm:block">
              {page.description}
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2 sm:gap-3">
          <span className="hidden items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600 md:inline-flex">
            <Icon className="text-teal-700" name="globe" size={17} />
            English
          </span>
          <button
            aria-label="Notifications (visual preview)"
            className="relative grid size-10 place-items-center rounded-xl text-slate-600 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-600"
            type="button"
          >
            <Icon name="bell" size={19} />
            <span className="absolute right-2 top-2 size-2 rounded-full bg-teal-600" />
          </button>
          <div className="flex items-center gap-2 border-l border-slate-200 pl-2 sm:pl-3">
            <span className="grid size-9 place-items-center rounded-full bg-teal-100 text-sm font-semibold text-teal-800">
              {initials || 'U'}
            </span>
            <span className="hidden max-w-40 xl:block">
              <span className="block truncate text-sm font-medium text-slate-700">
                {user?.full_name || 'Account'}
              </span>
              <span className="block truncate text-xs text-slate-500">
                {user?.email || ''}
              </span>
            </span>
          </div>
        </div>
      </div>
    </header>
  )
}

export default Header
