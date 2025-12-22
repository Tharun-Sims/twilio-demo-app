# GCP Deployment Guide

## Overview

This guide covers deploying the Twilio Call Assistant backend to Google Cloud Platform using **Option 1: Single Container with Redis** for development and testing purposes.

**Note**: This setup includes Redis in the container, which means data is ephemeral and will be lost on container restart. This is suitable for development and testing only.

## Architecture

- **Single Container**: FastAPI app + Redis server (managed by supervisor)
- **Deployment Method**: Deploy from source repository (no Docker image push required)
- **Service**: Backend only (media stream server not deployed)

## Prerequisites

1. GCP account with billing enabled
2. Google Cloud SDK installed (`gcloud`)
3. Repository access configured in GCP (GitHub/GitLab/Bitbucket)
4. Cloud Build API enabled
5. Cloud Run API enabled

## Setup Steps

### 1. Enable Required APIs

```bash
gcloud services enable cloudbuild.googleapis.com
gcloud services enable run.googleapis.com
gcloud services enable artifactregistry.googleapis.com
```

### 2. Connect Repository to Cloud Build

1. Go to [Cloud Build Triggers](https://console.cloud.google.com/cloud-build/triggers)
2. Click "Connect Repository"
3. Select your Git provider (GitHub/GitLab/Bitbucket)
4. Authenticate and select your repository
5. Note the repository connection name (e.g., `github_username_repo_name`)

### 3. Deploy Backend to Cloud Run

#### Option A: Deploy via Cloud Console

1. Go to [Cloud Run](https://console.cloud.google.com/run)
2. Click "Create Service"
3. Select "Deploy from source repository"
4. Choose your connected repository
5. Configure:
   - **Service name**: `twilio-app`
   - **Region**: Choose your preferred region (e.g., `us-central1`)
   - **Authentication**: Allow unauthenticated invocations
   - **Build type**: Dockerfile
   - **Dockerfile location**: `backend/Dockerfile`
   - **Docker context**: `backend/`
   - **Port**: `8000`
   - **CPU**: 1 (or higher for production)
   - **Memory**: 512Mi (or higher)
   - **Environment variables**:
     ```
     DOCKER_CONTAINER=true
     ENVIRONMENT=development
     REDIS_HOST=localhost
     REDIS_PORT=6379
     TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
     TWILIO_AUTH_TOKEN=your_auth_token
     TWILIO_PHONE_NUMBER=+1234567890
     BASE_URL=https://twilio-app-xxx.run.app
     MEDIA_STREAM_WS_URL=wss://your-media-stream-url
     ```

6. Click "Create" and wait for deployment

#### Option B: Deploy via gcloud CLI

```bash
# Set your project
gcloud config set project YOUR_PROJECT_ID

# Deploy from source
gcloud run deploy twilio-app \
  --source backend \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --port 8000 \
  --memory 512Mi \
  --cpu 1 \
  --set-env-vars "DOCKER_CONTAINER=true,ENVIRONMENT=development,REDIS_HOST=localhost,REDIS_PORT=6379" \
  --set-secrets "TWILIO_ACCOUNT_SID=TWILIO_ACCOUNT_SID:latest,TWILIO_AUTH_TOKEN=TWILIO_AUTH_TOKEN:latest" \
  --set-env-vars "TWILIO_PHONE_NUMBER=+1234567890"
```

**Note**: After first deployment, update `BASE_URL` and `MEDIA_STREAM_WS_URL` with the actual Cloud Run URLs.

### 4. Get Deployment URL

After deployment, Cloud Run will provide a URL like:
```
https://twilio-app-xxxxx-uc.a.run.app
```

### 5. Update Environment Variables

1. Go to Cloud Run service → Edit & Deploy New Revision
2. Update environment variables:
   - `BASE_URL`: Your Cloud Run service URL
   - `MEDIA_STREAM_WS_URL`: Your media stream WebSocket URL (if deploying separately)
3. Deploy new revision

### 6. Configure Twilio Webhook

1. Go to [Twilio Console](https://console.twilio.com/)
2. Navigate to Phone Numbers → Manage → Active Numbers
3. Click on your Twilio phone number
4. Under "Voice & Fax", set:
   - **A CALL COMES IN**: `https://twilio-app-xxxxx-uc.a.run.app/webhook/call/incoming`
   - **HTTP Method**: `POST`

## Environment Variables Reference

### Required Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `DOCKER_CONTAINER` | Indicates running in container | `true` |
| `ENVIRONMENT` | Environment type | `development` |
| `REDIS_HOST` | Redis host (localhost in container) | `localhost` |
| `REDIS_PORT` | Redis port | `6379` |
| `TWILIO_ACCOUNT_SID` | Twilio Account SID | `ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx` |
| `TWILIO_AUTH_TOKEN` | Twilio Auth Token | `your_auth_token` |
| `TWILIO_PHONE_NUMBER` | Your Twilio phone number | `+1234567890` |
| `BASE_URL` | Your Cloud Run service URL | `https://twilio-app-xxx.run.app` |
| `MEDIA_STREAM_WS_URL` | Media stream WebSocket URL | `wss://media-stream-url` |

### Optional Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `PORT` | Application port | `8000` (auto-set by Cloud Run) |
| `LOG_LEVEL` | Logging level | `INFO` |

## Using Secrets (Recommended)

For sensitive values like `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN`, use Cloud Secret Manager:

1. **Create secrets:**
   ```bash
   echo -n "ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" | gcloud secrets create TWILIO_ACCOUNT_SID --data-file=-
   echo -n "your_auth_token" | gcloud secrets create TWILIO_AUTH_TOKEN --data-file=-
   ```

2. **Grant Cloud Run access:**
   ```bash
   gcloud secrets add-iam-policy-binding TWILIO_ACCOUNT_SID \
     --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
     --role="roles/secretmanager.secretAccessor"
   
   gcloud secrets add-iam-policy-binding TWILIO_AUTH_TOKEN \
     --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
     --role="roles/secretmanager.secretAccessor"
   ```

3. **Reference in Cloud Run:**
   - In Console: Add secret as environment variable
   - In CLI: Use `--set-secrets` flag (see Option B above)

## Testing Deployment

1. **Health Check:**
   ```bash
   curl https://twilio-app-xxxxx-uc.a.run.app/health
   ```
   Should return: `{"status":"healthy"}`

2. **Test Webhook:**
   ```bash
   curl -X POST https://twilio-app-xxxxx-uc.a.run.app/webhook/call/incoming \
     -H "Content-Type: application/x-www-form-urlencoded" \
     -d "CallSid=test123&From=%2B1234567890&To=%2B0987654321"
   ```

## Monitoring

- **Logs**: View in Cloud Run → Logs tab
- **Metrics**: Cloud Run → Metrics tab
- **Errors**: Check Cloud Run logs for Redis connection issues

## Important Notes

1. **Redis Data**: Data stored in Redis is ephemeral and will be lost when the container restarts. This is expected for dev/testing.

2. **Port**: Cloud Run automatically sets the `PORT` environment variable. Your code reads this via `os.getenv('PORT', 8000)`.

3. **Scaling**: Cloud Run auto-scales. Each instance has its own Redis, so sessions are not shared across instances.

4. **Media Stream**: If you need the media stream server, deploy it separately using `Dockerfile.media-stream` or use a local tunnel (ngrok) for development.

5. **Cost**: Cloud Run charges only for requests and compute time. Free tier includes 2 million requests/month.

## Troubleshooting

### Redis Connection Errors
- Check logs: `gcloud run services logs read twilio-app --region us-central1`
- Ensure `REDIS_HOST=localhost` and `REDIS_PORT=6379` are set
- Verify supervisor is running both services

### Build Failures
- Check Cloud Build logs in Console
- Verify Dockerfile path is `backend/Dockerfile`
- Verify Docker context is `backend/`

### Webhook Not Receiving Calls
- Verify Twilio webhook URL is correct
- Check Cloud Run logs for incoming requests
- Ensure service allows unauthenticated invocations

## Updating Deployment

To update after code changes:

1. **Via Console**: Cloud Run → Edit & Deploy New Revision → Deploy
2. **Via CLI**: 
   ```bash
   gcloud run deploy twilio-app \
     --source backend \
     --region us-central1
   ```

Cloud Build will automatically rebuild from the latest source.

#manualtriggerbuild-01