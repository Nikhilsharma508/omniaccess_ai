# macOS AI Accessibility Assistant — Agent Implementation Prompt

> **How to read this document**
> This is a prompt for an autonomous coding agent. It describes *what each component must do*, *what it receives*, *what it must produce*, and *how components connect* — without prescribing class names, method signatures, or internal structure. Design those yourself as you implement. Where a technology is specified, use exactly that. Where behaviour is described, implement it however makes the code clearest and most maintainable.

---

## 1. Project Goal

Build a **voice-controlled macOS desktop assistant** that listens for spoken commands, understands the current screen state using macOS Accessibility APIs, plans and executes multi-step GUI interactions (click, scroll, launch apps, navigate menus), and streams real-time progress to a React frontend over WebSocket.

The assistant can work locally or with cloud LLMs. Cloud usage is configured via `.env`. All sensitive config lives in `.env` — never hardcoded.

---

## 2. Technology Stack

| Concern | Technology |
|---|---|
| Agent orchestration | `langgraph` (StateGraph with typed state) |
| Data contracts | `pydantic` v2 (all inter-component data shapes) |
| Prompt templates | `jinja2` (all prompts are `.j2` files, never f-strings) |
| LLM + embeddings | `langchain_ollama` (`OllamaLLM` and `OllamaEmbeddings`) |
| Speech input | `speech_recognition` (Google backend by default) |
| AX tree reading | `pyobjc` + `ApplicationServices` framework |
| Mouse/keyboard | `pyautogui`, `pynput`, `Quartz` (CGEvent) |
| Screenshot | `Quartz.CGWindowListCreateImage` + `mss` |
| Vision fallback | Ollama multimodal model (same Ollama instance, different model) |
| Vector store / RAG | `chromadb` (local persistent client) |
| Session persistence | `sqlite3` (Python built-in) |
| Response / state cache | `diskcache` |
| API layer | `fastapi` + `uvicorn` (REST + WebSocket) |
| Logging | Python `logging` module, written to `logs/` directory |
| Config loading | `pydantic-settings` (`BaseSettings` reading from `.env`) |

---

## 3. Directory Structure

```
.env                              # All environment variables (see Section 4)
backend/
├── main.py                      # Entry point: starts FastAPI server and background listener
├── workflow.py                  # ★ THE LANGGRAPH GRAPH — all nodes, edges, and state live here.
│                                #   To change architecture, agent logic, or execution order,
│                                #   edit ONLY this file.
│
├── config/
│   ├── settings.py              # Pydantic BaseSettings — loads and validates .env
│   └── prompts/                 # Jinja2 template files (.j2), one per LLM interaction
│       ├── understand.j2        # Prompt: transcript + screen context → structured plan
│       ├── vision.j2            # Prompt: screenshot → list of UI elements with coordinates
│       └── verify.j2            # Prompt: before/after screen states → did action succeed?
│
├── sensors/
│   ├── speech_adapter.py        # ALL speech input logic lives here. Swap STT engine by editing only this file.
│   ├── screen_sensor.py         # Reads macOS AX tree → structured UI element list
│   └── vision_sensor.py        # Screenshot capture + Ollama vision fallback
│
├── actuators/
│   ├── ax_actuator.py           # Performs actions via AX API (AXPress, AXShowMenu, etc.)
│   ├── mouse_actuator.py        # Performs actions via pyautogui / pynput / Quartz CGEvent
│   └── shell_actuator.py        # Launches apps, runs subprocess commands
│
├── planner/
│   └── planner.py               # Builds and renders Jinja2 prompts, calls langchain_ollama, parses response
│
├── rag/
│   ├── store.py                 # ChromaDB client setup and collection definitions
│   ├── indexer.py               # Writes to ChromaDB: plans, UI descriptions, session summaries
│   └── retriever.py             # Queries ChromaDB: fetch relevant context before planning
│
├── memory/
│   ├── session.py               # SQLite: create, read, update, close sessions across restarts
│   └── cache.py                 # diskcache: cache LLM responses and screen states by key
│
├── api/
│   ├── server.py                # FastAPI app: REST endpoints + WebSocket manager
│   └── events.py                # Typed event models (Pydantic) for WebSocket messages
│
├── tools/                       # LangGraph tool nodes — one file per tool
│   ├── launch_app.py
│   ├── click_element.py
│   ├── right_click.py
│   ├── scroll.py
│   ├── type_text.py
│   └── wait_for_element.py
│
├── utils/
│   ├── permissions.py           # Check and request macOS Accessibility permissions
│   └── logging_setup.py         # Configure root logger, set log file path from settings
│
└── tests/
    ├── test_sensors.py
    ├── test_actuators.py
    ├── test_workflow.py
    └── test_rag.py
```

