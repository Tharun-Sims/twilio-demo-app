"""
Run script for FastAPI application
Automatically uses Docker if not already running in a container
"""
import os
import sys
import subprocess
import time

def is_running_in_docker():
    """Check if we're running inside a Docker container"""
    return os.path.exists('/.dockerenv') or os.environ.get('DOCKER_CONTAINER') == 'true'

def check_docker_available():
    """Check if Docker is available"""
    try:
        result = subprocess.run(['docker', '--version'], 
                              capture_output=True, 
                              text=True, 
                              timeout=5)
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False

def check_docker_compose_available():
    """Check if docker-compose is available"""
    try:
        # Try docker compose (newer) first
        result = subprocess.run(['docker', 'compose', 'version'], 
                              capture_output=True, 
                              text=True, 
                              timeout=5)
        if result.returncode == 0:
            return 'docker compose'
        
        # Try docker-compose (older)
        result = subprocess.run(['docker-compose', '--version'], 
                              capture_output=True, 
                              text=True, 
                              timeout=5)
        if result.returncode == 0:
            return 'docker-compose'
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return None

def check_env_file():
    """Check if .env file exists, create from template if not"""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
    env_example_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'env.example')
    
    if not os.path.exists(env_path):
        print("⚠️  .env file not found!")
        if os.path.exists(env_example_path):
            print(f"   Creating .env from {env_example_path}")
            try:
                import shutil
                shutil.copy(env_example_path, env_path)
                print("   ✅ Created .env file. Please update it with your configuration.")
                print("   ⚠️  You MUST update BASE_URL after setting up ngrok!")
                time.sleep(2)
            except Exception as e:
                print(f"   ❌ Failed to create .env: {e}")
                print(f"   Please manually copy {env_example_path} to {env_path}")
                sys.exit(1)
        else:
            print(f"   ❌ env.example not found at {env_example_path}")
            print("   Please create a .env file manually.")
            sys.exit(1)

def run_in_docker():
    """Start the application using Docker Compose"""
    compose_cmd = check_docker_compose_available()
    if not compose_cmd:
        print("❌ Error: Docker Compose not found. Please install Docker Desktop.")
        sys.exit(1)
    
    # Check/create .env file
    check_env_file()
    
    print("🐳 Starting application in Docker...")
    print("   This will start: twilio-app, redis, and media-stream services")
    print()
    
    # Check if containers are already running
    try:
        result = subprocess.run(
            [compose_cmd.split()[0], 'compose', 'ps', '--services', '--filter', 'status=running'],
            cwd=os.path.dirname(os.path.abspath(__file__)),
            capture_output=True,
            text=True
        )
        if 'twilio-app' in result.stdout:
            print("⚠️  Containers are already running. Use 'docker compose down' to stop them first.")
            print("   Or use 'docker compose logs -f' to view logs.")
            sys.exit(0)
    except:
        pass
    
    # Start docker-compose
    compose_file = 'docker-compose.yml'
    if os.getenv('ENVIRONMENT') == 'development':
        compose_file = 'docker-compose.dev.yml'
    
    cmd = compose_cmd.split() + ['-f', compose_file, 'up', '--build']
    
    print(f"📦 Running: {' '.join(cmd)}")
    print()
    
    try:
        subprocess.run(
            cmd,
            cwd=os.path.dirname(os.path.abspath(__file__)),
            check=True
        )
    except KeyboardInterrupt:
        print("\n🛑 Stopping containers...")
        subprocess.run(
            compose_cmd.split() + ['-f', compose_file, 'down'],
            cwd=os.path.dirname(os.path.abspath(__file__)),
        )
        print("✅ Containers stopped")
    except subprocess.CalledProcessError as e:
        print(f"❌ Error starting Docker containers: {e}")
        print("\n💡 Troubleshooting:")
        print("   1. Make sure Docker Desktop is running")
        print("   2. Check that .env file exists in backend/ directory")
        print("   3. Verify ports 8000, 6379, 8765 are not in use")
        sys.exit(1)

def run_locally():
    """Run the application locally (inside Docker container)"""
    import uvicorn
    
    port = int(os.getenv('PORT', 8000))
    host = os.getenv('HOST', '0.0.0.0')
    
    # Only enable reload in development (not in Docker production)
    reload = os.getenv('ENVIRONMENT', 'development') == 'development'
    
    print(f"🚀 Starting FastAPI server on {host}:{port}")
    if reload:
        print("   Hot reload enabled")
    print()
    
    uvicorn.run(
        "main:socketio_app",
        host=host,
        port=port,
        reload=reload,
        log_level="info"
    )

if __name__ == '__main__':
    # Check if running on Railway or other cloud platform
    # Railway sets RAILWAY_ENVIRONMENT, Render sets RENDER, etc.
    is_cloud = (
        os.environ.get('RAILWAY_ENVIRONMENT') is not None or
        os.environ.get('RENDER') is not None or
        os.environ.get('FLY_APP_NAME') is not None or
        os.environ.get('HEROKU_APP_NAME') is not None
    )
    
    # If running inside Docker or on cloud platform, start the app directly
    if is_running_in_docker() or is_cloud:
        run_locally()
    else:
        # If running locally, check if Docker is available
        if not check_docker_available():
            print("❌ Docker not found. Please install Docker Desktop.")
            print("   Or set DOCKER_CONTAINER=true to run locally.")
            sys.exit(1)
        
        # Start using Docker Compose
        run_in_docker()
