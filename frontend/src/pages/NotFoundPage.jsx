import Button from '../components/Button.jsx'

function NotFoundPage() {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white px-5 py-12 text-center shadow-sm sm:px-8 sm:py-16">
      <p className="text-sm font-semibold text-teal-800">404 · Page not found</p>
      <h2 className="mt-3 text-2xl font-semibold tracking-tight text-slate-900">
        We couldn’t find that page.
      </h2>
      <p className="mt-2 text-sm text-slate-600">
        The address may be outdated, or the page may have moved.
      </p>
      <Button className="mt-6" to="/">
        Return to dashboard
      </Button>
    </section>
  )
}

export default NotFoundPage
