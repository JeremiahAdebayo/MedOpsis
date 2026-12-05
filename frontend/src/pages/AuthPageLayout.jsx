import Icon from '../components/Icon.jsx'
import { Link } from 'react-router-dom'

function AuthPageLayout({ children, subtitle, title }) {
  return (
    <main className="grid min-h-screen bg-slate-50 lg:grid-cols-[1fr_0.85fr]">
      <section className="flex items-center justify-center px-5 py-10 sm:px-8">
        <div className="w-full max-w-md">
          <Link className="mb-9 inline-flex items-center gap-3" to="/">
            <span className="grid size-10 place-items-center rounded-xl bg-teal-700 text-white">
              <Icon name="medical" size={22} />
            </span>
            <span className="text-lg font-bold tracking-tight text-slate-900">
              MedOpsis
            </span>
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
            {title}
          </h1>
          <p className="mt-2 text-sm leading-6 text-slate-600">{subtitle}</p>
          <div className="mt-7">{children}</div>
          <p className="mt-8 text-center text-xs leading-5 text-slate-500">
            MedOpsis provides health information and does not replace
            professional medical care.
          </p>
        </div>
      </section>
      <aside className="hidden flex-col justify-between bg-slate-900 p-10 text-white lg:flex xl:p-14">
        <span className="grid size-12 place-items-center rounded-2xl bg-white/10 text-teal-200">
          <Icon name="shield" size={25} />
        </span>
        <div className="max-w-lg pb-10">
          <p className="text-sm font-semibold text-teal-200">
            Health information, thoughtfully
          </p>
          <h2 className="mt-3 text-3xl font-semibold leading-tight tracking-tight xl:text-4xl">
            A clearer starting point for your health questions.
          </h2>
          <p className="mt-4 max-w-md text-sm leading-6 text-slate-300">
            Explore information in a supportive space. For personal care
            decisions, consult a qualified healthcare professional.
          </p>
        </div>
        <p className="text-xs text-slate-400">MedOpsis · Informational support</p>
      </aside>
    </main>
  )
}

export default AuthPageLayout
