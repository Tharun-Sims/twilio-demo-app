# Twilio Call Assistant

Real-time call transcription and AI assistant for customer support.

## Project Structure

```
twilio-test/
├── backend/          # Python FastAPI backend
│   ├── main.py      # Main FastAPI application
│   ├── services/    # Service modules
│   └── requirements.txt
├── frontend/        # React + TypeScript frontend
│   ├── src/        # React source code
│   └── package.json
└── render.yaml      # Render deployment config (optional)
```

## Deployment

### Option 1: Deploy with Render Blueprint (All Services)

1. Push code to GitHub
2. In Render Dashboard → New → Blueprint
3. Connect your repository
4. Render will read `render.yaml` and deploy:
   - Backend API (twilio-app)
   - Media Stream Server (twilio-media-stream)
   - Frontend (twilio-frontend)
   - Redis Database

### Option 2: Deploy Separately

#### Backend Deployment (Render/Railway)

**Render:**
- Root Directory: `backend`
- Build Command: `pip install -r requirements.txt`
- Start Command: `python run.py`

**Railway:**
- Root Directory: `backend`
- Build Command: `pip install -r requirements.txt`
- Start Command: `python run.py`

#### Frontend Deployment (Render/Vercel/Netlify)

**Render:**
- Root Directory: `frontend`
- Build Command: `npm install && npm run build`
- Start Command: `npm run preview`
- Static Publish Path: `./dist`

**Vercel/Netlify:**
- Root Directory: `frontend`
- Build Command: `npm run build`
- Output Directory: `dist`

## Environment Variables

### Backend (.env in backend/ folder)

```
TWILIO_ACCOUNT_SID=your_account_sid
TWILIO_AUTH_TOKEN=your_auth_token
TWILIO_PHONE_NUMBER=+1234567890
BASE_URL=https://your-backend-url.com
MEDIA_STREAM_WS_URL=wss://your-media-stream-url.com
REDIS_HOST=your_redis_host
REDIS_PORT=6379
REDIS_PASSWORD=your_redis_password
PORT=8000
```

### Frontend (Environment variables in deployment platform)

```
VITE_API_BASE=https://your-backend-url.com
VITE_WS_URL=https://your-backend-url.com
```

## Local Development

### Backend
```bash
cd backend
pip install -r requirements.txt
python run.py
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Docker Development

```bash
cd backend
docker compose up
```

