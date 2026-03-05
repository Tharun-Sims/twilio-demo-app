"""
Main FastAPI application for Twilio Call Assistant
Handles webhooks, WebSocket connections, and API endpoints
"""
import os
import logging
import sys
from typing import List, Optional

# Handle imports for different environments
# In Docker: files are in /app/, so use direct imports
# On Render/Cloud: rootDir is backend/, so use direct imports
# Locally: files are in backend/, so need parent directory in path
if os.path.exists('/.dockerenv') or os.environ.get('DOCKER_CONTAINER') == 'true':
    # Running in Docker - imports are direct
    from services.call_orchestrator import CallOrchestrator
    from services.session_manager import SessionManager
    from services.media_stream_handler import MediaStreamHandler
    from services.stt_service import STTService
    from services.ai_worker import AIWorker
elif os.environ.get('RENDER') is not None or os.environ.get('RAILWAY_ENVIRONMENT') is not None:
    # Running on Render/Railway with rootDir=backend - imports are direct
    from services.call_orchestrator import CallOrchestrator
    from services.session_manager import SessionManager
    from services.media_stream_handler import MediaStreamHandler
    from services.stt_service import STTService
    from services.ai_worker import AIWorker
else:
    # Running locally - add parent directory to path
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, parent_dir)
    
    from backend.services.call_orchestrator import CallOrchestrator
    from backend.services.session_manager import SessionManager
    from backend.services.media_stream_handler import MediaStreamHandler
    from backend.services.stt_service import STTService
    from backend.services.ai_worker import AIWorker

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel
from dotenv import load_dotenv
import redis
import socketio

load_dotenv()

