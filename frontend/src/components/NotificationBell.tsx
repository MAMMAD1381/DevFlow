import { useEffect, useRef, useState } from 'react'
import { useAuth } from '../context/useAuth'

export default function NotificationBell() {
  const { notifications, dismissNotification, clearNotifications } = useAuth()
  const [isOpen, setIsOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement | null>(null)
  const unreadCount = notifications.length

  useEffect(() => {
    if (!isOpen) return

    const handlePointerDown = (event: MouseEvent): void => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }

    const handleKeyDown = (event: KeyboardEvent): void => {
      if (event.key === 'Escape') {
        setIsOpen(false)
      }
    }

    document.addEventListener('mousedown', handlePointerDown)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handlePointerDown)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [isOpen])

  return (
    <div ref={containerRef} className="relative inline-block">
      <button
        type="button"
        aria-label="Notifications"
        aria-expanded={isOpen}
        aria-controls="notifications-popover"
        onClick={() => setIsOpen((prev) => !prev)}
        className="relative flex items-center rounded-lg p-2 text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-950 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none"
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
          className="h-5 w-5"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9"
          />
        </svg>
        {unreadCount > 0 && (
          <span className="absolute -top-0.5 -right-0.5 min-w-4.5 rounded-full bg-red-600 px-1 py-0.5 text-center font-mono text-[11px] leading-none font-semibold text-white tabular-nums">
            {unreadCount}
          </span>
        )}
      </button>

      {isOpen && (
        <div
          id="notifications-popover"
          role="region"
          aria-label="Notifications list"
          className="absolute top-11 right-0 z-50 w-72 rounded-xl border border-slate-200 bg-white text-slate-800 shadow-lg"
        >
          <div className="flex items-center justify-between border-b border-slate-200 px-3.5 py-2.5">
            <span className="text-sm font-semibold text-slate-900">Notifications</span>
            <div className="flex items-center gap-2">
              {unreadCount > 0 && (
                <button
                  type="button"
                  onClick={clearNotifications}
                  className="text-xs font-medium text-blue-700 hover:underline"
                >
                  Clear all
                </button>
              )}
              <button
                type="button"
                aria-label="Close notifications"
                onClick={() => setIsOpen(false)}
                className="rounded px-1.5 py-0.5 text-sm text-slate-500 hover:bg-slate-100 hover:text-slate-800"
              >
                &times;
              </button>
            </div>
          </div>

          {unreadCount === 0 ? (
            <p className="px-3.5 py-6 text-center text-xs text-slate-500">No new notifications.</p>
          ) : (
            <ul className="max-h-64 divide-y divide-slate-100 overflow-y-auto">
              {notifications.map((n) => (
                <li
                  key={n.id}
                  className="flex items-start justify-between gap-2 px-3.5 py-2.5 text-sm text-slate-700"
                >
                  <div className="min-w-0 flex-1">
                    <p className="break-words text-slate-800">{n.message}</p>
                    <p className="mt-0.5 font-mono text-xs text-slate-400 tabular-nums">
                      {n.receivedAt}
                    </p>
                  </div>
                  <button
                    type="button"
                    aria-label={`Dismiss notification: ${n.message}`}
                    onClick={() => dismissNotification(n.id)}
                    className="shrink-0 rounded px-1.5 py-0.5 text-xs text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                  >
                    &times;
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
