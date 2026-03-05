"""
Media Stream Handler
Handles WebSocket connections from Twilio Media Streams
Processes audio frames and forwards to STT service
"""
import json
import logging
import base64
import asyncio
from typing import Optional, Dict
import websockets
from websockets.server import WebSocketServerProtocol

logger = logging.getLogger(__name__)


class MediaStreamHandler:
    def __init__(self, stt_service, ai_worker, session_manager):
        self.stt_service = stt_service
        self.ai_worker = ai_worker
        self.session_manager = session_manager
        self.active_streams: Dict[str, WebSocketServerProtocol] = {}
    
    async def handle_media_stream(self, websocket: WebSocketServerProtocol, path: str):
        """Handle incoming media stream WebSocket connection from Twilio"""
        call_sid = None
        stream_sid = None
        
        try:
            async for message in websocket:
                try:
                    data = json.loads(message)
                    event_type = data.get('event')
                    
                    if event_type == 'connected':
                        logger.info(f"✅ Media stream connected: {data}")
                        # Send acknowledgment
                        await websocket.send(json.dumps({'event': 'connected'}))
                    
                    elif event_type == 'start':
                        call_sid = data.get('start', {}).get('callSid')
                        stream_sid = data.get('start', {}).get('streamSid')
                        logger.info(f"✅ Media stream started: call_sid={call_sid}, stream_sid={stream_sid}")
                        
                        if call_sid:
                            self.active_streams[call_sid] = websocket
                            # Initialize STT stream
                            self.stt_service.start_stream(call_sid, self._on_transcript)
                            logger.info(f"✅ STT stream initialized for {call_sid}")
                        else:
                            logger.error(f"❌ No call_sid in start event: {data}")
                    
                    elif event_type == 'media':
                        # Process audio payload
                        payload = data.get('media', {}).get('payload')
                        if payload and call_sid:
                            # Decode base64 audio
                            audio_data = base64.b64decode(payload)
                            # Send to STT service
                            self.stt_service.process_audio(call_sid, audio_data)
                        elif not call_sid:
                            logger.warning(f"⚠️ Received media event but no call_sid set yet")
                        elif not payload:
                            logger.warning(f"⚠️ Received media event but no payload for {call_sid}")
                    
                    elif event_type == 'stop':
                        logger.info(f"Media stream stopped: call_sid={call_sid}")
                        if call_sid:
                            self.stt_service.stop_stream(call_sid)
                            if call_sid in self.active_streams:
                                del self.active_streams[call_sid]
                    
                except json.JSONDecodeError:
                    logger.warning(f"Invalid JSON in media stream: {message}")
                except Exception as e:
                    logger.error(f"Error processing media stream message: {e}")
        
        except websockets.exceptions.ConnectionClosed:
            logger.info(f"Media stream connection closed: call_sid={call_sid}")
        except Exception as e:
            logger.error(f"Error in media stream handler: {e}")
        finally:
            if call_sid:
                self.stt_service.stop_stream(call_sid)
                if call_sid in self.active_streams:
                    del self.active_streams[call_sid]
    
    def _on_transcript(self, call_sid: str, transcript_data: dict):
        """Callback when STT service produces transcript"""
        # Add transcript to session
        self.session_manager.add_transcript_message(call_sid, transcript_data)
        
        # If transcript is final, process with AI worker
        if transcript_data.get('is_final'):
            # Schedule async task (this will work if we're in an async context)
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(self._process_with_ai(call_sid, transcript_data))
                else:
                    asyncio.run(self._process_with_ai(call_sid, transcript_data))
            except RuntimeError:
                # No event loop, create one
                asyncio.run(self._process_with_ai(call_sid, transcript_data))
    
    async def _process_with_ai(self, call_sid: str, transcript_data: dict):
        """Process final transcript with AI worker"""
        try:
            session = self.session_manager.get_session(call_sid)
            if not session:
                return
            
            # Get AI suggestions
            suggestions = await self.ai_worker.process_transcript(
                session,
                transcript_data['text']
            )
            
            # Add suggestions to session
            for suggestion in suggestions:
                self.session_manager.add_ai_suggestion(call_sid, suggestion)
        
        except Exception as e:
            logger.error(f"Error processing with AI: {e}")

