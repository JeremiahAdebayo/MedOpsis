import { Link } from 'react-router-dom'

const variants = {
  primary:
    'bg-teal-700 text-white shadow-sm hover:bg-teal-800 focus-visible:ring-teal-600',
  secondary:
    'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 focus-visible:ring-teal-600',
  subtle:
    'bg-teal-50 text-teal-800 hover:bg-teal-100 focus-visible:ring-teal-600',
}

function Button({
  children,
  className = '',
  to,
  variant = 'primary',
  type = 'button',
  ...props
}) {
  const classes = `inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${className}`

  if (to) {
    return (
      <Link className={classes} to={to} {...props}>
        {children}
      </Link>
    )
  }

  return (
    <button className={classes} type={type} {...props}>
      {children}
    </button>
  )
}

export default Button
