export interface TranscriptMessage {
  id: string
  text: string
  timestamp: string
  speaker: 'customer' | 'agent'
  is_final: boolean
  confidence?: number
}

export interface AISuggestion {
  id: string
  type: 'intent' | 'entity' | 'kb_hit' | 'answer'
  content: string
  confidence: number
  metadata?: Record<string, any>
  timestamp: string
}

export interface CallSession {
  call_sid: string
  from_number: string
  to_number: string
  agent_id?: string
  status: 'active' | 'completed' | 'resolved' | 'flagged'
  started_at: string
  ended_at?: string
  transcript: TranscriptMessage[]
  ai_suggestions: AISuggestion[]
  metadata?: Record<string, any>
}