---

## 4. Environment Variables (`.env`)

Every tuneable value lives here. The agent must never hardcode any of these. Use `pydantic-settings` `BaseSettings` in `config/settings.py` to load and validate them. Document each variable with a comment in `.env`.

```dotenv
# ── LLM ──────────────────────────────────────────────────────────────
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gemma4:31b-cloud                  # Model for text planning
OLLAMA_VISION_MODEL=gemma4:31b-cloud              # Multimodal model for vision fallback
OLLAMA_EMBEDDING_MODEL=qwen3-embedding:0.6b

# ── RAG / ChromaDB ───────────────────────────────────────────────────
CHROMA_PERSIST_DIR=./data/chromadb
CHROMA_COLLECTION_PLANS=action_plans
CHROMA_COLLECTION_UI=ui_elements
CHROMA_COLLECTION_SESSIONS=session_summaries

# ── Session / Cache ──────────────────────────────────────────────────
SQLITE_DB_PATH=./data/sessions.db
DISKCACHE_DIR=./data/cache
CACHE_LLM_TTL_SECONDS=3600            # LLM response cache TTL
CACHE_SCREEN_TTL_SECONDS=5            # Screen state cache TTL

# ── Speech ───────────────────────────────────────────────────────────
SPEECH_LANGUAGE=en-US
SPEECH_ENERGY_THRESHOLD=300
SPEECH_PAUSE_THRESHOLD=0.8

# ── API ──────────────────────────────────────────────────────────────
API_HOST=0.0.0.0
API_PORT=8000

# ── Logging ──────────────────────────────────────────────────────────
LOG_DIR=./logs
LOG_LEVEL=INFO                        # DEBUG | INFO | WARNING | ERROR

# ── Workflow ─────────────────────────────────────────────────────────
MAX_PLAN_STEPS=15
MAX_RETRY_PER_STEP=3
AX_FALLBACK_TO_VISION=true
```

---

## 5. Data Contracts (Pydantic Models)

Define all of the following as Pydantic v2 models. These are the shared language between every component. Place them in `config/settings.py` or a dedicated `models.py` at the root of `backend/`. Every component imports from this shared location — no local model redefinitions.

### 5.1 UI Element
Represents a single interactive element on screen. Produced by the screen sensor or vision fallback.

Fields required: unique identifier, human-readable label, UI role (button / text field / menu / checkbox / etc.), bounding box (x, y, width, height), whether it is currently enabled, and an optional reference to the raw `AXUIElement` object for direct AX actions. The `AXUIElement` reference must be stored as an opaque Python object (not serialised to JSON).

### 5.2 Screen State
A snapshot of the current screen. Produced by `screen_sensor.py` or `vision_sensor.py`.

Fields required: timestamp, name of the frontmost application, window title, list of `UIElement` objects, and optionally raw screenshot bytes. Must include a field indicating whether the state was produced by AX parsing or vision fallback, so downstream components can adjust behaviour.

### 5.3 Action
A single step in a plan. Fields required: the tool name to call (must match a registered tool in `tools/`), a dictionary of arguments, and an optional human-readable description of what this step does (used for WebSocket progress updates).

### 5.4 Plan
A sequence of `Action` objects. Also includes the raw LLM response for debugging, the session ID it belongs to, and a plain-English summary of what the overall plan will do.

### 5.5 Action Result
Produced after each action executes. Fields required: whether it succeeded (bool), the action that was attempted, a human-readable message, and an optional updated `ScreenState` captured after the action.

### 5.6 Agent State (LangGraph)
This is the typed state dict passed between LangGraph nodes in `workflow.py`. It must contain: the original transcript, the current `Plan` (may be None before planning), the current `ScreenState` (may be None), the index of the step currently being executed, accumulated `ActionResult` objects, the session ID, any error messages, and a flag for whether the user has requested a stop.

