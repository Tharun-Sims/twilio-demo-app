# Twilio Call Assistant - Complete Application Flow Documentation

## Table of Contents
1. [Application Architecture Overview](#application-architecture-overview)
2. [Frontend Flow](#frontend-flow)
3. [Backend Flow](#backend-flow)
4. [Session Creation Flow](#session-creation-flow)
5. [Real-time Updates Flow](#real-time-updates-flow)
6. [Code Issues and Fixes](#code-issues-and-fixes)

---

## Application Architecture Overview

### Components
- **Frontend**: React + TypeScript (Vite)
- **Backend**: FastAPI (Python)
- **Real-time**: Socket.IO for WebSocket connections
- **Media Stream**: Separate WebSocket server (port 8765) for Twilio media streams
- **Storage**: Redis for session persistence
- **STT**: Google Cloud Speech-to-Text or Whisper
- **AI**: AI Worker service for intent extraction and suggestions

---

## Frontend Flow

### 1. Application Entry Point
**File**: `src/App.tsx`
- Sets up React Router
- Routes:
  - `/` → `CallSessions` component
  - `/handle-calls` → `CallSessions` component

### 2. Call Sessions Page
**File**: `src/pages/CallSessions.tsx`

#### Initialization (useEffect)
1. **WebSocket Connection**:
   - Connects to Socket.IO server at `VITE_WS_URL` (default: `http://localhost:8000`)
   - Sets up event listeners:
     - `connect` / `disconnect` - Connection status
     - `session:new` - New call session created
     - `session:update` - Session updated
     - `transcript:message` - New transcript message
     - `suggestion:update` - New AI suggestion

2. **Initial Data Fetch**:
   - Calls `fetchSessions()` which makes GET request to `/api/sessions`
   - Updates `sessions` state with fetched data

#### Session Management Functions
- `fetchSessions()`: GET `/api/sessions` → Updates sessions state
- `handleSessionSelect()`: Emits `session:join` event to Socket.IO
- `handleMarkResolved()`: POST `/api/sessions/{callSid}/resolve`
- `handleRequestDeepAnswer()`: POST `/api/sessions/{callSid}/query`

### 3. Session List Component
**File**: `src/components/SessionList.tsx`
- Displays active and recent sessions
- Filters sessions by status (`active` vs others)
- Shows session preview, timestamp, and status

### 4. Transcript View Component
**File**: `src/components/TranscriptView.tsx`
- Displays selected session details
- Shows transcript messages in real-time
- Displays AI suggestions
- Provides query input for deep answers

---

## Backend Flow

### 1. Main Application
**File**: `backend/main.py`

#### Initialization
1. **Service Setup**:
   - Redis connection (with fallback if unavailable)
   - Socket.IO server initialization
   - Service instances:
     - `SessionManager(redis_client, sio)`
     - `CallOrchestrator(session_manager)`
     - `STTService()`
     - `AIWorker()`
     - `MediaStreamHandler(stt_service, ai_worker, session_manager)`

#### API Endpoints

##### GET `/health`
- Health check endpoint
- Returns: `{"status": "healthy"}`

##### GET `/api/sessions`
- **Handler**: `get_sessions()`
- **Flow**:
  1. Checks if Redis is available
  2. Calls `session_manager.get_all_sessions()`
  3. Returns list of all sessions
- **Response**: `{"sessions": [...], "error": null, "message": null}`

##### GET `/api/sessions/{call_sid}`
- **Handler**: `get_session(call_sid)`
- **Flow**:
  1. Calls `session_manager.get_session(call_sid)`
  2. Returns session data or 404

##### POST `/api/sessions/{call_sid}/resolve`
- **Handler**: `resolve_session(call_sid)`
- **Flow**:
  1. Calls `session_manager.update_session_status(call_sid, 'resolved')`
  2. Returns `{"status": "resolved"}`

##### POST `/api/sessions/{call_sid}/query`
- **Handler**: `query_session(call_sid, request)`
- **Flow**:
  1. Gets session from `session_manager.get_session(call_sid)`
  2. Calls `ai_worker.get_deep_answer(session, request.query)`
  3. Returns answer

#### Webhook Endpoints

##### POST `/webhook/call/incoming`
- **Handler**: `handle_incoming_call(request)`
- **Flow**:
  1. Receives form data from Twilio
  2. Extracts: `CallSid`, `From`, `To`, `CallStatus`
  3. **Calls**: `call_orchestrator.handle_incoming_call(call_sid, from_number, to_number)`
  4. **Calls**: `call_orchestrator.generate_twiml_for_call(call_sid, from_number)`
  5. Returns TwiML XML response
- **File Path**: `backend/main.py` → `backend/services/call_orchestrator.py`

##### POST `/webhook/call/status`
- **Handler**: `handle_call_status(request)`
- **Flow**:
  1. Receives call status update
  2. If status is `completed`, `failed`, `busy`, or `no-answer`:
     - Calls `session_manager.end_session(call_sid)`
- **File Path**: `backend/main.py` → `backend/services/session_manager.py`

##### POST `/webhook/conference/event`
- **Handler**: `handle_conference_event(request)`
- **Flow**:
  1. Receives conference event data
  2. Calls `session_manager.update_session_metadata(call_sid, {...})`
- **File Path**: `backend/main.py` → `backend/services/session_manager.py`

#### Socket.IO Events

##### `connect`
- Logs connection
- Emits `connected` event to client

##### `disconnect`
- Logs disconnection

##### `session:join`
- **Handler**: `session_join(sid, data)`
- **Flow**: Enters Socket.IO room for `call_sid`

##### `session:leave`
- **Handler**: `session_leave(sid, data)`
- **Flow**: Leaves Socket.IO room for `call_sid`

---

## Session Creation Flow

### Step-by-Step Process

1. **Twilio Call Arrives**
   - Twilio sends POST to `/webhook/call/incoming`
   - **File**: `backend/main.py` line 232-295

2. **Webhook Handler**
   - Extracts `CallSid`, `From`, `To` from form data
   - **File**: `backend/main.py` line 244-253

3. **Call Orchestrator**
   - **File**: `backend/services/call_orchestrator.py`
   - **Method**: `handle_incoming_call(call_sid, from_number, to_number)` (line 29-37)
   - **Calls**: `session_manager.create_session(...)`

4. **Session Manager - Create Session**
   - **File**: `backend/services/session_manager.py`
   - **Method**: `create_session(call_sid, from_number, to_number, agent_id)` (line 21-78)
   - **Flow**:
     a. Creates session dictionary with:
        - `call_sid`, `from_number`, `to_number`, `agent_id`
        - `status: 'active'`
        - `started_at: datetime.utcnow().isoformat()`
        - `ended_at: None`
        - `transcript: []`
        - `ai_suggestions: []`
        - `metadata: {}`
     
     b. **Stores in Redis**:
        - Key: `session:{call_sid}`
        - TTL: 7 days (86400 * 7 seconds)
        - Value: JSON stringified session
     
     c. **Adds to sorted set**:
        - Key: `sessions:all`
        - Score: `datetime.utcnow().timestamp()`
        - Member: `call_sid`
     
     d. **Broadcasts via Socket.IO**:
        - Emits `session:new` to all clients
        - Emits `session:update` to session room

5. **TwiML Generation**
   - **File**: `backend/services/call_orchestrator.py`
   - **Method**: `generate_twiml_for_call(call_sid, customer_number)` (line 39-93)
   - **Flow**:
     a. Creates `VoiceResponse()`
     b. Creates conference: `call-{call_sid}`
     c. Sets up media stream:
        - URL: `MEDIA_STREAM_WS_URL` (from env)
        - Track: `inbound_track` (customer audio only)
     d. Returns TwiML XML

6. **Response to Twilio**
   - Returns TwiML XML
   - Twilio processes TwiML and connects to media stream

---

## Real-time Updates Flow

### Transcript Updates

1. **Media Stream Connection**
   - Twilio connects to WebSocket server (port 8765)
   - **File**: `backend/media_stream_server.py`
   - **Handler**: `media_handler.handle_media_stream()`
   - **File**: `backend/services/media_stream_handler.py` line 24-79

2. **Media Stream Events**
   - `connected`: Acknowledgment
   - `start`: Initializes STT stream
     - **Calls**: `stt_service.start_stream(call_sid, callback)`
   - `media`: Audio payload received
     - Decodes base64 audio
     - **Calls**: `stt_service.process_audio(call_sid, audio_data)`
   - `stop`: Stops STT stream

3. **STT Processing**
   - **File**: `backend/services/stt_service.py`
   - **Method**: `process_audio(call_sid, audio_data)` (line 173-193)
   - Processes audio chunks (Google Speech, Whisper, or Mock)
   - When transcript ready, calls callback: `_on_transcript()`

4. **Transcript Callback**
   - **File**: `backend/services/media_stream_handler.py`
   - **Method**: `_on_transcript(call_sid, transcript_data)` (line 81-97)
   - **Flow**:
     a. Calls `session_manager.add_transcript_message(call_sid, message)`
     b. If transcript is final, processes with AI worker

5. **Session Manager - Add Transcript**
   - **File**: `backend/services/session_manager.py`
   - **Method**: `add_transcript_message(call_sid, message)` (line 154-199)
   - **Flow**:
     a. Gets session from Redis
     b. Updates transcript array (updates existing or appends new)
     c. Saves updated session to Redis
     d. **Broadcasts**: Emits `transcript:message` via Socket.IO

6. **AI Processing** (if final transcript)
   - **File**: `backend/services/media_stream_handler.py`
   - **Method**: `_process_with_ai(call_sid, transcript_data)` (line 99-117)
   - **Flow**:
     a. Gets session
     b. Calls `ai_worker.process_transcript(session, text)`
     c. For each suggestion, calls `session_manager.add_ai_suggestion(call_sid, suggestion)`

7. **AI Suggestions**
   - **File**: `backend/services/ai_worker.py`
   - **Method**: `process_transcript(session, transcript_text)` (line 20-79)
   - Extracts: intents, entities, KB hits, generates answers
   - Returns list of suggestions

8. **Session Manager - Add AI Suggestion**
   - **File**: `backend/services/session_manager.py`
   - **Method**: `add_ai_suggestion(call_sid, suggestion)` (line 201-228)
   - **Flow**:
     a. Gets session
     b. Appends suggestion to `ai_suggestions` array
     c. Saves to Redis
     d. **Broadcasts**: Emits `suggestion:update` via Socket.IO

9. **Frontend Receives Updates**
   - Socket.IO events received in `CallSessions.tsx`
   - Updates local state
   - UI re-renders with new data

---

## Code Issues and Fixes

### 🔴 CRITICAL ISSUE #1: Sessions Not Loading

**Problem**: Sessions appear in Twilio console but not in the frontend.

**Root Cause Analysis**:
1. **`get_all_sessions()` relies on sorted set**:
   - **File**: `backend/services/session_manager.py` line 235-256
   - Method retrieves `call_sid` list from sorted set `sessions:all`
   - If sorted set is empty or corrupted, no sessions are returned
   - **No fallback** to scan all `session:*` keys

2. **Potential Redis Issues**:
   - If Redis connection fails during session creation, session is created in memory but not persisted
   - If sorted set is not properly maintained, sessions won't be retrieved

3. **Missing Error Handling**:
   - If `get_session()` returns `None` for a `call_sid` in the sorted set, it's silently skipped
   - No logging when sessions are missing

**Fix Required**:
```python
def get_all_sessions(self, limit: int = 100) -> List[Dict]:
    """Get all sessions, sorted by most recent"""
    if not self.redis:
        return []
    
    try:
        sessions = []
        
        # Method 1: Try sorted set (preferred for performance)
        try:
            session_ids = self.redis.zrevrange(
                self.sessions_list_key,
                0,
                limit - 1
            )
            
            for call_sid in session_ids:
                session = self.get_session(call_sid)
                if session:
                    sessions.append(session)
        except Exception as e:
            logger.warning(f"Error reading from sorted set: {e}")
        
        # Method 2: Fallback - scan all session keys if sorted set is empty
        if not sessions:
            logger.info("Sorted set empty, scanning all session keys...")
            pattern = f"{self.session_prefix}*"
            for key in self.redis.scan_iter(match=pattern, count=100):
                call_sid = key.replace(self.session_prefix, '')
                session = self.get_session(call_sid)
                if session:
                    sessions.append(session)
                    # Rebuild sorted set
                    try:
                        started_at = session.get('started_at')
                        if started_at:
                            from datetime import datetime
                            timestamp = datetime.fromisoformat(started_at.replace('Z', '+00:00')).timestamp()
                            self.redis.zadd(self.sessions_list_key, {call_sid: timestamp})
                    except Exception as e:
                        logger.warning(f"Error rebuilding sorted set: {e}")
        
        # Sort by started_at (most recent first)
        sessions.sort(key=lambda x: x.get('started_at', ''), reverse=True)
        return sessions[:limit]
        
    except Exception as e:
        logger.error(f"Error getting all sessions from Redis: {e}")
        raise
```

### 🔴 CRITICAL ISSUE #2: Media Stream Server Cannot Broadcast Updates

**Problem**: `media_stream_server.py` creates `SessionManager` with `socketio=None`

**File**: `backend/media_stream_server.py` line 46
```python
session_manager = SessionManager(redis_client, None)  # ❌ socketio is None
```

**Impact**:
- Transcript messages are saved to Redis but NOT broadcasted to frontend
- AI suggestions are saved but NOT broadcasted
- Frontend only receives updates if it refreshes and fetches from API

**Fix Required**:
- Option 1: Use a shared message queue (Redis Pub/Sub) between servers
- Option 2: Connect media stream server to main Socket.IO server
- Option 3: Make media stream server emit directly to Socket.IO server via HTTP/WebSocket

### 🟡 ISSUE #3: Async Event Loop Handling

**Problem**: Multiple places use `asyncio.get_event_loop()` which can fail

**Files**:
- `backend/services/session_manager.py` lines 60-73, 121-132, 193-197, 216-226

**Issue**: 
- `asyncio.get_event_loop()` is deprecated in Python 3.10+
- Can raise `RuntimeError` if no event loop exists
- Mixing sync and async code can cause issues

**Fix Required**: Use proper async context or background tasks

### 🟡 ISSUE #4: Missing Error Handling in Session Retrieval

**Problem**: `get_session()` returns `None` silently

**File**: `backend/services/session_manager.py` line 80-95

**Issue**: If Redis key exists but JSON is corrupted, error is logged but `None` is returned

**Fix Required**: Add better error handling and validation

### 🟡 ISSUE #5: Session Status Updates Not Broadcasted

**Problem**: When call status changes to `completed`, session is ended but update may not be broadcasted

**File**: `backend/main.py` line 298-314

**Issue**: `end_session()` calls `update_session_status()` which should broadcast, but if Socket.IO is not connected, update is lost

### 🟡 ISSUE #6: No Session Cleanup on Startup

**Problem**: Old sessions in Redis may cause issues

**Fix**: Add cleanup job to remove expired sessions

### 🟡 ISSUE #7: Frontend Dependency on WebSocket

**Problem**: If WebSocket disconnects, frontend won't receive updates

**File**: `src/pages/CallSessions.tsx`

**Issue**: No polling fallback if WebSocket is unavailable

**Fix**: Add polling mechanism as fallback

---

## File Reference Map

### Frontend Files
- `src/App.tsx` - Main app router
- `src/pages/CallSessions.tsx` - Main page component
- `src/components/SessionList.tsx` - Session list UI
- `src/components/TranscriptView.tsx` - Transcript display UI
- `src/types/index.ts` - TypeScript type definitions

### Backend Files
- `backend/main.py` - FastAPI app, routes, webhooks
- `backend/services/session_manager.py` - Session CRUD, Redis operations
- `backend/services/call_orchestrator.py` - Twilio call handling, TwiML generation
- `backend/services/media_stream_handler.py` - Media stream WebSocket handler
- `backend/services/stt_service.py` - Speech-to-text processing
- `backend/services/ai_worker.py` - AI processing, intent extraction
- `backend/media_stream_server.py` - Separate WebSocket server for media streams

### Key Routes
- `GET /api/sessions` → `main.py:get_sessions()` → `session_manager.get_all_sessions()`
- `POST /webhook/call/incoming` → `main.py:handle_incoming_call()` → `call_orchestrator.handle_incoming_call()` → `session_manager.create_session()`
- `POST /webhook/call/status` → `main.py:handle_call_status()` → `session_manager.end_session()`

### Key Redis Keys
- `session:{call_sid}` - Individual session data (JSON)
- `sessions:all` - Sorted set of all session IDs (by timestamp)

---

## Debugging Checklist

If sessions are not loading:

1. ✅ Check Redis connection: `redis_client.ping()`
2. ✅ Check if sessions exist in Redis: `redis.keys("session:*")`
3. ✅ Check sorted set: `redis.zrange("sessions:all", 0, -1)`
4. ✅ Check logs for session creation: Look for "Created session: {call_sid}"
5. ✅ Check logs for `get_all_sessions()` errors
6. ✅ Verify WebSocket connection in frontend console
7. ✅ Check if `session:new` events are being emitted
8. ✅ Verify `MEDIA_STREAM_WS_URL` is correctly configured
9. ✅ Check if media stream server is running on port 8765
10. ✅ Verify Twilio webhook URL is correctly set

---

## Next Steps for Fixes

1. **Fix `get_all_sessions()`** - Add fallback scanning
2. **Fix media stream server** - Add Socket.IO connection or message queue
3. **Improve error handling** - Add better logging and error messages
4. **Add session cleanup** - Remove expired sessions
5. **Add polling fallback** - Frontend polling if WebSocket fails
6. **Fix async handling** - Use proper async patterns

