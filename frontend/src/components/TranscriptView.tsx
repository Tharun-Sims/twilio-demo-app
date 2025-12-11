import { useState, useEffect, useRef } from 'react'
import { format } from 'date-fns'
import { CallSession, AISuggestion } from '../types'
import './TranscriptView.css'

interface TranscriptViewProps {
  session: CallSession | null
  onMarkResolved: (callSid: string) => void
  onRequestDeepAnswer: (callSid: string, query: string) => void
}

function TranscriptView({ session, onMarkResolved, onRequestDeepAnswer }: TranscriptViewProps) {
  const [query, setQuery] = useState('')
  const transcriptEndRef = useRef<HTMLDivElement>(null)
  const suggestionsEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (transcriptEndRef.current) {
      transcriptEndRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [session?.transcript])

  useEffect(() => {
    if (suggestionsEndRef.current) {
      suggestionsEndRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [session?.ai_suggestions])

  if (!session) {
    return (
      <div className="transcript-view empty">
        <div className="empty-state">
          <h3>Select a call session</h3>
          <p>Choose a session from the list to view the transcript and AI suggestions</p>
        </div>
      </div>
    )
  }

  const isActive = session.status === 'active'

  return (
    <div className="transcript-view">
      <div className="transcript-header">
        <div className="transcript-header-info">
          <h2>{session.from_number}</h2>
          <div className="transcript-meta">
            <span>Started: {format(new Date(session.started_at), 'PPpp')}</span>
            {session.ended_at && (
              <span>Ended: {format(new Date(session.ended_at), 'PPpp')}</span>
            )}
          </div>
        </div>
        <div className="transcript-header-actions">
          {isActive && <div className="active-badge">Active Call</div>}
          {session.status !== 'resolved' && (
            <button
              className="btn btn-primary"
              onClick={() => onMarkResolved(session.call_sid)}
            >
              Mark Resolved
            </button>
          )}
        </div>
      </div>

      <div className="transcript-content">
        <div className="transcript-messages">
          <div className="messages-header">Conversation</div>
          <div className="messages-list">
            {session.transcript.length === 0 ? (
              <div className="empty-messages">
                <p>Waiting for transcript...</p>
              </div>
            ) : (
              session.transcript.map((message) => (
                <div
                  key={message.id}
                  className={`message ${message.speaker} ${message.is_final ? 'final' : 'partial'}`}
                >
                  <div className="message-header">
                    <span className="message-speaker">
                      {message.speaker === 'customer' ? 'Customer' : 'Agent'}
                    </span>
                    <span className="message-time">
                      {format(new Date(message.timestamp), 'HH:mm:ss')}
                    </span>
                  </div>
                  <div className="message-text">{message.text}</div>
                  {!message.is_final && <div className="message-indicator">...</div>}
                </div>
              ))
            )}
            <div ref={transcriptEndRef} />
          </div>
        </div>

        <div className="ai-suggestions">
          <div className="suggestions-header">AI Suggestions</div>
          <div className="suggestions-list">
            {session.ai_suggestions.length === 0 ? (
              <div className="empty-suggestions">
                <p>AI suggestions will appear here as the conversation progresses</p>
              </div>
            ) : (
              session.ai_suggestions.map((suggestion) => (
                <AISuggestionCard key={suggestion.id} suggestion={suggestion} />
              ))
            )}
            <div ref={suggestionsEndRef} />
          </div>
        </div>
      </div>

      <div className="transcript-footer">
        <input
          type="text"
          className="query-input"
          placeholder="Ask a question for deeper analysis..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyPress={(e) => {
            if (e.key === 'Enter' && query.trim()) {
              onRequestDeepAnswer(session.call_sid, query)
              setQuery('')
            }
          }}
        />
        <button
          className="btn btn-secondary"
          onClick={() => {
            if (query.trim()) {
              onRequestDeepAnswer(session.call_sid, query)
              setQuery('')
            }
          }}
          disabled={!query.trim()}
        >
          Query
        </button>
      </div>
    </div>
  )
}

interface AISuggestionCardProps {
  suggestion: AISuggestion
}

function AISuggestionCard({ suggestion }: AISuggestionCardProps) {
  const getTypeLabel = (type: string) => {
    const labels: Record<string, string> = {
      intent: 'Intent',
      entity: 'Entity',
      kb_hit: 'KB Match',
      answer: 'Answer',
    }
    return labels[type] || type
  }

  const getTypeColor = (type: string) => {
    const colors: Record<string, string> = {
      intent: '#2196f3',
      entity: '#9c27b0',
      kb_hit: '#4caf50',
      answer: '#ff9800',
    }
    return colors[type] || '#666'
  }

  return (
    <div className="suggestion-card">
      <div className="suggestion-header">
        <span
          className="suggestion-type"
          style={{ backgroundColor: getTypeColor(suggestion.type) }}
        >
          {getTypeLabel(suggestion.type)}
        </span>
        <span className="suggestion-confidence">
          {Math.round(suggestion.confidence * 100)}%
        </span>
      </div>
      <div className="suggestion-content">{suggestion.content}</div>
      {suggestion.metadata && Object.keys(suggestion.metadata).length > 0 && (
        <div className="suggestion-metadata">
          {Object.entries(suggestion.metadata).map(([key, value]) => (
            <div key={key} className="metadata-item">
              <span className="metadata-key">{key}:</span>
              <span className="metadata-value">{String(value)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default TranscriptView