# Initialize FastAPI app
app = FastAPI(
    title="Twilio Call Assistant API",
    description="Real-time call transcription and AI assistant API",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Middleware to log all requests and handle ngrok browser warning
@app.middleware("http")
async def log_requests_and_bypass_ngrok(request: Request, call_next):
    """Log all incoming requests and handle ngrok browser warning"""
    # Log ALL requests to see what's reaching the server
    logger.info(f"=== INCOMING REQUEST ===")
    logger.info(f"Method: {request.method}, Path: {request.url.path}")
    logger.info(f"Client: {request.client.host if request.client else 'unknown'}")
    logger.info(f"User-Agent: {request.headers.get('user-agent', 'not set')}")
    logger.info(f"Headers: {dict(request.headers)}")
    if "/webhook" in str(request.url.path):
        logger.info(f"*** WEBHOOK REQUEST DETECTED ***")
    
    # Check if this is ngrok warning page (HTML response)
    response = await call_next(request)
    
    # Add header to response (though this won't help if ngrok blocks before reaching us)
    response.headers["ngrok-skip-browser-warning"] = "true"
    return response

# Initialize Socket.IO server
sio = socketio.AsyncServer(
    cors_allowed_origins="*",
    async_mode='asgi'
)
socketio_app = socketio.ASGIApp(sio, app)

# Initialize services
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Redis with connection testing
redis_host = os.getenv('REDIS_HOST', 'localhost')
redis_port = int(os.getenv('REDIS_PORT', 6379))

try:
    redis_client = redis.Redis(
        host=redis_host,
        port=redis_port,
        db=0,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5
    )
    # Test connection
    redis_client.ping()
    logger.info(f"Successfully connected to Redis at {redis_host}:{redis_port}")
except redis.ConnectionError as e:
    logger.error(f"Failed to connect to Redis at {redis_host}:{redis_port}")
    logger.error("Please make sure Redis is running. See SETUP.md for instructions.")
    logger.error(f"Error: {e}")
    redis_client = None
except Exception as e:
    logger.error(f"Unexpected error connecting to Redis: {e}")
    redis_client = None

if redis_client is None:
    logger.warning("Running without Redis - sessions will not persist. Install and start Redis for full functionality.")

session_manager = SessionManager(redis_client, sio)
call_orchestrator = CallOrchestrator(session_manager)
stt_service = STTService()
ai_worker = AIWorker()
media_stream_handler = MediaStreamHandler(stt_service, ai_worker, session_manager)

# Subscribe to Redis pub/sub for transcript messages from media stream server
if redis_client:
    import json
    import threading
    
    def listen_to_transcripts():
        """Listen to Redis pub/sub for transcript messages from media stream server"""
        pubsub = redis_client.pubsub()
        pubsub.subscribe('transcript:message')
        logger.info("Subscribed to Redis channel 'transcript:message' for transcript broadcasts")
        
        for message in pubsub.listen():
            if message['type'] == 'message':
                try:
                    transcript_event = json.loads(message['data'])
                    call_sid = transcript_event.get('call_sid')
                    msg = transcript_event.get('message')
                    
                    if call_sid and msg:
                        # Broadcast via Socket.IO
                        import asyncio
                        async def _broadcast():
                            await sio.emit('transcript:message', transcript_event)
                            await sio.emit('transcript:message', transcript_event, room=call_sid)
                            logger.debug(f"Broadcasted transcript from Redis for {call_sid}: {msg.get('text', '')[:50]}")
                        
                        # Run in event loop
                        try:
                            loop = asyncio.get_event_loop()
                            if loop.is_running():
                                asyncio.create_task(_broadcast())
                            else:
                                loop.run_until_complete(_broadcast())
                        except RuntimeError:
                            asyncio.run(_broadcast())
                except Exception as e:
                    logger.error(f"Error processing transcript message from Redis: {e}", exc_info=True)
    
    # Start Redis listener in background thread
    transcript_listener = threading.Thread(target=listen_to_transcripts, daemon=True)
    transcript_listener.start()
    logger.info("Started Redis pub/sub listener for transcript messages")

# Pydantic models for request/response
class QueryRequest(BaseModel):
    query: str

class QueryResponse(BaseModel):
    answer: str

class SessionResponse(BaseModel):
    call_sid: str
    from_number: str
    to_number: str
    agent_id: Optional[str] = None
    status: str
    started_at: str
    ended_at: Optional[str] = None
    transcript: List[dict] = []
    ai_suggestions: List[dict] = []
    metadata: dict = {}

class SessionsResponse(BaseModel):
    sessions: List[SessionResponse]
    error: Optional[str] = None
    message: Optional[str] = None

class StatusResponse(BaseModel):
    status: str

class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health():
    """Health check endpoint"""
    return {"status": "healthy"}


@app.get("/api/sessions", response_model=SessionsResponse, tags=["Sessions"])
async def get_sessions():
    """Get all call sessions"""
    try:
        if redis_client is None:
            return {
                "sessions": [],
                "error": "Redis is not running. Please start Redis to enable session management.",
                "message": "Install Redis and start it, then restart the server. See SETUP.md for instructions."
            }
        sessions = session_manager.get_all_sessions()
        return {"sessions": sessions}
    except redis.ConnectionError as e:
        logger.error(f"Redis connection error: {e}")
        raise HTTPException(
            status_code=503,
            detail={
                "sessions": [],
                "error": "Redis connection failed",
                "message": "Please make sure Redis is running on localhost:6379"
            }
        )
    except Exception as e:
        logger.error(f"Error fetching sessions: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/sessions/{call_sid}", response_model=SessionResponse, tags=["Sessions"])
async def get_session(call_sid: str):
    """Get a specific call session by call_sid"""
    try:
        session = session_manager.get_session(call_sid)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        return session
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/sessions/{call_sid}/resolve", response_model=StatusResponse, tags=["Sessions"])
async def resolve_session(call_sid: str):
    """Mark a session as resolved"""
    try:
        session_manager.update_session_status(call_sid, 'resolved')
        return {"status": "resolved"}
    except Exception as e:
        logger.error(f"Error resolving session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/sessions/{call_sid}/query", response_model=QueryResponse, tags=["Sessions"])
async def query_session(call_sid: str, request: QueryRequest):
    """Request deep answer for a session"""
    try:
        session = session_manager.get_session(call_sid)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        answer = ai_worker.get_deep_answer(session, request.query)
        return {"answer": answer}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error querying session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Twilio Webhooks
@app.post("/webhook/call/incoming", tags=["Webhooks"])
async def handle_incoming_call(request: Request):
    """
    Handle incoming call from Twilio
    Twilio sends POST requests with application/x-www-form-urlencoded content type
    
    IMPORTANT: This webhook must be configured in Twilio Console:
    - Go to Phone Numbers → Manage → Active Numbers
    - Click your Twilio number
    - Under "Voice & Fax", set "A CALL COMES IN" to: {BASE_URL}/webhook/call/incoming
    - HTTP Method: POST
    """
    try:
        logger.info(f"=== WEBHOOK ENDPOINT HIT: /webhook/call/incoming ===")
        logger.info(f"Content-Type: {request.headers.get('content-type', 'not set')}")
        logger.info(f"User-Agent: {request.headers.get('user-agent', 'not set')}")
        logger.info(f"Request URL: {request.url}")
        logger.info(f"Client IP: {request.client.host if request.client else 'unknown'}")
        
        # Twilio sends form data, not JSON
        form_data = await request.form()
        
        # Log all form data received
        form_dict = dict(form_data)
        logger.info(f"Form data received: {form_dict}")
        
        call_sid = form_data.get('CallSid')
        from_number = form_data.get('From')
        to_number = form_data.get('To')
        call_status = form_data.get('CallStatus', 'unknown')
        
        if not call_sid:
            logger.error("No CallSid in webhook request!")
            logger.error(f"Full form data: {form_dict}")
            logger.error("This might indicate the request is not from Twilio or webhook is misconfigured")
            # Return valid TwiML even if CallSid is missing (Twilio expects XML response)
            try:
                from twilio.twiml.voice_response import VoiceResponse
                response = VoiceResponse()
                response.say("Error processing call")
                return Response(content=str(response), media_type="application/xml")
            except ImportError:
                return Response(
                    content='<?xml version="1.0" encoding="UTF-8"?><Response><Say>Error processing call</Say></Response>',
                    media_type="application/xml"
                )
        
        logger.info(f"=== INCOMING CALL WEBHOOK ===")
        logger.info(f"CallSid: {call_sid}, From: {from_number}, To: {to_number}, Status: {call_status}")
        
        # Check if session already exists (prevent duplicate creation from webhook retries)
        existing_session = session_manager.get_session(call_sid)
        if existing_session:
            logger.info(f"⚠️ Session {call_sid} already exists, skipping creation (webhook retry)")
            # Still return TwiML for the call
            twiml = call_orchestrator.generate_twiml_for_call(call_sid, from_number)
            if not twiml:
                logger.error(f"Failed to generate TwiML for existing call {call_sid}")
                raise HTTPException(status_code=500, detail="Failed to generate TwiML")
            # Log the FULL TwiML XML being returned to Twilio
            logger.info(f"=== TWIML XML FOR EXISTING SESSION ===")
            logger.info(f"Full TwiML XML:\n{twiml}")
            logger.info(f"=== END OF TWIML XML ===")
            return Response(content=twiml, media_type="application/xml")
        
        # Create session (idempotent - won't create if exists)
        session = call_orchestrator.handle_incoming_call(
            call_sid=call_sid,
            from_number=from_number,
            to_number=to_number
        )
        
        if not session:
            logger.error(f"Failed to create session for call {call_sid}")
            raise HTTPException(status_code=500, detail="Failed to create session")
        
        logger.info(f"✅ Session created: {session.get('call_sid')}, Status: {session.get('status')}")
        logger.info(f"✅ Session should be broadcasted via WebSocket 'session:new' event")
        
        # Generate TwiML to create conference and media stream
        twiml = call_orchestrator.generate_twiml_for_call(call_sid, from_number)
        
        if not twiml:
            logger.error(f"Failed to generate TwiML for call {call_sid}")
            raise HTTPException(status_code=500, detail="Failed to generate TwiML")
        
        # Log the FULL TwiML XML that will be sent to Twilio
        logger.info(f"=== TWIML XML BEING SENT TO TWILIO ===")
        logger.info(f"TwiML length: {len(twiml)} characters")
        logger.info(f"Full TwiML XML:\n{twiml}")
        logger.info(f"=== END OF TWIML XML ===")
        
        # Return TwiML as HTTP response body
        # Twilio reads this response body to get instructions
        return Response(content=twiml, media_type="application/xml")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error handling incoming call: {e}", exc_info=True)
        # Return valid TwiML even on error (Twilio expects XML)
        try:
        from twilio.twiml.voice_response import VoiceResponse
        response = VoiceResponse()
        response.say("An error occurred processing your call")
        return Response(content=str(response), media_type="application/xml")
        except ImportError:
            return Response(
                content='<?xml version="1.0" encoding="UTF-8"?><Response><Say>An error occurred processing your call</Say></Response>',
                media_type="application/xml"
            )


@app.post("/webhook/call/status", response_model=StatusResponse, tags=["Webhooks"])
async def handle_call_status(request: Request):
    """Handle call status updates from Twilio"""
    try:
        form_data = await request.form()
        call_sid = form_data.get('CallSid')
        call_status = form_data.get('CallStatus')
        
        logger.info(f"Call status update: {call_sid} -> {call_status}")
        
        if call_status in ['completed', 'failed', 'busy', 'no-answer']:
            session_manager.end_session(call_sid)
        
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error handling call status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/webhook/conference/event", response_model=StatusResponse, tags=["Webhooks"])
async def handle_conference_event(request: Request):
    """Handle conference events from Twilio"""
    try:
        form_data = await request.form()
        call_sid = form_data.get('CallSid')
        conference_sid = form_data.get('ConferenceSid')
        status = form_data.get('Status')
        
        logger.info(f"Conference event: {call_sid} in {conference_sid} -> {status}")
        
        # Update session with conference info
        session_manager.update_session_metadata(call_sid, {
            'conference_sid': conference_sid,
            'conference_status': status
        })
        
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error handling conference event: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/webhook/call/continue", tags=["Webhooks"])
async def handle_call_continue(request: Request):
    """Keep call active for continuous transcription"""
    try:
        from twilio.twiml.voice_response import VoiceResponse
        form_data = await request.form()
        call_sid = form_data.get('callSid') or form_data.get('CallSid')
        
        response = VoiceResponse()
        # Keep gathering speech to continue transcription
        gather = response.gather(
            input='speech',
            timeout=30,
            action=f"{os.getenv('BASE_URL', '').rstrip('/')}/webhook/call/continue" if os.getenv('BASE_URL') else None,
            method='POST'
        )
        gather.say("Please continue speaking. Your call is being transcribed.", voice='alice')
        
        # If gather completes, say goodbye
        response.say("Thank you for your call. The transcription is available in your dashboard. Goodbye.", voice='alice')
        
        return Response(content=str(response), media_type="application/xml")
    except Exception as e:
        logger.error(f"Error in call continue: {e}", exc_info=True)
        from twilio.twiml.voice_response import VoiceResponse
        response = VoiceResponse()
        response.say("Thank you for calling. Goodbye.", voice='alice')
        return Response(content=str(response), media_type="application/xml")


@app.post("/webhook/gather", tags=["Webhooks"])
async def handle_gather(request: Request):
    """Handle speech input from Gather"""
    try:
        from twilio.twiml.voice_response import VoiceResponse
        form_data = await request.form()
        speech_result = form_data.get('SpeechResult', '')
        call_sid = form_data.get('CallSid')
        
        logger.info(f"Gather speech result for {call_sid}: {speech_result[:50]}")
        
        # Continue gathering to keep call active
        response = VoiceResponse()
        gather = response.gather(
            input='speech',
            timeout=30,
            action=f"{os.getenv('BASE_URL', '').rstrip('/')}/webhook/gather" if os.getenv('BASE_URL') else None,
            method='POST'
        )
        gather.say("Please continue speaking.", voice='alice')
        
        response.say("Thank you for your call. Goodbye.", voice='alice')
        
        return Response(content=str(response), media_type="application/xml")
    except Exception as e:
        logger.error(f"Error in gather handler: {e}", exc_info=True)
        from twilio.twiml.voice_response import VoiceResponse
        response = VoiceResponse()
        response.say("Thank you for calling. Goodbye.", voice='alice')
        return Response(content=str(response), media_type="application/xml")


# Socket.IO event handlers
@sio.event
async def connect(sid, environ):
    """Handle Socket.IO connection"""
    try:
        client_ip = environ.get('REMOTE_ADDR', 'unknown')
        logger.info(f"✅ WebSocket client connected: {sid} from {client_ip}")
        await sio.emit('connected', {'message': 'Connected to server'}, room=sid)
        logger.info(f"✅ Sent 'connected' event to client {sid}")
    except Exception as e:
        logger.error(f"Error in connect handler: {e}", exc_info=True)


@sio.event
async def disconnect(sid):
    """Handle Socket.IO disconnection"""
    logger.info(f"Client disconnected: {sid}")


@sio.on('session:join')
async def session_join(sid, data):
    """Join a session room for real-time updates"""
    call_sid = data.get('call_sid')
    if call_sid:
        await sio.enter_room(sid, call_sid)
        logger.info(f"Client {sid} joined session {call_sid}")


@sio.on('session:leave')
async def session_leave(sid, data):
    """Leave a session room"""
    call_sid = data.get('call_sid')
    if call_sid:
        await sio.leave_room(sid, call_sid)
        logger.info(f"Client {sid} left session {call_sid}")


# Media Stream WebSocket endpoint for Twilio Media Streams
# This integrates the media stream handler into the main FastAPI app
# CRITICAL: This must be accessible at wss://BASE_URL/ws/media-stream
@app.websocket("/ws/media-stream")
async def media_stream_websocket(websocket: WebSocket):
    """
    WebSocket endpoint for Twilio Media Streams
    Twilio connects here to stream audio for real-time transcription
    
    This is the CRITICAL endpoint that receives audio from Twilio calls.
    Without this working, transcription will not work.
    """
    await websocket.accept()
    logger.info("✅ Media stream WebSocket connection accepted from Twilio")
    
    call_sid = None
    stream_sid = None
    
    try:
        while True:
            # Receive message from Twilio
            message = await websocket.receive_text()
            
            try:
                import json
                import base64
                data = json.loads(message)
                event_type = data.get('event')
                
                if event_type == 'connected':
                    logger.info(f"✅ Media stream 'connected' event received: {data}")
                    # Send acknowledgment back to Twilio
                    await websocket.send_text(json.dumps({'event': 'connected'}))
                
                elif event_type == 'start':
                    call_sid = data.get('start', {}).get('callSid')
                    stream_sid = data.get('start', {}).get('streamSid')
                    logger.info(f"✅ Media stream 'start' event: call_sid={call_sid}, stream_sid={stream_sid}")
                    
                    if call_sid:
                        # Initialize STT stream with callback
                        media_stream_handler.stt_service.start_stream(call_sid, media_stream_handler._on_transcript)
                        logger.info(f"✅ STT stream initialized for {call_sid}")
                    else:
                        logger.error(f"❌ No call_sid in start event: {data}")
                
                elif event_type == 'media':
                    # Process audio payload - THIS IS WHERE TRANSCRIPTION HAPPENS
                    payload = data.get('media', {}).get('payload')
                    if payload and call_sid:
                        # Decode base64 audio (Twilio sends μ-law encoded audio)
                        audio_data = base64.b64decode(payload)
                        # Send to STT service for transcription
                        media_stream_handler.stt_service.process_audio(call_sid, audio_data)
                    elif not call_sid:
                        logger.warning(f"⚠️ Received media event but no call_sid set yet")
                    elif not payload:
                        logger.warning(f"⚠️ Received media event but no payload for {call_sid}")
                
                elif event_type == 'stop':
                    logger.info(f"✅ Media stream 'stop' event: call_sid={call_sid}")
                    if call_sid:
                        media_stream_handler.stt_service.stop_stream(call_sid)
            
            except json.JSONDecodeError as e:
                logger.warning(f"Invalid JSON in media stream: {message[:100]}... Error: {e}")
            except Exception as e:
                logger.error(f"Error processing media stream message: {e}", exc_info=True)
    
    except WebSocketDisconnect:
        logger.info(f"Media stream WebSocket disconnected: call_sid={call_sid}")
    except Exception as e:
        logger.error(f"Error in media stream WebSocket: {e}", exc_info=True)
    finally:
        if call_sid:
            logger.info(f"Cleaning up STT stream for {call_sid}")
            media_stream_handler.stt_service.stop_stream(call_sid)


if __name__ == '__main__':
    import uvicorn
    port = int(os.getenv('PORT', 8000))
    # Disable reload in production
    reload = os.getenv('ENVIRONMENT', 'development') == 'development'
    uvicorn.run(
        "main:socketio_app",
        host='0.0.0.0',
        port=port,
        reload=reload,
        log_level="info"
    )
