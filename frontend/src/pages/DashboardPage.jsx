import Button from '../components/Button.jsx'
import Icon from '../components/Icon.jsx'

const languages = [
  { name: 'English', code: 'EN' },
  { name: 'Yoruba', code: 'YO' },
  { name: 'Hausa', code: 'HA' },
  { name: 'Igbo', code: 'IG' },
]

const sampleActivities = [
  { title: 'General wellness information', category: 'AI Medical Chat' },
  { title: 'Preparing for a healthcare visit', category: 'Voice Assistant' },
  { title: 'Understanding common health terms', category: 'AI Medical Chat' },
]

function FeatureCard({ icon, title, description, to, action }) {
  return (
    <article className="flex h-full flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <span className="mb-5 grid size-12 place-items-center rounded-xl bg-teal-50 text-teal-800">
        <Icon name={icon} size={23} />
      </span>
      <h3 className="text-lg font-semibold text-slate-900">{title}</h3>
      <p className="mt-2 flex-1 text-sm leading-6 text-slate-600">
        {description}
      </p>
      <Button className="mt-6 w-full sm:w-fit" to={to}>
        {action}
        <Icon name="arrow" size={17} />
      </Button>
    </article>
  )
}

function DashboardPage() {
  return (
    <div className="space-y-7 sm:space-y-8">
      <section>
        <p className="text-sm font-semibold text-teal-800">Good morning</p>
        <h2 className="mt-2 text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
          How can MedOpsis help you today?
        </h2>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600 sm:text-base">
          Choose a way to explore health information at your own pace.
        </p>
      </section>

      <section aria-label="Ways to get support" className="grid gap-4 md:grid-cols-2">
        <FeatureCard
          action="Start a conversation"
          description="Ask health questions and get AI-assisted medical information in clear, approachable language."
          icon="chat"
          title="AI Medical Chat"
          to="/chat"
        />
        <FeatureCard
          action="Start voice consultation"
          description="Speak naturally with MedOpsis in your preferred language."
          icon="microphone"
          title="Voice Assistant"
          to="/voice"
        />
        <FeatureCard
          action="Meet the avatar"
          description="Start a live video consultation with the MedOpsis AI avatar."
          icon="video"
          title="AI Avatar Consultation"
          to="/avatar"
        />
      </section>

      <section className="grid gap-4 xl:grid-cols-[0.85fr_1.15fr]">
        <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="flex items-start gap-3">
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-slate-100 text-slate-700">
              <Icon name="globe" size={20} />
            </span>
            <div>
              <h3 className="font-semibold text-slate-900">Supported languages</h3>
              <p className="mt-1 text-sm text-slate-500">
                Choose the language that feels most comfortable.
              </p>
            </div>
          </div>
          <ul className="mt-5 grid grid-cols-2 gap-3">
            {languages.map((language) => (
              <li
                className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-3 text-sm font-medium text-slate-700"
                key={language.code}
              >
                <span className="grid size-7 place-items-center rounded-lg bg-teal-50 text-[10px] font-bold text-teal-800">
                  {language.code}
                </span>
                {language.name}
              </li>
            ))}
          </ul>
        </article>

        <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="font-semibold text-slate-900">Recent activity</h3>
              <p className="mt-1 text-sm text-slate-500">
                Examples only — no real user activity is shown.
              </p>
            </div>
            <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
              Sample data
            </span>
          </div>
          <ul className="mt-3 divide-y divide-slate-100">
            {sampleActivities.map((activity) => (
              <li
                className="flex items-center justify-between gap-3 py-3"
                key={activity.title}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-slate-50 text-slate-600">
                    <Icon
                      name={activity.category === 'AI Medical Chat' ? 'chat' : 'microphone'}
                      size={17}
                    />
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium text-slate-800">
                      {activity.title}
                    </span>
                    <span className="block text-xs text-slate-500">
                      {activity.category}
                    </span>
                  </span>
                </div>
                <span className="shrink-0 text-xs text-slate-400">Demo</span>
              </li>
            ))}
          </ul>
        </article>
      </section>

      <aside className="flex items-start gap-3 rounded-2xl border border-teal-100 bg-teal-50/70 p-4 sm:p-5">
        <Icon className="mt-0.5 shrink-0 text-teal-800" name="shield" size={20} />
        <p className="text-sm leading-6 text-slate-700">
          <span className="font-semibold text-slate-900">A note on your care: </span>
          MedOpsis provides health information and does not replace professional
          medical care.
        </p>
      </aside>
    </div>
  )
}

export default DashboardPage
