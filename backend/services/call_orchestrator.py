"""
Call Orchestrator Service
Handles Twilio call routing, conference creation, and media stream setup
"""
import logging
from twilio.twiml.voice_response import VoiceResponse, Dial, Start, Stream
from twilio.rest import Client
import os

logger = logging.getLogger(__name__)


class CallOrchestrator:
    def __init__(self, session_manager):
        self.session_manager = session_manager
        self.twilio_account_sid = os.getenv('TWILIO_ACCOUNT_SID')
        self.twilio_auth_token = os.getenv('TWILIO_AUTH_TOKEN')
        self.twilio_client = Client(self.twilio_account_sid, self.twilio_auth_token) if self.twilio_account_sid else None
        
        # Base URL for webhooks (must be set for Twilio to call back)
        self.base_url = os.getenv('BASE_URL', '').rstrip('/')
        if not self.base_url:
            logger.warning("BASE_URL not set! Twilio webhooks may not work correctly.")
        
        # WebSocket URL for media stream (should be publicly accessible)
        self.media_stream_url = os.getenv('MEDIA_STREAM_WS_URL', '')
        
        # Agent phone number (where calls should be forwarded)
        self.agent_number = os.getenv('AGENT_PHONE_NUMBER')
    
    def handle_incoming_call(self, call_sid, from_number, to_number):
        """Handle incoming call and create session"""
        session = self.session_manager.create_session(
            call_sid=call_sid,
            from_number=from_number,
            to_number=to_number
        )
        logger.info(f"Created session for call {call_sid}")
        return session
    
    def generate_twiml_for_call(self, call_sid, customer_number):
        """
        Generate TwiML to:
        1. Start media stream (for transcription)
        2. Greet the caller
        3. Record the call and keep it active for transcription
        """
        response = VoiceResponse()
        
        # Start media stream FIRST (before any Say/Dial) - this is critical for transcription
        # Use MEDIA_STREAM_WS_URL if set, otherwise construct from BASE_URL
        if self.media_stream_url:
            media_stream_url = self.media_stream_url
        elif self.base_url:
            # Construct WebSocket URL from BASE_URL
            # For Cloud Run/GCP: Use the same service URL with /ws/media-stream path
            # The media stream is now integrated into the main FastAPI app
            base_host = self.base_url.replace('https://', '').replace('http://', '').rstrip('/')
            media_stream_url = f"wss://{base_host}/ws/media-stream"
            logger.info(f"Constructed media stream URL from BASE_URL: {media_stream_url}")
        else:
            logger.error("Neither MEDIA_STREAM_WS_URL nor BASE_URL is set! Media stream will not work.")
            media_stream_url = None
        
        # Only add stream if URL is available
        if media_stream_url:
            # Ensure it's a WebSocket URL (wss://)
            if not media_stream_url.startswith('ws://') and not media_stream_url.startswith('wss://'):
                media_stream_url = f"wss://{media_stream_url.replace('https://', '').replace('http://', '')}"
            
            start = Start()
            stream = Stream(
                url=media_stream_url,
                track='inbound_track'  # Only track inbound (customer) audio
            )
            start.stream(stream)
            response.append(start)
            logger.info(f"✅ Added media stream to TwiML: {media_stream_url}")
        else:
            logger.warning(f"⚠️ No media stream URL configured - transcription will not work!")
        
        # Greet the caller
        response.say("Thank you for calling. Your call is being transcribed in real time. Please speak clearly.", voice='alice')
        
        # Use <Pause> to keep call active - media stream captures ALL audio continuously
        # The media stream works independently of TwiML verbs
        response.pause(length=60)  # 60 seconds - caller can speak
        
        # Say goodbye
        response.say("Thank you for your call. The transcription is available in your dashboard. Goodbye.", voice='alice')
        
        return str(response)
    
    def connect_agent_to_conference(self, call_sid, agent_number):
        """Connect agent to the conference"""
        if not self.twilio_client:
            logger.warning("Twilio client not configured")
            return None
        
        try:
            if not self.base_url:
                logger.error("BASE_URL not set! Cannot create agent call with webhook URL.")
                return None
            
            agent_webhook_url = f"{self.base_url}/webhook/agent/connect?conference=call-{call_sid}"
            status_callback_url = f"{self.base_url}/webhook/call/status"
            
            call = self.twilio_client.calls.create(
                to=agent_number,
                from_=os.getenv('TWILIO_PHONE_NUMBER'),
                url=agent_webhook_url,
                status_callback=status_callback_url,
                status_callback_event=['initiated', 'ringing', 'answered', 'completed']
            )
            logger.info(f"Dialed agent {agent_number} for call {call_sid}")
            return call.sid
        except Exception as e:
            logger.error(f"Error connecting agent: {e}")
            return None

