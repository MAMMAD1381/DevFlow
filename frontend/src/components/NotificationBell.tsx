import { useAuth } from '../context/useAuth'

export default function NotificationBell() {
  const { notifications } = useAuth()
  const unreadCount = notifications.length

  return (
    <div className="relative inline-block">
      <button
        type="button"
        aria-label="Notifications"
        className="relative flex items-center p-1 text-xl text-white hover:text-blue-200"
      >
        <span aria-hidden="true">??</span>
        {unreadCount > 0 && (
          <span className="absolute -top-1 -right-1 min-w-5 rounded-full bg-red-500 px-1.5 py-0.5 text-center text-xs font-bold text-white">
            {unreadCount}
          </span>
        )}
      </button>

      {unreadCount > 0 && (
        <div className="absolute top-10 right-0 z-50 min-w-60 rounded-md border border-slate-200 bg-white shadow-md">
          <div className="border-b border-slate-200 px-3 py-2 text-sm font-semibold text-slate-700">
            Notifications
          </div>
          <div className="max-h-52 overflow-y-auto py-1">
            {notifications.map((n) => (
              <div
                key={n.id}
                className="border-b border-slate-100 px-3 py-2 text-sm text-slate-700 last:border-b-0"
              >
                {n.message}
              </div>
            ))}
          </div>
          <div className="px-3 py-2 text-center text-xs text-slate-500">
            Auto-dismiss after 5 seconds
          </div>
        </div>
      )}
    </div>
  )
}
