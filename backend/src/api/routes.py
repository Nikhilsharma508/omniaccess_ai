"""
FastAPI Routes for the AI Accessibility Assistant.

Defines all REST and WebSocket endpoints:
  - /api/health        — health check
  - /api/chat          — send text, get agent response + tool log
  - /api/ws/chat       — WebSocket streaming for real-time responses
  - /api/speech/start  — start the background mic listener
  - /api/speech/stop   — stop the mic listener
  - /api/speech/status — check if mic is active
  - /api/graph         — get LangGraph structure for visualization
  - /api/sessions/new  — create a new session
"""

import asyncio
import logging
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from backend.src.agents.intent_parser import run_agent, get_graph_structure, get_sessions
from backend.src.sensors.speech import SpeechSensor
from backend.src.actuators.mac_automation import mac_actuator

# ─── Module Logger ────────────────────────────────────────────────────
logger = logging.getLogger(__name__)

# ─── Router instance ─────────────────────────────────────────────────
router = APIRouter(prefix="/api")

# ─── Shared speech sensor instance ───────────────────────────────────
# Created once, controlled via start/stop endpoints
_speech_sensor = SpeechSensor()

# ─── Active speech-to-chat task ──────────────────────────────────────
# When mic is active, this background task reads from the speech queue
# and feeds transcriptions to active websockets
_speech_task: asyncio.Task | None = None

# ─── Active WebSockets ───────────────────────────────────────────────
_active_websockets: set[WebSocket] = set()


# ─── Echo Suppression Safe Speaker ──────────────────────────────────
async def _speak_safe(text: str):
    """
    Synthesizes speech while dynamically suppressing microphone ingestion.
    Ensures system output does not loop back and re-trigger the speech sensor.
    """
    if not text:
        return
        
    try:
        # 1. Halt microphone transcription before speech starts
        _speech_sensor.suppressed = True
        logger.info("Supressing microphone during active speech output...")
        
        # 2. Offload synchronous blocking 'say' execution to an async worker thread
        await asyncio.get_running_loop().run_in_executor(
            None, mac_actuator.speak, text
        )
    except Exception as e:
        logger.error(f"Safe speak wrapper failed: {e}")
    finally:
        # Allow a tiny residual overlap buffer (0.2s) before unblocking mic
        await asyncio.sleep(0.2)
        # 3. Reactivate microphone listeners
        _speech_sensor.suppressed = False
        logger.info("Microphone ingestion resumed")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  REQUEST / RESPONSE MODELS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class ChatRequest(BaseModel):
    """Request body for the /chat endpoint."""
    message: str           # The user's text message
    thread_id: str | None = None  # Session ID (None = new session)
    source: str = "text"   # Input source: "text" or "speech"
    output_speech: bool = True  # Option to speak agent's output


class ChatResponse(BaseModel):
    """Response body from the /chat endpoint."""
    response: str          # The agent's text response
    tool_calls: list       # List of tools the agent called
    thread_id: str         # Session ID used


