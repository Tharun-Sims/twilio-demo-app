import { format, formatDistanceToNow } from 'date-fns'
import { CallSession } from '../types'
import './SessionList.css'

interface SessionListProps {
  sessions: CallSession[]
  selectedSession: CallSession | null
  onSelect: (session: CallSession) => void
}

function SessionList({ sessions, selectedSession, onSelect }: SessionListProps) {
  const activeSessions = sessions.filter((s) => s.status === 'active')
  const otherSessions = sessions.filter((s) => s.status !== 'active')

  return (
    <div className="session-list">
      <div className="session-list-header">
        <h2>Sessions</h2>
        {activeSessions.length > 0 && (
          <span className="active-count">{activeSessions.length} active</span>
        )}
      </div>
      <div className="session-list-content">
        {activeSessions.length > 0 && (
          <div className="session-group">
            <div className="session-group-header">Active Calls</div>
            {activeSessions.map((session) => (
              <SessionItem
                key={session.call_sid}
                session={session}
                isSelected={selectedSession?.call_sid === session.call_sid}
                onClick={() => onSelect(session)}
              />
            ))}
          </div>
        )}
        {otherSessions.length > 0 && (
          <div className="session-group">
            <div className="session-group-header">Recent Calls</div>
            {otherSessions.map((session) => (
              <SessionItem
                key={session.call_sid}
                session={session}
                isSelected={selectedSession?.call_sid === session.call_sid}
                onClick={() => onSelect(session)}
              />
            ))}
          </div>
        )}
        {sessions.length === 0 && (
          <div className="empty-state">
            <p>No call sessions yet</p>
            <p className="empty-state-subtitle">Incoming calls will appear here</p>
          </div>
        )}
      </div>
    </div>
  )
}

interface SessionItemProps {
  session: CallSession
  isSelected: boolean
  onClick: () => void
}

function SessionItem({ session, isSelected, onClick }: SessionItemProps) {
  const isActive = session.status === 'active'
  const lastMessage = session.transcript[session.transcript.length - 1]
  const preview = lastMessage?.text || 'No transcript yet'

  return (
    <div
      className={`session-item ${isSelected ? 'selected' : ''} ${isActive ? 'active' : ''}`}
      onClick={onClick}
    >
      <div className="session-item-header">
        <div className="session-item-number">{session.from_number}</div>
        {isActive && <div className="active-indicator" />}
      </div>
      <div className="session-item-preview">{preview.substring(0, 60)}...</div>
      <div className="session-item-footer">
        <span className="session-item-time">
          {isActive
            ? 'Active now'
            : formatDistanceToNow(new Date(session.started_at), { addSuffix: true })}
        </span>
        <span className={`session-item-status status-${session.status}`}>
          {session.status}
        </span>
      </div>
    </div>
  )
}

export default SessionList

