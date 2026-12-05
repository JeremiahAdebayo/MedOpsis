import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import Button from './Button.jsx'
import Icon from './Icon.jsx'

function AuthLoading() {
  return (
    <main className="grid min-h-screen place-items-center bg-slate-50 px-5">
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

function ProtectedRoute() {
  const { loading, user, sessionError, refreshCurrentUser, logout } = useAuth()
  const location = useLocation()

  if (loading) return <AuthLoading />
  if (user) return <Outlet />
  if (sessionError) {
    return (
      <main className="grid min-h-screen place-items-center bg-slate-50 px-5">
        <section className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-7 text-center shadow-sm">
          <span className="mx-auto grid size-12 place-items-center rounded-xl bg-amber-50 text-amber-700">
            <Icon name="info" size={23} />
          </span>
          <h1 className="mt-4 text-lg font-semibold text-slate-900">
            We couldn’t verify your session
          </h1>
          <p className="mt-2 text-sm leading-6 text-slate-600">{sessionError}</p>
          <div className="mt-6 flex justify-center gap-3">
            <Button onClick={refreshCurrentUser}>Try again</Button>
            <Button
              onClick={async () => {
                await logout()
              }}
              variant="secondary"
            >
              Sign out
            </Button>
          </div>
        </section>
      </main>
    )
  }

  return <Navigate replace state={{ from: location }} to="/login" />
}

export default ProtectedRoute
