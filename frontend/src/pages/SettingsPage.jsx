import { useState } from 'react'
import Icon from '../components/Icon.jsx'
import { useAuth } from '../context/AuthContext.jsx'

const languages = [
  { value: 'en', label: 'English' },
  { value: 'yo', label: 'Yoruba' },
  { value: 'ha', label: 'Hausa' },
  { value: 'ig', label: 'Igbo' },
]

function SettingsPage() {
  const [language, setLanguage] = useState('en')
  const { user } = useAuth()
  const initials = user?.full_name
    ?.split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex items-center gap-3">
          <span className="grid size-10 place-items-center rounded-xl bg-teal-50 text-teal-800">
            <Icon name="globe" size={20} />
          </span>
          <div>
            <h2 className="font-semibold text-slate-900">Language preference</h2>
            <p className="mt-1 text-sm text-slate-500">
              Select a preferred language for a future experience.
            </p>
          </div>
        </div>
        <div className="mt-5 max-w-sm">
          <label
            className="mb-2 block text-sm font-medium text-slate-700"
            htmlFor="preferred-language"
          >
            Preferred language
          </label>
          <select
            className="min-h-12 w-full rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-800 outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
            id="preferred-language"
            onChange={(event) => setLanguage(event.target.value)}
            value={language}
          >
            {languages.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
          <p className="mt-2 text-xs text-slate-500">
            This choice is only kept while this page is open.
          </p>
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex items-center gap-3">
          <span className="grid size-10 place-items-center rounded-xl bg-slate-100 text-slate-700">
            <Icon name="medical" size={20} />
          </span>
          <div>
            <h2 className="font-semibold text-slate-900">Profile</h2>
            <p className="mt-1 text-sm text-slate-500">
              Profile management is not available in this preview.
            </p>
          </div>
        </div>
        <div className="mt-5 flex items-center gap-3 rounded-xl bg-slate-50 p-4">
          <span className="grid size-11 place-items-center rounded-full bg-slate-200 text-sm font-semibold text-slate-700">
            {initials || 'U'}
          </span>
          <div>
            <p className="text-sm font-medium text-slate-800">
              {user?.full_name || 'Account'}
            </p>
            <p className="text-xs text-slate-500">{user?.email}</p>
          </div>
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="font-semibold text-slate-900">About MedOpsis</h2>
        <p className="mt-2 text-sm leading-6 text-slate-600">
          MedOpsis provides AI-assisted text, voice, and avatar experiences
          for informational health support.
        </p>
        <div className="mt-5 flex items-start gap-3 rounded-xl border border-teal-100 bg-teal-50/70 p-4">
          <Icon className="mt-0.5 shrink-0 text-teal-800" name="shield" size={19} />
          <p className="text-sm leading-6 text-slate-700">
            MedOpsis provides health information and does not replace
            professional medical care. If you have urgent or concerning
            symptoms, contact a qualified healthcare professional or local
            emergency services.
          </p>
        </div>
      </section>
    </div>
  )
}

export default SettingsPage