### 5.7 WebSocket Event
Typed event sent to the frontend. Fields required: event type (enum: `LISTENING`, `TRANSCRIBED`, `PLANNING`, `STEP_START`, `STEP_DONE`, `STEP_FAILED`, `DONE`, `ERROR`), a human-readable message, optional payload (current step, progress percentage, error detail).

---

## 6. Workflow (`workflow.py`) — The Single Source of Architectural Truth

This file defines the entire LangGraph `StateGraph`. **All agent logic, node ordering, conditional branching, and retry behaviour lives here and only here.** If the architecture needs to change — different node order, new fallback strategy, adding a verification step — this is the only file that changes.

### 6.1 Nodes

Define the following nodes. Each node is a Python function that receives the current `AgentState` and returns a partial state update (dict).

**`listen`**
- Calls `speech_adapter.py` to block until a complete spoken command is captured.
- Emits a `LISTENING` WebSocket event before blocking, then `TRANSCRIBED` once text is received.
- Returns: updated state with `transcript` populated.

**`sense`**
- Calls `screen_sensor.py` to capture the current AX UI tree.
- Checks the cache (`cache.py`) first; if a fresh snapshot exists (within `CACHE_SCREEN_TTL_SECONDS`), uses that.
- If AX returns fewer than 3 elements and `AX_FALLBACK_TO_VISION` is true, delegates to `vision_sensor.py` instead.
- Returns: updated state with `screen_state` populated.

**`retrieve`**
- Before planning, queries ChromaDB (`retriever.py`) for:
  1. Past successful plans for semantically similar tasks.
  2. Known UI element descriptions for the current frontmost app.
- Injects retrieved context into the agent state so the planner can use it.
- If no relevant results are found (similarity below threshold), proceeds with empty context.

**`plan`**
- Renders the `understand.j2` Jinja2 template with: transcript, screen state summary, retrieved RAG context, list of available tool names and their descriptions.
- Checks the LLM response cache (`cache.py`) using a hash of the template render output as the key.
- If cache miss: calls the `langchain_ollama` LLM via `planner.py`, stores response in cache.
- Parses the LLM response into a `Plan` object (Pydantic validation). If parsing fails, retries up to 2 times with a clarification prompt before raising an error.
- Emits a `PLANNING` WebSocket event with the plain-English plan summary.
- Returns: updated state with `plan` populated, `current_step_index` set to 0.

**`execute`**
- Reads `state.plan.steps[state.current_step_index]`.
- Emits a `STEP_START` WebSocket event with the step description.
- Routes to the correct tool in `tools/` by matching `action.tool` to the registered tool name.
- The tool internally decides whether to use `ax_actuator.py` or `mouse_actuator.py` based on whether a valid `AXUIElement` reference is available in the targeted `UIElement`.
- Returns: updated state with the `ActionResult` appended, `current_step_index` incremented.

**`verify`**
- Waits a short configurable delay for the UI to settle.
- Calls `sense` again to get fresh `ScreenState`.
- Optionally: if the previous action result reported failure, renders `verify.j2` and asks the LLM whether the action appears to have succeeded based on before/after screen state.
- Emits `STEP_DONE` or `STEP_FAILED` WebSocket events.
- Returns: updated state with refreshed `screen_state` and result status.

**`index`**
- Runs after the entire plan completes successfully.
- Calls `indexer.py` to store the completed plan and its outcome in ChromaDB for future retrieval.
- Saves a session summary to SQLite via `session.py`.

**`respond`**
- Emits a `DONE` WebSocket event with a plain-English summary of what was accomplished.
- Optionally uses macOS `say` command (via `shell_actuator.py`) for TTS feedback if configured.

**`handle_error`**
- Catches any node failure.
- Emits an `ERROR` WebSocket event.
- Logs the full error with traceback.
- Saves the failed session to SQLite so it can be reviewed.

### 6.2 Edges

Define edges as follows:

```
START → listen → sense → retrieve → plan → execute → verify
                                              ↑           |
                                              |    [if more steps remain]
                                              └───────────┘
                                                          |
                                               [if all steps done]
                                                          ↓
                                                       index → respond → END

Any node → [on exception] → handle_error → END
```