class StatusResponse(BaseModel):
    """Generic status response."""
    status: str
    message: str = ""


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  HEALTH CHECK
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get("/health")
async def health_check():
    """
    Health check endpoint.
    Returns the status of the backend and its dependencies.
    """
    return {
        "status": "ok",
        "speech_listening": _speech_sensor.is_listening,
    }


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  CHAT ENDPOINTS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Send a text message to the agent and receive a response.

    The agent processes the message through the LangGraph,
    potentially calling tools, and returns the final response
    along with a log of all tool calls made.
    """
    logger.info(f"Chat request — source: {request.source}, thread: {request.thread_id}")

    try:
        result = await run_agent(
            message=request.message,
            thread_id=request.thread_id,
            source=request.source,
        )
        
        # Output speech if enabled (using safe wrapper to suppress echo)
        if request.output_speech and result.get("response"):
            asyncio.create_task(_speak_safe(result["response"]))
            
        return ChatResponse(
            response=result["response"],
            tool_calls=result["tool_calls"],
            thread_id=result["thread_id"],
        )
    except Exception as e:
        logger.error(f"Chat error: {e}", exc_info=True)
        return ChatResponse(
            response=f"Sorry, something went wrong: {str(e)}",
            tool_calls=[],
            thread_id=request.thread_id or str(uuid.uuid4()),
        )


@router.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """
    WebSocket endpoint for streaming agent responses.

    Protocol:
      Client sends: {"message": "...", "thread_id": "...", "source": "text|speech"}
      Server sends: {"type": "response", "data": {...}} on completion
                    {"type": "tool_call", "data": {...}} for each tool invoked
                    {"type": "error", "data": {"message": "..."}} on error
    """
    await websocket.accept()
    _active_websockets.add(websocket)
    logger.info("WebSocket client connected")

    try:
        while True:
            # ─── Receive message from client ──────────────────────────
            data = await websocket.receive_json()
            message = data.get("message", "")
            thread_id = data.get("thread_id")
            source = data.get("source", "text")
            output_speech = data.get("output_speech", True)

            if not message:
                await websocket.send_json({
                    "type": "error",
                    "data": {"message": "Empty message"},
                })
                continue

            logger.info(f"WS message — source: {source}, thread: {thread_id}")

            try:
                # ─── Run the agent ────────────────────────────────────
                result = await run_agent(
                    message=message,
                    thread_id=thread_id,
                    source=source,
                )

                # ─── Send tool calls as separate events ──────────────
                for tc in result["tool_calls"]:
                    await websocket.send_json({
                        "type": "tool_call",
                        "data": tc,
                    })

                # Output speech if enabled (using safe wrapper to suppress echo)
                if output_speech and result.get("response"):
                    asyncio.create_task(_speak_safe(result["response"]))

                # ─── Send the final response ─────────────────────────
                await websocket.send_json({
                    "type": "response",
                    "data": {
                        "response": result["response"],
                        "thread_id": result["thread_id"],
                        "tool_calls_count": len(result["tool_calls"]),
                    },
                })

            except Exception as e:
                logger.error(f"WS agent error: {e}", exc_info=True)
                await websocket.send_json({
                    "type": "error",
                    "data": {"message": str(e)},
                })

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    finally:
        _active_websockets.discard(websocket)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  SPEECH ENDPOINTS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

async def _speech_consumer():
    """Background task to consume speech transcriptions and broadcast them."""
    logger.info("Speech consumer loop started")
    while True:
        try:
            text = await _speech_sensor.get()
            logger.info(f"Broadcasting transcription: {text}")
            disconnected = set()
            for ws in _active_websockets:
                try:
                    await ws.send_json({
                        "type": "speech_transcribed",
                        "data": {"text": text}
                    })
                except Exception:
                    disconnected.add(ws)
            for ws in disconnected:
                _active_websockets.discard(ws)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Speech consumer error: {e}")
            await asyncio.sleep(1)


@router.post("/speech/start", response_model=StatusResponse)
async def speech_start():
    """
    Start the background speech-to-text listener.

    Once started, the mic continuously listens for speech and
    transcribes it. Transcriptions are available via the speech queue.
    """
    global _speech_task
    if _speech_sensor.is_listening:
        return StatusResponse(status="already_listening", message="Mic is already active")

    await _speech_sensor.start()
    
    if _speech_task is None or _speech_task.done():
        _speech_task = asyncio.create_task(_speech_consumer())
        
    return StatusResponse(status="started", message="Mic is now listening")


@router.post("/speech/stop", response_model=StatusResponse)
async def speech_stop():
    """Stop the background speech-to-text listener."""
    global _speech_task
    if not _speech_sensor.is_listening:
        return StatusResponse(status="not_listening", message="Mic is not active")

    await _speech_sensor.stop()
    if _speech_task and not _speech_task.done():
        _speech_task.cancel()
        _speech_task = None
        
    return StatusResponse(status="stopped", message="Mic stopped")



@router.get("/speech/status")
async def speech_status():
    """Check whether the mic listener is currently active."""
    return {"listening": _speech_sensor.is_listening}


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  GRAPH VISUALIZATION
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get("/graph")
async def graph():
    """
    Return the LangGraph agent structure for frontend visualization.

    Returns nodes, edges, available tools, and the active model name.
    """
    return get_graph_structure()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  SESSION MANAGEMENT
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get("/sessions")
async def list_sessions():
    """List all historical session thread IDs."""
    sessions = get_sessions()
    return {"sessions": sessions}


@router.post("/sessions/new")
async def create_session():
    """
    Create a new conversation session.

    Returns a fresh thread_id that the frontend can use to
    start a new conversation with the agent.
    """
    thread_id = str(uuid.uuid4())
    logger.info(f"New session created: {thread_id}")
    return {"thread_id": thread_id}

