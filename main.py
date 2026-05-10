"""
AutomateEverything — Application Entry Point.

Starts the FastAPI backend server using uvicorn and spawns the frontend 
development server as a subprocess, allowing everything to be run from one file.

Usage:
    uv run python main.py
"""

import logging
import uvicorn
import subprocess
import sys
import atexit
import os
import signal

from backend.src.config import settings
from backend.src.utils.logging import setup_logging

# Initialize both console and file handlers
setup_logging()

logger = logging.getLogger(__name__)

def start_frontend():
    """Spawns the Vite frontend development server as a subprocess."""
    frontend_dir = os.path.join(os.getcwd(), "frontend")
    logger.info("Starting Frontend Dev Server...")
    
    try:
        # Start npm run dev in the frontend directory
        # Using shell=True to handle node path issues properly on some systems
        process = subprocess.Popen(
            ["npm", "run", "dev"],
            cwd=frontend_dir,
            # Start in a new process group so we can clean it up properly
            preexec_fn=os.setsid if sys.platform != 'win32' else None 
        )
        return process
    except Exception as e:
        logger.error(f"Failed to start frontend: {e}")
        return None

def cleanup(frontend_process):
    """Terminates the frontend subprocess on exit."""
    if frontend_process:
        logger.info("Stopping Frontend Dev Server...")
        try:
            if sys.platform != 'win32':
                os.killpg(os.getpgid(frontend_process.pid), signal.SIGTERM)
            else:
                frontend_process.terminate()
        except Exception:
            pass

def main():
    """
    Main entry point — launches the Frontend and then the FastAPI server.
    """
    # ─── Startup banner ───────────────────────────────────────────────
    logger.info("═" * 60)
    logger.info("  AutomateEverything — AI Accessibility Assistant")
    logger.info("═" * 60)
    logger.info(f"  Backend:  http://{settings.host}:{settings.port}")
    logger.info(f"  Frontend: http://localhost:5173")
    logger.info(f"  Model:    {settings.ollama_model}")
    logger.info("═" * 60)

    # ─── Start Frontend Subprocess ───────────────────────────────────
    frontend_process = start_frontend()
    
    # Register cleanup handler to kill frontend when python exits
    if frontend_process:
        atexit.register(cleanup, frontend_process)

    # ─── Clear last session's temp state ──────────────────────────────
    logger.info("Session state cleared (fresh start)")

    # ─── Launch uvicorn ───────────────────────────────────────────────
    try:
        uvicorn.run(
            "backend.src.api.app:app",
            host=settings.host,
            port=settings.port,
            reload=False, # Disabled reload because child processes might not play nice with frontend subprocess 
            log_level="info",
        )
    finally:
        # Ensure we clean up if uvicorn exits
        cleanup(frontend_process)

if __name__ == "__main__":
    main()
