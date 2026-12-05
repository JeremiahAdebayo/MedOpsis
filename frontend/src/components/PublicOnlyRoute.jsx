import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import Icon from './Icon.jsx'

function PublicOnlyRoute() {
  const { loading, user } = useAuth()

  if (loading) {
    return (
      <main className="grid min-h-screen place-items-center bg-slate-50">
        <div aria-live="polite" className="text-center">
          <span className="mx-auto grid size-12 place-items-center rounded-xl bg-teal-700 text-white">
            <Icon className="animate-spin" name="medical" size={24} />
          </span>
          <p className="mt-4 text-sm font-medium text-slate-600">
            Checking your session…
          </p>
        </div>
      </main>
    )
  }

  return user ? <Navigate replace to="/" /> : <Outlet />
}

export default PublicOnlyRoute
