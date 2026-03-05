# Twilio Trial Account Setup

## Issue: Cannot Make Calls on Trial Account

Twilio trial accounts have restrictions:
- **Can only call verified phone numbers**
- Cannot call unverified numbers
- Cannot receive calls from unverified numbers (in some cases)

## Solution: Verify Your Phone Number for VOICE Calls

**IMPORTANT**: The message about "Toll-free verification for messaging" is for SMS/text messages, NOT for voice calls. You need to verify your number for VOICE calls separately.

### Step 1: Verify Your Phone Number for Voice Calls

1. Go to [Twilio Console](https://console.twilio.com/)
2. Navigate to **Phone Numbers** → **Manage** → **Verified Caller IDs**
   - **NOT** "Active Numbers" (that's your Twilio number)
   - **NOT** "Messaging" section (that's for SMS)
   - **YES** "Verified Caller IDs" (this is for voice calls)
3. Click **Add a new Caller ID** (or **Verify a new number**)
4. Enter your phone number (the one you want to use for testing)
   - Format: +1234567890 (include country code with +)
5. Choose verification method:
   - **Call**: Twilio will call you with a code (recommended)
   - **SMS**: Twilio will text you a code
6. Enter the verification code you receive
7. Your number is now verified for voice calls ✅

### Difference Between Voice and Messaging Verification

- **Verified Caller IDs** (Voice): Allows you to make/receive voice calls
- **Toll-free Messaging Verification** (SMS): Allows you to send SMS from toll-free numbers
- **These are separate!** You only need Verified Caller IDs for voice calls.

### Step 2: Test Your Setup

Once verified, you can:
- **Make calls TO your verified number** from your Twilio number
- **Receive calls FROM your verified number** to your Twilio number

### Step 3: Upgrade Account (Optional)

To remove restrictions:
1. Go to [Twilio Console](https://console.twilio.com/)
2. Navigate to **Billing** → **Upgrade**
3. Add payment method
4. Upgrade to paid account

**Note**: Trial accounts have free credits, but upgrading doesn't cost anything until you use paid features.

## Testing Your Webhook

Even with trial account restrictions, you can test webhooks:

1. **Use Twilio's Test Tool**:
   - Go to Twilio Console → Phone Numbers → Your Number
   - Click "Test" button
   - This will trigger your webhook without making an actual call

2. **Use curl to simulate webhook**:
   ```bash
   curl -X POST https://YOUR-GCP-URL.run.app/webhook/call/incoming \
     -H "Content-Type: application/x-www-form-urlencoded" \
     -d "CallSid=test123&From=%2B1234567890&To=%2B0987654321&CallStatus=ringing"
   ```

3. **Check your frontend**: You should see the session appear in real-time via WebSocket

## Troubleshooting

### "Toll-free verification for messaging" Message
- **This is for SMS, not voice calls!** Ignore this message if you're only using voice calls.
- You need to verify in **Verified Caller IDs** section, not messaging section.

### "Trial account" Message When Calling
- **Solution**: Verify your phone number in **Verified Caller IDs** section
- Make sure you're verifying the number you want to CALL, not your Twilio number

### No Calls Logged
- Check webhook URL in Twilio Console → Phone Numbers → Your Number → Voice & Fax
- Verify `BASE_URL` environment variable is set correctly
- Check backend logs for webhook requests

### WebSocket Not Connecting
- Check browser console for connection errors
- Verify `VITE_API_BASE` is set correctly in frontend
- Check backend logs for Socket.IO connection events

### Can't Find "Verified Caller IDs"
- Direct link: https://console.twilio.com/us1/develop/phone-numbers/manage/verified
- Or: Phone Numbers → Manage → Verified Caller IDs (in left sidebar)