Use a conditional edge after `verify` that checks:
- If `current_step_index < len(plan.steps)` and retry count is within `MAX_RETRY_PER_STEP`: go back to `execute`.
- If a step has failed `MAX_RETRY_PER_STEP` times: go to `handle_error`.
- If all steps are done: go to `index`.

Use LangGraph's built-in `MemorySaver` checkpointer backed by SQLite so the graph state persists across restarts.

---

## 7. Sensors

### 7.1 `sensors/speech_adapter.py`

All speech input logic lives exclusively in this file. Swapping to a different STT engine (Vosk, Whisper, Deepgram) means editing only this file, nothing else.

**What it must do:**
- Use `speech_recognition` with the Google backend as default.
- Expose a single function that blocks until a complete utterance is captured from the microphone, then returns the transcript as a plain string.
- On network error or unintelligible audio, raise a typed exception that the workflow's `handle_error` node can catch and emit to the user as a friendly message.
- Read microphone sensitivity settings from `SPEECH_ENERGY_THRESHOLD`, `SPEECH_PAUSE_THRESHOLD`, and `SPEECH_LANGUAGE` from `.env`.

### 7.2 `sensors/screen_sensor.py`

**What it must do:**
- Use `pyobjc` with `ApplicationServices` to get the frontmost application via `NSWorkspace.sharedWorkspace().frontmostApplication()`.
- Get the application's root `AXUIElement` and recursively traverse its children.
- Filter to only elements with interactive roles: buttons, text fields, menus, menu items, checkboxes, radio buttons, sliders, links.
- For each element, extract: `AXTitle` or `AXDescription` as label, `AXRole` as role, position and size from `AXFrame`, `AXEnabled` state.
- Store the raw `AXUIElement` reference in the `UIElement` model's opaque field.
- Return a fully populated `ScreenState` with `source = "ax"`.
- On AX permission denied, call `utils/permissions.py` to guide the user, then raise an exception.
- Log element counts at DEBUG level after each parse.

### 7.3 `sensors/vision_sensor.py`

**What it must do:**
- Capture a screenshot using both `Quartz.CGWindowListCreateImage` (for the full composited desktop) and `mss` (as a faster fallback for the active window only). Prefer Quartz; use `mss` if Quartz returns an empty image.
- Convert the screenshot to JPEG bytes (balance quality vs. size for LLM upload).
- Render the `vision.j2` Jinja2 template, which instructs the multimodal LLM to list all visible interactive elements with their approximate bounding boxes in a structured JSON format.
- Send the screenshot + rendered prompt to `langchain_ollama` using `OLLAMA_VISION_MODEL`.
- Parse the response into a list of `UIElement` objects (coordinates only, no `AXUIElement` reference).
- Return a `ScreenState` with `source = "vision"`.

---

## 8. Actuators

### 8.1 `actuators/ax_actuator.py`

**What it must do:**
- Accept a `UIElement` that has a valid `AXUIElement` reference.
- Perform actions by calling `AXUIElementPerformAction` with the appropriate AX action constant (e.g., `kAXPressAction` for click, `kAXShowMenuAction` for menus).
- For text fields, set `AXValue` directly rather than simulating keypresses.
- Return success/failure as a bool with a human-readable reason on failure.
- Never use coordinate-based clicking; if the `AXUIElement` reference is missing, raise an exception and let the caller fall back to `mouse_actuator.py`.

### 8.2 `actuators/mouse_actuator.py`

**What it must do:**
- Accept a bounding box (x, y, width, height) and an action type (click, right-click, double-click, move, scroll).
- Compute the centre of the bounding box and perform the action there.
- Use `pyautogui` for high-level convenience (click, scroll, move with human-like motion using `pyautogui.FAILSAFE = True`).
- Use `pynput` for listening to keyboard/mouse events (used in `wait_for_element` tool to detect user interruption).
- Use `Quartz CGEvent` for low-level mouse events when `pyautogui` fails on certain system-owned UI (e.g., dock, menu bar).
- Add a small configurable delay after each action for UI to respond.

### 8.3 `actuators/shell_actuator.py`

**What it must do:**
- Launch applications by name using `subprocess` with the macOS `open -a` command.
- Execute TTS using `subprocess` with the macOS `say` command.
- Run arbitrary shell commands in a sandboxed way (timeout enforced, stderr captured and logged).

