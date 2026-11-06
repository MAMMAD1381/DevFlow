import { useAuth } from '../AuthContext'

export default function NotificationBell() {
  const { notifications } = useAuth()

  const unreadCount = notifications.length

  return (
    <div style={{ position: 'relative', display: 'inline-block' }}>
      <button
        style={{
          background: 'none',
          border: 'none',
          color: '#fff',
          cursor: 'pointer',
          fontSize: '1.5rem',
          padding: '0.25rem',
          display: 'flex',
          alignItems: 'center',
        }}
      >
        🔔
        {unreadCount > 0 && (
          <span
            style={{
              position: 'absolute',
              top: '0',
              right: '0',
              background: '#ef4444',
              color: '#fff',
              fontSize: '0.7rem',
              fontWeight: 'bold',
              borderRadius: '50%',
              padding: '0.15rem 0.25rem',
              minWidth: '1.2rem',
              textAlign: 'center',
            }}
          >
            {unreadCount}
          </span>
        )}
      </button>

      {unreadCount > 0 && (
        <div
          style={{
            position: 'absolute',
            top: '2.5rem',
            right: '0',
            background: '#fff',
            border: '1px solid #e5e7eb',
            borderRadius: '6px',
            boxShadow: '0 4px 6px -1px rgba(0, 0, 0, 0.1)',
            minWidth: '240px',
            zIndex: 50,
          }}
        >
          <div style={{ padding: '0.5rem 0.75rem', fontWeight: '600', color: '#374151', borderBottom: '1px solid #e5e7eb' }}>
            Notifications
          </div>
          <div style={{ maxHeight: '200px', overflowY: 'auto', padding: '0.5rem 0' }}>
            {notifications.map((n) => (
              <div
                key={n.id}
                style={{
                  padding: '0.5rem 0.75rem',
                  fontSize: '0.875rem',
                  color: '#374151',
                  borderBottom: '1px solid #f3f4f6',
                  cursor: 'default',
                }}
              >
                {n.message}
              </div>
            ))}
          </div>
          <div style={{ padding: '0.5rem 0.75rem', fontSize: '0.75rem', color: '#6b7280', textAlign: 'center' }}>
            Auto-dismiss after 5 seconds
          </div>
        </div>
      )}
    </div>
  )
}
