"""
Session Manager Service
Manages call sessions in Redis and broadcasts updates via WebSocket
"""
import json
import logging
from datetime import datetime
from typing import Optional, Dict, List
import redis

logger = logging.getLogger(__name__)


class SessionManager:
    def __init__(self, redis_client: redis.Redis, socketio):
        self.redis = redis_client
        self.socketio = socketio
        self.session_prefix = 'session:'
        self.sessions_list_key = 'sessions:all'
    
    def create_session(self, call_sid: str, from_number: str, to_number: str, agent_id: Optional[str] = None) -> Dict:
        """Create a new call session"""
        session = {
            'call_sid': call_sid,
            'from_number': from_number,
            'to_number': to_number,
            'agent_id': agent_id,
            'status': 'active',
            'started_at': datetime.utcnow().isoformat(),
            'ended_at': None,
            'transcript': [],
            'ai_suggestions': [],
            'metadata': {}
        }
        
        # Store in Redis (if available)
        if self.redis:
            try:
                session_key = f"{self.session_prefix}{call_sid}"
                self.redis.setex(
                    session_key,
                    86400 * 7,  # 7 days TTL
                    json.dumps(session)
                )
                
                # Add to sessions list
                self.redis.zadd(
                    self.sessions_list_key,
                    {call_sid: datetime.utcnow().timestamp()}
                )
            except Exception as e:
                logger.error(f"Error storing session in Redis: {e}")
        else:
            logger.warning("Redis not available - session will not persist")
        
        # Broadcast session creation (async)
        if self.socketio:
            try:
                # Use asyncio to handle async emit
                import asyncio
                
                async def _emit_session():
                    # Emit to all clients (new session)
                    await self.socketio.emit('session:new', session)
                    # Also emit update to session room
                    await self.socketio.emit('session:update', session, room=call_sid)
                    logger.info(f"Broadcasted new session: {call_sid}")
                
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.create_task(_emit_session())
                else:
                    asyncio.run(_emit_session())
            except Exception as e:
                logger.error(f"Failed to broadcast session: {e}", exc_info=True)
        
        logger.info(f"Created session: {call_sid}")
        return session
    
    def get_session(self, call_sid: str) -> Optional[Dict]:
        """Get a session by call_sid"""
        if not self.redis:
            logger.debug(f"Redis not available - cannot get session {call_sid}")
            return None
        
        try:
            session_key = f"{self.session_prefix}{call_sid}"
            session_data = self.redis.get(session_key)
            
            if not session_data:
                logger.debug(f"Session {call_sid} not found in Redis")
                return None
            
            try:
                session = json.loads(session_data)
                logger.debug(f"Retrieved session {call_sid} from Redis")
                return session
            except json.JSONDecodeError as e:
                logger.error(f"Error parsing JSON for session {call_sid}: {e}")
                logger.error(f"Corrupted session data: {session_data[:200]}...")
                return None
        except redis.RedisError as e:
            logger.error(f"Redis error getting session {call_sid}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error getting session {call_sid}: {e}", exc_info=True)
            return None
    
    def update_session(self, call_sid: str, updates: Dict):
        """Update session with new data"""
        session = self.get_session(call_sid)
        if not session:
            logger.warning(f"Session not found: {call_sid}")
            return
        
        session.update(updates)
        
        # Store updated session (if Redis available)
        if self.redis:
            try:
                session_key = f"{self.session_prefix}{call_sid}"
                self.redis.setex(
                    session_key,
                    86400 * 7,
                    json.dumps(session)
                )
            except Exception as e:
                logger.warning(f"Failed to update session in Redis: {e}")
        
        # Broadcast update (async)
        if self.socketio:
            try:
                import asyncio
                
                async def _emit_update():
                    await self.socketio.emit('session:update', session, room=call_sid)
                    # Also emit to all clients
                    await self.socketio.emit('session:update', session)
                
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.create_task(_emit_update())
                else:
                    asyncio.run(_emit_update())
            except Exception as e:
                logger.error(f"Failed to broadcast session update: {e}", exc_info=True)
        logger.debug(f"Updated session: {call_sid}")
    
    def update_session_status(self, call_sid: str, status: str):
        """Update session status"""
        self.update_session(call_sid, {
            'status': status,
            'ended_at': datetime.utcnow().isoformat() if status != 'active' else None
        })
    
    def update_session_metadata(self, call_sid: str, metadata: Dict):
        """Update session metadata"""
        session = self.get_session(call_sid)
        if not session:
            return
        
        current_metadata = session.get('metadata', {})
        current_metadata.update(metadata)
        self.update_session(call_sid, {'metadata': current_metadata})
    
    def add_transcript_message(self, call_sid: str, message: Dict):
        """Add a transcript message to the session"""
        session = self.get_session(call_sid)
        if not session:
            logger.warning(f"Session not found for transcript: {call_sid}")
            return
        
        transcript = session.get('transcript', [])
        
        # Check if message already exists (for partial updates)
        existing_idx = None
        for idx, msg in enumerate(transcript):
            if msg.get('id') == message.get('id'):
                existing_idx = idx
                break
        
        if existing_idx is not None:
            transcript[existing_idx] = message
        else:
            transcript.append(message)
        
        self.update_session(call_sid, {'transcript': transcript})
        
        # Broadcast transcript message (async) - emit to all clients, not just room
        if self.socketio:
            try:
                import asyncio
                
                async def _emit_transcript():
                    transcript_event = {
                        'call_sid': call_sid,
                        'message': message
                    }
                    # Emit to all clients so they see transcripts even if session not selected
                    await self.socketio.emit('transcript:message', transcript_event)
                    # Also emit to session room for specific updates
                    await self.socketio.emit('transcript:message', transcript_event, room=call_sid)
                    logger.debug(f"Broadcasted transcript message for {call_sid}: {message.get('text', '')[:50]}")
                
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.create_task(_emit_transcript())
                else:
                    asyncio.run(_emit_transcript())
            except Exception as e:
                logger.error(f"Failed to broadcast transcript message: {e}", exc_info=True)
    
    def add_ai_suggestion(self, call_sid: str, suggestion: Dict):
        """Add an AI suggestion to the session"""
        session = self.get_session(call_sid)
        if not session:
            return
        
        suggestions = session.get('ai_suggestions', [])
        suggestions.append(suggestion)
        
        self.update_session(call_sid, {'ai_suggestions': suggestions})
        
        # Broadcast suggestion (async)
        if self.socketio:
            try:
                import asyncio
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.create_task(self.socketio.emit('suggestion:update', {
                        'call_sid': call_sid,
                        'suggestion': suggestion
                    }, room=call_sid))
                else:
                    loop.run_until_complete(self.socketio.emit('suggestion:update', {
                        'call_sid': call_sid,
                        'suggestion': suggestion
                    }, room=call_sid))
            except Exception as e:
                logger.warning(f"Failed to broadcast suggestion: {e}")
    
    def end_session(self, call_sid: str):
        """End a session"""
        self.update_session_status(call_sid, 'completed')
        logger.info(f"Ended session: {call_sid}")
    
    def get_all_sessions(self, limit: int = 100) -> List[Dict]:
        """Get all sessions, sorted by most recent"""
        if not self.redis:
            logger.warning("Redis not available - cannot retrieve sessions")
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
                
                logger.debug(f"Found {len(session_ids)} session IDs in sorted set")
                
                for call_sid in session_ids:
                    session = self.get_session(call_sid)
                    if session:
                        sessions.append(session)
                    else:
                        logger.warning(f"Session {call_sid} found in sorted set but not in Redis - removing from sorted set")
                        # Remove from sorted set if session doesn't exist
                        try:
                            self.redis.zrem(self.sessions_list_key, call_sid)
                        except Exception as e:
                            logger.warning(f"Error removing {call_sid} from sorted set: {e}")
            except Exception as e:
                logger.warning(f"Error reading from sorted set: {e}")
            
            # Method 2: Fallback - scan all session keys if sorted set is empty or too few results
            if len(sessions) < limit:
                logger.info(f"Sorted set returned {len(sessions)} sessions, scanning all session keys as fallback...")
                try:
                    pattern = f"{self.session_prefix}*"
                    scanned_count = 0
                    for key in self.redis.scan_iter(match=pattern, count=100):
                        scanned_count += 1
                        call_sid = key.replace(self.session_prefix, '')
                        
                        # Skip if already in sessions
                        if any(s.get('call_sid') == call_sid for s in sessions):
                            continue
                        
                        session = self.get_session(call_sid)
                        if session:
                            sessions.append(session)
                            # Rebuild sorted set entry if missing
                            try:
                                started_at = session.get('started_at')
                                if started_at:
                                    from datetime import datetime
                                    # Handle ISO format with or without timezone
                                    try:
                                        if started_at.endswith('Z'):
                                            started_at = started_at[:-1] + '+00:00'
                                        timestamp = datetime.fromisoformat(started_at).timestamp()
                                        # Check if already in sorted set
                                        if not self.redis.zscore(self.sessions_list_key, call_sid):
                                            self.redis.zadd(self.sessions_list_key, {call_sid: timestamp})
                                    except (ValueError, AttributeError) as e:
                                        logger.warning(f"Error parsing timestamp for {call_sid}: {e}")
                            except Exception as e:
                                logger.warning(f"Error rebuilding sorted set entry for {call_sid}: {e}")
                    
                    logger.info(f"Scanned {scanned_count} session keys, found {len(sessions)} total sessions")
                except Exception as e:
                    logger.error(f"Error scanning session keys: {e}")
            
            # Sort by started_at (most recent first)
            sessions.sort(key=lambda x: x.get('started_at', ''), reverse=True)
            
            # Limit results
            result = sessions[:limit]
            logger.info(f"Returning {len(result)} sessions (limit: {limit})")
            return result
            
        except Exception as e:
            logger.error(f"Error getting all sessions from Redis: {e}", exc_info=True)
            raise

