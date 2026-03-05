# Transcription Troubleshooting Guide

## Issue: No Transcription Appearing

If you see sessions being logged but no transcripts, follow these steps:

### 1. Check Media Stream Connection

**Backend Logs Should Show:**
```
✅ Media stream connected: {...}
✅ Media stream started: call_sid=CA..., stream_sid=...
✅ STT stream initialized for CA...
```

**If you DON'T see these logs:**
- Media stream server is not running
- Media stream URL is incorrect
- WebSocket connection is failing

### 2. Verify Media Stream URL Configuration

**Check Environment Variables:**
- `MEDIA_STREAM_WS_URL` - Should be set to your media stream WebSocket URL
- OR `BASE_URL` - Will be used to construct media stream URL

**Format:**
```
MEDIA_STREAM_WS_URL=wss://your-media-stream-server.com/ws/media-stream
```

### 3. Check Media Stream Server is Running

The media stream server must be running separately on port 8765 (or configured port).

**Check if running:**
```bash
# Check if media stream server is accessible
curl -i -N -H "Connection: Upgrade" -H "Upgrade: websocket" \
  https://YOUR-MEDIA-STREAM-URL/ws/media-stream
```

### 4. Check STT Service Status

**Backend logs should show:**
- `Using mock STT for testing` - Mock STT is active (will generate test transcripts)
- OR `Initialized Google Cloud Speech-to-Text` - Real STT is active
- OR `Initialized Whisper STT` - Whisper STT is active

**Mock STT will generate transcripts like:**
```
[Mock transcript: Received 160 bytes of audio]
```

### 5. Check Audio Processing

**Backend logs should show:**
```
Mock STT transcript for CA...: [Mock transcript: Received ... bytes of audio]
✅ Broadcasted 'transcript:message' via WebSocket for CA...
```

**If you see these but no transcripts in frontend:**
- Check WebSocket connection in browser console
- Check if `transcript:message` events are being received

### 6. Common Issues

#### Issue: "Press any number" Message
- **Cause**: Twilio trial account restrictions or default behavior
- **Solution**: The new TwiML should remove this - it now uses simple Say/Pause

#### Issue: Media Stream Not Connecting
- **Cause**: Media stream URL incorrect or server not accessible
- **Solution**: 
  1. Verify `MEDIA_STREAM_WS_URL` is set correctly
  2. Ensure media stream server is running and publicly accessible
  3. Check firewall/security groups allow WebSocket connections

#### Issue: No Audio Being Received
- **Cause**: Media stream connected but no audio payload
- **Solution**: Check backend logs for "Received media event but no payload"
- This might indicate Twilio isn't sending audio (check Twilio call logs)

### 7. Testing Transcription

**With Mock STT (default):**
1. Make a call to your Twilio number
2. Speak into the phone
3. You should see in backend logs: `Mock STT transcript for CA...`
4. Frontend should receive `transcript:message` events
5. Transcripts should appear in real-time

**If Mock STT works but you want real transcription:**
- Install Google Cloud Speech-to-Text credentials
- OR Install Whisper model
- See `requirements.txt` for dependencies

### 8. Debug Checklist

- [ ] Media stream server is running
- [ ] `MEDIA_STREAM_WS_URL` or `BASE_URL` is set correctly
- [ ] Backend logs show "Media stream connected"
- [ ] Backend logs show "Media stream started"
- [ ] Backend logs show "STT stream initialized"
- [ ] Backend logs show "Mock STT transcript" or real transcripts
- [ ] Backend logs show "Broadcasted transcript:message"
- [ ] Frontend WebSocket is connected (check browser console)
- [ ] Frontend receives `transcript:message` events (check browser console)

### 9. Expected Flow

1. **Call comes in** → Webhook creates session
2. **TwiML returned** → Includes media stream URL
3. **Twilio connects** → Media stream WebSocket connection
4. **Audio received** → STT processes audio chunks
5. **Transcripts generated** → Broadcasted via WebSocket
6. **Frontend receives** → Transcripts appear in real-time

If any step fails, check the logs for that step.

