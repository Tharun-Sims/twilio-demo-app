"""
Separate WebSocket server for Twilio Media Streams
This runs alongside the main FastAPI app to handle media stream connections
"""
import asyncio
import logging
import os
import sys

# Handle imports for different environments
# In Docker: files are in /app/, so use direct imports
# On Render/Cloud: rootDir is backend/, so use direct imports
# Locally: files are in backend/, so need parent directory in path
if os.path.exists('/.dockerenv') or os.environ.get('DOCKER_CONTAINER') == 'true':
    # Running in Docker - imports are direct
    from services.media_stream_handler import MediaStreamHandler
    from services.stt_service import STTService
    from services.ai_worker import AIWorker
    from services.session_manager import SessionManager
elif os.environ.get('RENDER') is not None or os.environ.get('RAILWAY_ENVIRONMENT') is not None:
    # Running on Render/Railway with rootDir=backend - imports are direct
    from services.media_stream_handler import MediaStreamHandler
    from services.stt_service import STTService
    from services.ai_worker import AIWorker
    from services.session_manager import SessionManager
else:
    # Running locally - add parent directory to path
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, parent_dir)
    
    from backend.services.media_stream_handler import MediaStreamHandler
    from backend.services.stt_service import STTService
    from backend.services.ai_worker import AIWorker
    from backend.services.session_manager import SessionManager

from dotenv import load_dotenv
import websockets
import redis

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize services
redis_client = redis.Redis(
    host=os.getenv('REDIS_HOST', 'localhost'),
    port=int(os.getenv('REDIS_PORT', 6379)),
    db=0,
    decode_responses=True
)

# Note: socketio is None here since this is a separate server
# In production, you might want to use a shared message queue
session_manager = SessionManager(redis_client, None)
stt_service = STTService()
ai_worker = AIWorker()
media_handler = MediaStreamHandler(stt_service, ai_worker, session_manager)


async def main():
    """Start the media stream WebSocket server"""
    # Render sets PORT automatically - use it if available, otherwise use MEDIA_STREAM_PORT
    port = int(os.getenv('PORT') or os.getenv('MEDIA_STREAM_PORT', 8765))
    host = os.getenv('MEDIA_STREAM_HOST', '0.0.0.0')
    
    logger.info(f"Starting media stream server on {host}:{port}")
    
    async with websockets.serve(
        media_handler.handle_media_stream,
        host,
        port
    ):
        await asyncio.Future()  # Run forever


if __name__ == '__main__':
    asyncio.run(main())