---

## 9. Planner (`planner/planner.py`)

**What it must do:**
- Accept a Jinja2 template name, a dict of template variables, and optionally a cached response key.
- Load and render the `.j2` template from `config/prompts/`.
- Call the LLM via `langchain_ollama.OllamaLLM` configured with `OLLAMA_MODEL` and `OLLAMA_BASE_URL` from settings.
- Parse the LLM's response into the appropriate Pydantic model (the caller specifies the expected output model).
- If the response is not valid JSON or fails Pydantic validation, retry the call up to 2 times with an appended clarification note in the prompt.
- Log the full rendered prompt and raw response at DEBUG level.
- Expose a separate embedding function using `langchain_ollama.OllamaEmbeddings` with `OLLAMA_EMBEDDING_MODEL`. This is used by the RAG layer — not the planning loop.

---

## 10. RAG System (`rag/`)

The RAG system gives the assistant persistent memory across sessions. It stores three types of knowledge in ChromaDB and retrieves relevant context before every planning step.

### Collections

**`action_plans` collection** — stores completed, successful plans.
- Document: plain-English description of what the user asked (the original transcript).
- Embedding: embed the transcript using `OllamaEmbeddings`.
- Metadata stored alongside: the structured plan (JSON), the application that was frontmost, timestamp, session ID.
- Retrieved when: before planning, to find past plans for similar tasks. Inject the top-k results as examples in the `understand.j2` prompt.

**`ui_elements` collection** — stores UI element descriptions per application.
- Document: label + role of a UI element.
- Metadata: application name, window title, last seen timestamp, typical position.
- Retrieved when: during `sense` step, to enrich sparse AX results with historically observed elements for the same app.

**`session_summaries` collection** — stores a summary of each completed session.
- Document: a 2–3 sentence summary of what the session accomplished.
- Metadata: session ID, start/end time, number of steps, success/failure.
- Used for: long-term memory (not retrieval in the hot path, but available for a future "what did I do last time?" feature).

### `rag/store.py`

Initialise the ChromaDB persistent client using `CHROMA_PERSIST_DIR` from `.env`. Create or get each collection by name. Use `OllamaEmbeddings` as the embedding function. Expose the three collection objects for use by `indexer.py` and `retriever.py`. This file must be importable without side effects — do not auto-connect on import.

### `rag/indexer.py`

Accepts a completed plan and its result, builds documents and metadata from them, and upserts them into the appropriate ChromaDB collections. Called by the `index` workflow node. Must deduplicate on session ID to avoid double-indexing on retry.

### `rag/retriever.py`

Accepts a query string (the transcript) and the current frontmost app name. Queries `action_plans` and `ui_elements` collections. Returns a structured retrieval result (Pydantic model) containing: a list of past plans (up to 3, above a similarity threshold), and a list of known UI elements for the current app (up to 10). The planner uses this to populate the `understand.j2` template context.

---

## 11. Memory

### `memory/session.py`

**What it must do:**
- Maintain a SQLite database at `SQLITE_DB_PATH`.
- On startup, create the sessions table if it does not exist. Schema: `session_id` (UUID, primary key), `created_at`, `updated_at`, `transcript`, `status` (running / completed / failed), `steps_completed`, `steps_total`, `error_message`.
- Expose functions to: create a new session, update its status after each step, mark it complete or failed, and retrieve sessions by ID or date range.
- All operations must be safe for concurrent access (use `check_same_thread=False` with serialised writes).
- This data persists across restarts — the LangGraph `MemorySaver` checkpointer uses this same SQLite file via `langgraph-checkpoint-sqlite`.

### `memory/cache.py`

**What it must do:**
- Use `diskcache.Cache` stored at `DISKCACHE_DIR`.
- Expose two namespaced caches: one for LLM responses (TTL from `CACHE_LLM_TTL_SECONDS`) and one for screen states (TTL from `CACHE_SCREEN_TTL_SECONDS`).
- Cache keys for LLM responses: SHA-256 hash of the fully rendered prompt string.
- Cache keys for screen states: `"screen:{app_name}:{timestamp_bucket}"` where `timestamp_bucket` is the current epoch floored to `CACHE_SCREEN_TTL_SECONDS`.
- On cache read failure or corruption, log a warning and return None (never raise to the caller).

