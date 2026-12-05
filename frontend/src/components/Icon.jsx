const iconPaths = {
  dashboard: (
    <>
      <rect x="3.5" y="3.5" width="7" height="7" rx="1.5" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="1.5" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="1.5" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="1.5" />
    </>
  ),
  chat: (
    <>
      <path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H6l-3 2v-6.5A7.5 7.5 0 1 1 20 11.5Z" />
      <path d="M8 11h.01M12 11h.01M16 11h.01" />
    </>
  ),
  microphone: (
    <>
      <rect x="9" y="3" width="6" height="12" rx="3" />
      <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3m-4 0h8" />
    </>
  ),
  microphoneOff: (
    <>
      <path d="M9 9v3a3 3 0 0 0 5.1 2.1M15 9V6a3 3 0 0 0-5.8-1" />
      <path d="M5.5 11.5a6.5 6.5 0 0 0 11 4.6M12 18v3m-4 0h8M3 3l18 18" />
    </>
  ),
  video: (
    <>
      <rect x="3" y="6" width="13" height="12" rx="2" />
      <path d="m16 10 5-3v10l-5-3" />
    </>
  ),
  cameraOff: (
    <>
      <path d="M10 6h4l2 2h3a2 2 0 0 1 2 2v6m-2 2H5a2 2 0 0 1-2-2V10a2 2 0 0 1 2-2h1" />
      <path d="m16 11 5-3v6m-8-1a3 3 0 0 1-4-4M3 3l18 18" />
    </>
  ),
  phoneOff: (
    <>
      <path d="M4.5 4.5a2 2 0 0 1 2.8 0l2 2a2 2 0 0 1 .3 2.5L8.4 10.7a14 14 0 0 0 4.9 4.9l1.7-1.2a2 2 0 0 1 2.5.3l2 2a2 2 0 0 1 0 2.8l-1 1a3 3 0 0 1-3.1.7A23 23 0 0 1 2.8 9.6a3 3 0 0 1 .7-3.1l1-1ZM3 3l18 18" />
    </>
  ),
  history: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7v5l3.5 2" />
    </>
  ),
  settings: (
    <>
      <path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Z" />
      <path d="m19.4 15 .1.1 1.1.9-1.6 2.8-1.3-.5a2 2 0 0 0-1.8.2l-.2.1-.2 1.4h-3.2l-.2-1.4a2 2 0 0 0-2-1.2l-1.3.5-1.6-2.8 1.1-.9a2 2 0 0 0 0-2.4l-1.1-.9 1.6-2.8 1.3.5a2 2 0 0 0 2-1.2l.2-1.4h3.2l.2 1.4a2 2 0 0 0 2 1.2l1.3-.5 1.6 2.8-1.1.9a2 2 0 0 0-.1 2.4Z" />
    </>
  ),
  bell: (
    <>
      <path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9Zm-8 12h4" />
    </>
  ),
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  shield: (
    <>
      <path d="M12 3 19 6v5c0 4.5-2.8 8-7 10-4.2-2-7-5.5-7-10V6l7-3Z" />
      <path d="m9 12 2 2 4-4" />
    </>
  ),
  medical: (
    <>
      <path d="M12 3.5v17M3.5 12h17" />
      <rect x="3" y="3" width="18" height="18" rx="5" />
    </>
  ),
  globe: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M3.5 12h17M12 3c2.4 2.4 3.5 5.4 3.5 9s-1.1 6.6-3.5 9c-2.4-2.4-3.5-5.4-3.5-9S9.6 5.4 12 3Z" />
    </>
  ),
  send: (
    <>
      <path d="m21 3-7.2 18-3.4-7.4L3 10.2 21 3Z" />
      <path d="M10.4 13.6 15 9" />
    </>
  ),
  logout: (
    <>
      <path d="M10 17l5-5-5-5m5 5H3" />
      <path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" />
    </>
  ),
  arrow: <path d="M5 12h14m-6-6 6 6-6 6" />,
  info: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5m0-8h.01" />
    </>
  ),
}

function Icon({ name, size = 20, className = '' }) {
  return (
    <svg
      aria-hidden="true"
      className={className}
      fill="none"
      height={size}
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="1.8"
      viewBox="0 0 24 24"
      width={size}
    >
      {iconPaths[name]}
    </svg>
  )
}

export default Icon
