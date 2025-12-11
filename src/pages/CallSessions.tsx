import { useState, useEffect } from 'react'
import { io, Socket } from 'socket.io-client'
import SessionList from '../components/SessionList'
import TranscriptView from '../components/TranscriptView'
import { CallSession, TranscriptMessage, AISuggestion } from '../types'
import './CallSessions.css'

const API_BASE = (import.meta as any).env?.VITE_API_BASE || 'http://localhost:8000'
const WS_URL = (import.meta as any).env?.VITE_WS_URL || 'http://localhost:8000'

function CallSessions() {
  const [sessions, setSessions] = useState<CallSession[]>([])
  const [selectedSession, setSelectedSession] = useState<CallSession | null>(null)
  const [socket, setSocket] = useState<Socket | null>(null)
  const [isConnected, setIsConnected] = useState(false)

  useEffect(() => {
    // Initialize WebSocket connection
    const newSocket = io(WS_URL, {
      transports: ['websocket'],
      reconnection: true,
    })

    newSocket.on('connect', () => {
      console.log('Connected to WebSocket server')
      setIsConnected(true)
    })

    newSocket.on('disconnect', () => {
      console.log('Disconnected from WebSocket server')
      setIsConnected(false)
    })

    // Listen for new sessions (when a call comes in)
    newSocket.on('session:new', (data: CallSession) => {
      console.log('New session received:', data)
      setSessions((prev) => {
        // Check if session already exists
        const existing = prev.find((s) => s.call_sid === data.call_sid)
        if (!existing) {
          // Add new session at the top
          return [data, ...prev]
        }
        return prev
      })
    })

    // Listen for session updates
    newSocket.on('session:update', (data: CallSession) => {
      console.log('Session update received:', data)
      setSessions((prev) => {
        const existing = prev.find((s) => s.call_sid === data.call_sid)
        if (existing) {
          return prev.map((s) => (s.call_sid === data.call_sid ? data : s))
        }
        // If session doesn't exist, add it (fallback)
        return [data, ...prev]
      })

      // Update selected session if it's the one being updated
      if (selectedSession?.call_sid === data.call_sid) {
        setSelectedSession(data)
      }
    })

    // Listen for new transcripts (real-time streaming)
    newSocket.on('transcript:message', (data: { call_sid: string; message: TranscriptMessage }) => {
      console.log('Transcript message received:', data)
      
      // Update the session in the list (even if not selected)
      setSessions((prev) => {
        return prev.map((session) => {
          if (session.call_sid === data.call_sid) {
            const existing = session.transcript.find((m) => m.id === data.message.id)
            if (existing) {
              // Update existing message
              return {
                ...session,
                transcript: session.transcript.map((m) =>
                  m.id === data.message.id ? data.message : m
                ),
              }
            } else {
              // Add new message
              return {
                ...session,
                transcript: [...session.transcript, data.message],
              }
            }
          }
          return session
        })
      })

      // Update selected session if it's the one being updated
      if (selectedSession?.call_sid === data.call_sid) {
        setSelectedSession((prev) => {
          if (!prev) return null
          const existing = prev.transcript.find((m) => m.id === data.message.id)
          if (existing) {
            return {
              ...prev,
              transcript: prev.transcript.map((m) =>
                m.id === data.message.id ? data.message : m
              ),
            }
          }
          return {
            ...prev,
            transcript: [...prev.transcript, data.message],
          }
        })
      }
    })

    // Listen for AI suggestions
    newSocket.on('suggestion:update', (data: { call_sid: string; suggestion: AISuggestion }) => {
      if (selectedSession?.call_sid === data.call_sid) {
        setSelectedSession((prev) => {
          if (!prev) return null
          return {
            ...prev,
            ai_suggestions: [...(prev.ai_suggestions || []), data.suggestion],
          }
        })
      }
    })

    setSocket(newSocket)

    // Fetch initial sessions
    fetchSessions()

    return () => {
      newSocket.close()
    }
  }, [])

  const fetchSessions = async () => {
    try {
      const response = await fetch(`${API_BASE}/api/sessions`)
      if (response.ok) {
        const data = await response.json()
        setSessions(data.sessions || [])
      }
    } catch (error) {
      console.error('Failed to fetch sessions:', error)
    }
  }

  const handleSessionSelect = (session: CallSession) => {
    setSelectedSession(session)
    // Join the session room for real-time updates
    if (socket) {
      socket.emit('session:join', { call_sid: session.call_sid })
    }
  }

  const handleMarkResolved = async (callSid: string) => {
    try {
      const response = await fetch(`${API_BASE}/api/sessions/${callSid}/resolve`, {
        method: 'POST',
      })
      if (response.ok) {
        await fetchSessions()
        if (selectedSession?.call_sid === callSid) {
          setSelectedSession((prev) => (prev ? { ...prev, status: 'resolved' } : null))
        }
      }
    } catch (error) {
      console.error('Failed to mark session as resolved:', error)
    }
  }

  const handleRequestDeepAnswer = async (callSid: string, query: string) => {
    try {
      const response = await fetch(`${API_BASE}/api/sessions/${callSid}/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query }),
      })
      if (response.ok) {
        const data = await response.json()
        // Handle deep answer response
        console.log('Deep answer:', data)
      }
    } catch (error) {
      console.error('Failed to request deep answer:', error)
    }
  }

  return (
    <div className="call-sessions">
      <header className="call-sessions-header">
        <h1>Call Assistant Dashboard</h1>
        <div className="connection-status">
          <span className={`status-indicator ${isConnected ? 'connected' : 'disconnected'}`} />
          <span>{isConnected ? 'Connected' : 'Disconnected'}</span>
        </div>
      </header>
      <div className="call-sessions-content">
        <SessionList
          sessions={sessions}
          selectedSession={selectedSession}
          onSelect={handleSessionSelect}
        />
        <TranscriptView
          session={selectedSession}
          onMarkResolved={handleMarkResolved}
          onRequestDeepAnswer={handleRequestDeepAnswer}
        />
      </div>
    </div>
  )
}

export default CallSessions