---

## 12. API Layer

### `api/server.py`

**What it must do:**
- Create a FastAPI app.
- Mount a CORS middleware permitting the React frontend origin.
- Expose the following REST endpoints:
  - `POST /start` — start the listening loop (spawns the LangGraph workflow in a background task).
  - `POST /stop` — set a stop flag in agent state; workflow exits gracefully after the current step.
  - `POST /command` — manually inject a transcript string, bypassing speech input; useful for testing.
  - `GET /status` — returns current session status (running/idle/error) and the current step description.
  - `GET /sessions` — returns the last N sessions from SQLite.
  - `GET /sessions/{session_id}` — returns full details of a session.
- Expose a `GET /ws` WebSocket endpoint that the frontend connects to. All `WebSocketEvent` objects emitted during a run are broadcast to all connected clients.
- Handle multiple simultaneous WebSocket connections (use a connection manager with a set of active connections).

### `api/events.py`

Define all `WebSocketEvent` types as Pydantic models. The frontend should be able to rely on these shapes without breaking. All events have: `type` (string enum), `timestamp` (ISO 8601), `session_id` (str), `message` (str). Some events have additional fields:
- `STEP_START` / `STEP_DONE` / `STEP_FAILED`: also include `step_index`, `step_total`, `tool_name`.
- `ERROR`: also includes `error_detail` (stack trace at DEBUG level, redacted at INFO).
- `TRANSCRIBED`: also includes `transcript`.

---

## 13. Tools (`tools/`)

Each file in `tools/` defines one tool as a LangGraph-compatible function decorated with `@tool` from `langchain_core.tools`. Each tool:
- Has a clear docstring describing what it does and what arguments it accepts (the LLM reads these docstrings to know which tool to call).
- Accepts typed arguments (Pydantic model or typed kwargs).
- Uses the injected `ScreenState` and actuators to do its work.
- Returns a plain string result (success message or error message). The workflow parses this into an `ActionResult`.
- Logs its arguments and result at DEBUG level.

Tools to implement:

| Tool name | What it does |
|---|---|
| `launch_app` | Opens a macOS app by name using `shell_actuator` |
| `click_element` | Finds a UI element by label/role in `ScreenState`, clicks it via AX first, falls back to mouse coordinates |
| `right_click` | Same as `click_element` but right-click |
| `scroll` | Scrolls a region on screen in a given direction by a given amount |
| `type_text` | Types text into the focused element (for future use; implement but keep disabled by default) |
| `wait_for_element` | Polls the AX tree until an element with a given label/role appears or timeout is reached |

---

## 14. Utilities

### `utils/permissions.py`

Check whether macOS Accessibility permission has been granted using `AXIsProcessTrusted()`. If not, print a clear user-facing message with instructions to open System Settings → Privacy & Security → Accessibility and add the app. Optionally open the settings pane using `subprocess` and `open` command. This must be called at startup before any AX operation is attempted.

### `utils/logging_setup.py`

Configure the root Python logger on startup:
- Create the `LOG_DIR` directory if it does not exist.
- Write logs to `{LOG_DIR}/assistant_{date}.log` (rotate daily).
- Also stream logs to stdout.
- Format: `%(asctime)s | %(levelname)s | %(name)s | %(message)s`.
- Set level from `LOG_LEVEL` in `.env`.
- Each module should get its own named logger via `logging.getLogger(__name__)` — never use the root logger directly in component code.

---

## 15. Prompt Templates (`config/prompts/`)

All prompts are Jinja2 templates. Never put prompt text in Python code. Templates receive a context dict from the planner. Write them to produce output the LLM can return as clean JSON that Pydantic can parse directly.

### `understand.j2`
Receives: `transcript`, `available_tools` (list of tool names + docstrings), `screen_summary` (text summary of visible UI elements), `past_plans` (list of similar past plans from RAG, may be empty), `known_ui_elements` (list of known elements for this app from RAG, may be empty).

Must instruct the LLM to: reason step by step about what the user wants, then output a JSON object containing a `summary` string and a `steps` array where each step has `tool` and `args`. No markdown fences in output. No explanation outside the JSON.

### `vision.j2`
Receives: `app_name`, `window_title`.

