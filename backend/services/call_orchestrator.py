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
        
        # WebSocket URL for media stream (should be publicly accessible)
        self.media_stream_url = os.getenv(
            'MEDIA_STREAM_WS_URL',
            'wss://your-domain.com/ws/media-stream'
        )
        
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
        1. Create a conference
        2. Dial the agent
        3. Start media stream (customer audio only)
        """
        response = VoiceResponse()
        
        # Create conference
        dial = Dial()
        dial.conference(
            f'call-{call_sid}',
            start_conference_on_enter=True,
            end_conference_on_exit=True,
            record='record-from-start',
            status_callback=f"{os.getenv('BASE_URL')}/webhook/conference/event",
            status_callback_event=['start', 'end', 'join', 'leave']
        )
        
        # Start media stream for customer leg only
        # Note: We'll configure the stream to only capture customer audio
        # Use MEDIA_STREAM_WS_URL if set, otherwise construct from BASE_URL
        media_stream_url = os.getenv(
            'MEDIA_STREAM_WS_URL',
            f"wss://{os.getenv('BASE_URL', '').replace('https://', '').replace('http://', '')}/ws/media-stream"
        )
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
        
        # Dial into conference
        response.append(dial)
        
        # Also dial the agent separately
        # In production, you might want to dial the agent first, then conference
        if self.agent_number:
            dial_agent = Dial()
            dial_agent.number(
                self.agent_number,
                status_callback=f"{os.getenv('BASE_URL')}/webhook/call/status",
                status_callback_event=['initiated', 'ringing', 'answered', 'completed']
            )
            # Note: In a real implementation, you'd want to connect agent to the same conference
            # This is simplified - you may need to adjust based on your Twilio setup
        
        return str(response)
    
    def connect_agent_to_conference(self, call_sid, agent_number):
        """Connect agent to the conference"""
        if not self.twilio_client:
            logger.warning("Twilio client not configured")
            return None
        
        try:
            call = self.twilio_client.calls.create(
                to=agent_number,
                from_=os.getenv('TWILIO_PHONE_NUMBER'),
                url=f"{os.getenv('BASE_URL')}/webhook/agent/connect?conference=call-{call_sid}",
                status_callback=f"{os.getenv('BASE_URL')}/webhook/call/status",
                status_callback_event=['initiated', 'ringing', 'answered', 'completed']
            )
            logger.info(f"Dialed agent {agent_number} for call {call_sid}")
            return call.sid
        except Exception as e:
            logger.error(f"Error connecting agent: {e}")
            return None

