import { useState, useEffect } from 'react'
import { io, Socket } from 'socket.io-client'
import SessionList from '../components/SessionList'
import TranscriptView from '../components/TranscriptView'
import { CallSession, TranscriptMessage, AISuggestion } from '../types'
import './CallSessions.css'

// Use single base URL for both API and WebSocket
const API_BASE = (import.meta as any).env?.VITE_API_BASE || 'http://localhost:8000'
const WS_URL = API_BASE // WebSocket uses same base URL

function CallSessions() {
  const [sessions, setSessions] = useState<CallSession[]>([])
  const [selectedSession, setSelectedSession] = useState<CallSession | null>(null)
  const [socket, setSocket] = useState<Socket | null>(null)
  const [isConnected, setIsConnected] = useState(false)

  useEffect(() => {
    // Initialize WebSocket connection
    const newSocket = io(WS_URL, {
      transports: ['websocket', 'polling'], // Fallback to polling if websocket fails
      reconnection: true,
      reconnectionAttempts: 5,
      reconnectionDelay: 1000,
    })

    newSocket.on('connect', () => {
      console.log('✅ Connected to WebSocket server')
      setIsConnected(true)
    })

    newSocket.on('disconnect', (reason) => {
      console.log('❌ Disconnected from WebSocket server:', reason)
      setIsConnected(false)
    })

    newSocket.on('connect_error', (error) => {
      console.error('❌ WebSocket connection error:', error)
      setIsConnected(false)
    })

    // Listen for new sessions (when a call comes in) - REAL-TIME via WebSocket
    newSocket.on('session:new', (data: CallSession) => {
      console.log('📞 New session received via WebSocket:', data.call_sid)
      setSessions((prev) => {
        // Check if session already exists (prevent duplicates)
        const existing = prev.find((s) => s.call_sid === data.call_sid)
        if (!existing) {
          // Add new session at the top
          console.log('➕ Adding new session to list:', data.call_sid)
          return [data, ...prev]
        }
        console.log('⚠️ Session already exists, skipping duplicate:', data.call_sid)
        return prev
      })
    })

    // Listen for session updates - REAL-TIME via WebSocket
    newSocket.on('session:update', (data: CallSession) => {
      console.log('🔄 Session update received via WebSocket:', data.call_sid)
      setSessions((prev) => {
        const existing = prev.find((s) => s.call_sid === data.call_sid)
        if (existing) {
          // Update existing session
          return prev.map((s) => (s.call_sid === data.call_sid ? data : s))
        }
        // Don't add new sessions here - only session:new should do that
        // This prevents duplicates when refreshing
        console.log('⚠️ Session update for unknown session, ignoring:', data.call_sid)
        return prev
      })

      // Update selected session if it's the one being updated
      if (selectedSession?.call_sid === data.call_sid) {
        setSelectedSession(data)
      }
    })

    // Listen for new transcripts (real-time streaming via WebSocket)
    newSocket.on('transcript:message', (data: { call_sid: string; message: TranscriptMessage }) => {
      console.log('💬 Transcript message received via WebSocket:', data.call_sid, data.message.text?.substring(0, 50))
      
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

    // Fetch initial sessions ONLY on mount (not on every render)
    // WebSocket will handle real-time updates
    fetchSessions()

    return () => {
      console.log('Cleaning up WebSocket connection')
      newSocket.close()
    }
  }, []) // Empty dependency array - only run once on mount

  const fetchSessions = async () => {
    try {
      const response = await fetch(`${API_BASE}/api/sessions`)
      if (response.ok) {
        const data = await response.json()
        // Deduplicate sessions by call_sid before setting
        const uniqueSessions = (data.sessions || []).reduce((acc: CallSession[], session: CallSession) => {
          if (!acc.find(s => s.call_sid === session.call_sid)) {
            acc.push(session)
          }
          return acc
        }, [])
        console.log(`📋 Fetched ${uniqueSessions.length} unique sessions from API`)
        setSessions(uniqueSessions)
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

