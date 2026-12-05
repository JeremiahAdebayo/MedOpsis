import Button from '../components/Button.jsx'
import Icon from '../components/Icon.jsx'

function HistoryPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <section className="rounded-2xl border border-slate-200 bg-white px-5 py-10 text-center shadow-sm sm:px-8 sm:py-14">
        <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-slate-100 text-slate-600">
          <Icon name="history" size={25} />
        </span>
        <h2 className="mt-5 text-lg font-semibold text-slate-900">
          Saved conversations aren’t available to browse yet
        </h2>
        <p className="mx-auto mt-2 max-w-lg text-sm leading-6 text-slate-600">
          MedOpsis saves chat messages to provide context during a conversation,
          but the backend does not currently provide an endpoint to list saved
          conversations or retrieve their messages.
        </p>
        <Button className="mt-6" to="/chat" variant="secondary">
          Start a new chat
        </Button>
      </section>

      <aside className="flex items-start gap-3 rounded-2xl border border-teal-100 bg-teal-50/70 p-4 sm:p-5">
        <Icon className="mt-0.5 shrink-0 text-teal-800" name="info" size={20} />
        <p className="text-sm leading-6 text-slate-700">
          Existing conversations cannot be opened or continued from this page.
          No conversation records are fabricated or shown as history.
        </p>
      </aside>
    </div>
  )
}

export default HistoryPage
