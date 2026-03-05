"""
Speech-to-Text Service
Handles real-time transcription using Google Speech-to-Text or Whisper
"""
import logging
import uuid
from datetime import datetime
from typing import Dict, Callable, Optional
import io

# Try to import Google Cloud Speech
try:
    from google.cloud import speech
    GOOGLE_SPEECH_AVAILABLE = True
except ImportError:
    GOOGLE_SPEECH_AVAILABLE = False
    logging.warning("Google Cloud Speech not available")

# Try to import Whisper
try:
    import whisper
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False
    logging.warning("Whisper not available")

logger = logging.getLogger(__name__)


class STTService:
    def __init__(self):
        self.active_streams: Dict[str, any] = {}
        self.use_google = GOOGLE_SPEECH_AVAILABLE
        self.callbacks: Dict[str, Callable] = {}
        self.use_mock = False  # Use mock STT for testing
        
        if self.use_google:
            try:
                self._init_google_speech()
            except Exception as e:
                logger.warning(f"Google Speech initialization failed: {e}")
                self.use_google = False
        
        if not self.use_google:
            if WHISPER_AVAILABLE:
                try:
                    self._init_whisper()
                except Exception as e:
                    logger.warning(f"Whisper initialization failed: {e}")
                    self.use_mock = True
            else:
                logger.warning("No STT service available. Using mock STT for testing.")
                logger.warning("Install google-cloud-speech or openai-whisper for real transcription.")
                self.use_mock = True
    
    def _init_google_speech(self):
        """Initialize Google Cloud Speech client"""
        try:
            self.speech_client = speech.SpeechClient()
            self.config = speech.RecognitionConfig(
                encoding=speech.RecognitionConfig.AudioEncoding.MULAW,
                sample_rate_hertz=8000,
                language_code='en-US',
                enable_automatic_punctuation=True,
                model='phone_call',
            )
            self.streaming_config = speech.StreamingRecognitionConfig(
                config=self.config,
                interim_results=True,
            )
            logger.info("Initialized Google Cloud Speech-to-Text")
        except Exception as e:
            logger.error(f"Error initializing Google Speech: {e}")
            self.use_google = False
    
    def _init_whisper(self):
        """Initialize Whisper model"""
        try:
            # Load base model for real-time (smaller models are faster)
            self.whisper_model = whisper.load_model("base")
            logger.info("Initialized Whisper STT")
        except Exception as e:
            logger.error(f"Error initializing Whisper: {e}")
    
    def start_stream(self, call_sid: str, callback: Callable):
        """Start a new transcription stream"""
        self.callbacks[call_sid] = callback
        
        if self.use_google:
            self._start_google_stream(call_sid)
        elif self.use_mock:
            # For mock STT, we'll buffer audio and process in chunks
            self.active_streams[call_sid] = {
                'audio_buffer': io.BytesIO(),
                'last_process_time': datetime.utcnow(),
                'chunk_count': 0,
            }
        else:
            # For Whisper, we'll buffer audio and process in chunks
            self.active_streams[call_sid] = {
                'audio_buffer': io.BytesIO(),
                'last_process_time': datetime.utcnow(),
            }
    
    def _start_google_stream(self, call_sid: str):
        """Start Google Cloud Speech streaming"""
        try:
            # Initialize audio buffer
            self.active_streams[call_sid] = {
                'audio_buffer': [],
                'responses': None,
                'stream': None
            }
            
            # Note: Google Speech streaming requires a different approach
            # For now, we'll buffer audio and process in chunks
            # In production, you'd want to use the proper streaming API
            logger.info(f"Initialized Google Speech stream for {call_sid}")
        
        except Exception as e:
            logger.error(f"Error starting Google stream: {call_sid}: {e}")
    
    def _process_google_audio_chunk(self, call_sid: str, audio_data: bytes):
        """Process a chunk of audio with Google Speech"""
        try:
            # For Google Speech, we'd use the synchronous recognize API for chunks
            # or implement proper streaming. This is a simplified version.
            # In production, use the streaming_recognize properly with a thread/async handler
            
            # For now, we'll use a simple approach: buffer and process periodically
            stream_info = self.active_streams.get(call_sid)
            if not stream_info:
                return
            
            # Add to buffer
            stream_info['audio_buffer'].append(audio_data)
            
            # Process every 2 seconds worth of audio (16000 bytes at 8kHz μ-law)
            if len(stream_info['audio_buffer']) >= 20:  # ~2 seconds of chunks
                # Combine audio chunks
                combined_audio = b''.join(stream_info['audio_buffer'])
                stream_info['audio_buffer'] = []
                
                # Use synchronous recognize for now
                # In production, implement proper streaming
                audio = speech.RecognitionAudio(content=combined_audio)
                response = self.speech_client.recognize(
                    config=self.config,
                    audio=audio
                )
                
                if response.results:
                    result = response.results[0]
                    if result.alternatives:
                        transcript = result.alternatives[0].transcript
                        confidence = result.alternatives[0].confidence
                        
                        message = {
                            'id': str(uuid.uuid4()),
                            'text': transcript,
                            'timestamp': datetime.utcnow().isoformat(),
                            'speaker': 'customer',
                            'is_final': True,
                            'confidence': confidence or 0.0
                        }
                        
                        if call_sid in self.callbacks:
                            self.callbacks[call_sid](call_sid, message)
        
        except Exception as e:
            logger.error(f"Error processing Google audio chunk: {e}")
    
    def process_audio(self, call_sid: str, audio_data: bytes):
        """Process incoming audio data"""
        if call_sid not in self.active_streams:
            logger.warning(f"No active stream for call_sid: {call_sid}")
            return
        
        if self.use_google:
            # Process with Google Speech
            self._process_google_audio_chunk(call_sid, audio_data)
        elif self.use_mock:
            # Use mock STT for testing
            self._process_mock_audio_chunk(call_sid, audio_data)
        else:
            # Buffer for Whisper processing
            stream_info = self.active_streams[call_sid]
            stream_info['audio_buffer'].write(audio_data)
            
            # Process in chunks (every 2 seconds of audio)
            # 8000 Hz * 2 bytes * 2 seconds = 32000 bytes
            if stream_info['audio_buffer'].tell() >= 32000:
                self._process_whisper_chunk(call_sid)
    
    def _process_whisper_chunk(self, call_sid: str):
        """Process a chunk of audio with Whisper"""
        try:
            stream_info = self.active_streams[call_sid]
            audio_buffer = stream_info['audio_buffer']
            audio_buffer.seek(0)
            audio_data = audio_buffer.read()
            
            if len(audio_data) < 1000:  # Too small to process
                return
            
            # Reset buffer
            audio_buffer.seek(0)
            audio_buffer.truncate(0)
            
            # Process with Whisper
            # Note: Whisper expects WAV format, but Twilio sends μ-law
            # You may need to convert the audio format
            result = self.whisper_model.transcribe(
                io.BytesIO(audio_data),
                language='en',
                task='transcribe'
            )
            
            text = result.get('text', '').strip()
            if text:
                message = {
                    'id': str(uuid.uuid4()),
                    'text': text,
                    'timestamp': datetime.utcnow().isoformat(),
                    'speaker': 'customer',
                    'is_final': True,  # Whisper doesn't provide interim results easily
                    'confidence': 0.9  # Default confidence
                }
                
                if call_sid in self.callbacks:
                    self.callbacks[call_sid](call_sid, message)
        
        except Exception as e:
            logger.error(f"Error processing Whisper chunk: {e}")
    
    def _process_mock_audio_chunk(self, call_sid: str, audio_data: bytes):
        """Process a chunk of audio with mock STT (for testing)"""
        try:
            stream_info = self.active_streams.get(call_sid)
            if not stream_info:
                logger.warning(f"No active stream info for {call_sid}")
                return
            
            # Add to buffer
            stream_info['audio_buffer'].write(audio_data)
            stream_info['chunk_count'] = stream_info.get('chunk_count', 0) + 1
            
            # Process every 20 chunks (~2 seconds of audio at 8kHz μ-law)
            # Twilio sends ~20ms chunks, so 20 chunks = ~400ms, but we want ~2 seconds
            # Actually, let's process every 100 chunks for ~2 seconds
            if stream_info['chunk_count'] >= 100:
                stream_info['chunk_count'] = 0
                
                # Generate mock transcript with more realistic text
                # In real implementation, this would be actual transcription
                buffer_size = stream_info['audio_buffer'].tell()
                message = {
                    'id': str(uuid.uuid4()),
                    'text': f"[Transcription: Received {buffer_size} bytes of audio. This is a mock transcript. Install Google Speech-to-Text or Whisper for real transcription.]",
                    'timestamp': datetime.utcnow().isoformat(),
                    'speaker': 'customer',
                    'is_final': True,
                    'confidence': 0.8
                }
                
                logger.info(f"✅ Mock STT transcript for {call_sid}: {message['text'][:100]}")
                
                if call_sid in self.callbacks:
                    self.callbacks[call_sid](call_sid, message)
                    logger.info(f"✅ Called transcript callback for {call_sid}")
                else:
                    logger.warning(f"⚠️ No callback registered for {call_sid}")
        
        except Exception as e:
            logger.error(f"Error processing mock audio chunk: {e}", exc_info=True)
    
    def stop_stream(self, call_sid: str):
        """Stop transcription stream"""
        if call_sid in self.active_streams:
            # Process any remaining audio
            if not self.use_google and 'audio_buffer' in self.active_streams[call_sid]:
                audio_buffer = self.active_streams[call_sid]['audio_buffer']
                if audio_buffer.tell() > 0:
                    self._process_whisper_chunk(call_sid)
            
            del self.active_streams[call_sid]
        
        if call_sid in self.callbacks:
            del self.callbacks[call_sid]
        
        logger.info(f"Stopped STT stream for call_sid: {call_sid}")