Must instruct the multimodal LLM to analyse the attached screenshot and return a JSON array of UI elements, each with: `label`, `role`, `x`, `y`, `width`, `height`. Elements must be interactive. No markdown fences.

### `verify.j2`
Receives: `action_description`, `before_elements` (list of element labels), `after_elements` (list of element labels).

Must instruct the LLM to compare before and after state and return a JSON object with `success` (bool) and `reason` (string).

---

## 16. `main.py` — Entry Point

On startup:
1. Load settings via `config/settings.py`.
2. Call `utils/logging_setup.py` to configure logging.
3. Call `utils/permissions.py` to verify macOS Accessibility access.
4. Initialise the ChromaDB store (`rag/store.py`).
5. Initialise the SQLite session store (`memory/session.py`).
6. Initialise the diskcache (`memory/cache.py`).
7. Compile the LangGraph workflow from `workflow.py` with the SQLite-backed `MemorySaver` checkpointer.
8. Start the FastAPI app using `uvicorn` with host/port from settings. The WebSocket manager is shared between the API and the workflow via a singleton pattern.

The speech listening loop runs as a background asyncio task: it calls `speech_adapter.py`, then triggers the LangGraph workflow with the transcript, then loops back to listening. The loop stops when the `/stop` endpoint is called.

---

## 17. Implementation Phases

Work through these phases in order. Do not move to the next phase until the current one is tested and working.

**Phase 1 — Skeleton**
Set up the directory structure, install all dependencies, create `.env` with all variables, implement `config/settings.py`, implement `utils/logging_setup.py`, and confirm that `main.py` starts without errors (even with stub implementations).

**Phase 2 — Sensors**
Implement `speech_adapter.py` and `screen_sensor.py`. Test independently: print a transcript and print the list of UI elements from the frontmost app. Confirm AX permission flow works.

**Phase 3 — Actuators**
Implement `ax_actuator.py`, `mouse_actuator.py`, and `shell_actuator.py`. Test independently: launch an app, click a button by AX reference, click a coordinate. Confirm `pyautogui` failsafe and Quartz fallback work.

**Phase 4 — Planner + Prompts**
Implement `planner.py` and all three `.j2` templates. Test: send a hardcoded transcript and screen state, confirm structured JSON plan comes back and parses cleanly into Pydantic models.

**Phase 5 — Workflow**
Implement `workflow.py` with all nodes and edges. Wire together the planner, sensors, and actuators. Test end-to-end without RAG: speak a command, get a plan, execute it, observe the result.

**Phase 6 — Memory + Cache**
Implement `memory/session.py` and `memory/cache.py`. Confirm sessions persist across restarts (kill and re-run the process mid-session using checkpointing).

**Phase 7 — RAG**
Implement `rag/store.py`, `rag/indexer.py`, and `rag/retriever.py`. Run several commands and confirm that past plans are being stored and retrieved as relevant context on subsequent similar commands.

**Phase 8 — Vision Fallback**
Implement `vision_sensor.py`. Test on an app that has no AX tree (e.g., a game or Canvas-based app). Confirm elements are detected and actions can be performed on coordinates.

**Phase 9 — API Layer**
Implement `api/server.py` and `api/events.py`. Test the WebSocket stream from a browser console or `wscat`. Confirm REST endpoints return correct data.

**Phase 10 — Tools Expansion + Hardening**
Add remaining tools. Add integration tests. Add error handling for every known failure mode (element not found, AX permission revoked mid-run, Ollama server offline, ChromaDB write failure). Add `--debug` flag to `main.py` that sets `LOG_LEVEL=DEBUG`.

---

## 18. General Code Standards

- All Python files must use type hints throughout. No `Any` unless unavoidable (document why).
- Every public function must have a docstring describing: what it does, parameters, return value, and what exceptions it may raise.
- Imports: standard library first, then third-party, then internal. Sorted alphabetically within each group.
- Never `print()` in component code — use `logging.getLogger(__name__)`.
- Never catch bare `except Exception` silently — always log the exception with traceback at ERROR level.
- Every file that touches macOS APIs must handle the case where the API is unavailable (import error or permission denied) gracefully with a clear log message.
- No business logic in `main.py` or `api/server.py` — those files only wire things together.
- Configuration is read once at startup via `settings.py` and passed down — never read `os.environ` directly inside component code.