"""
LangGraph Agent — The brain of the AI Accessibility Assistant.

Builds a StateGraph with two nodes:
  1. agent  — calls ChatOllama (gemma4:31b-cloud) with tools bound
  2. tools  — ToolNode that executes whichever tool the LLM selected

The graph loops: agent → tools → agent → ... until the LLM stops calling tools.

Memory:
  - Session memory: Redis via langchain-redis (RedisChatMessageHistory)
  - Permanent memory: ChromaDB vector store (for future long-term recall)

This module exposes:
  - create_agent_graph()  — builds and compiles the LangGraph
  - run_agent()           — sends a message and returns the response
  - get_graph_structure() — returns node/edge data for frontend visualization
"""

import logging
import uuid
from typing import Annotated

from typing_extensions import TypedDict

# ─── LangChain / LangGraph imports ───────────────────────────────────
from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    SystemMessage,
)
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_chroma import Chroma
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
import sqlite3

# ─── Internal imports ────────────────────────────────────────────────
from backend.src.config import settings
from backend.src.agents.tools import ALL_TOOLS
from backend.src.agents.prompts import render_system_prompt, render_user_message


# ─── Module Logger ────────────────────────────────────────────────────
logger = logging.getLogger(__name__)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  STATE DEFINITION
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class AgentState(TypedDict):
    """
    The state object that flows through the LangGraph.

    Attributes:
        messages: The conversation history. The `add_messages` annotation
                  tells LangGraph to append new messages rather than replace.
    """
    messages: Annotated[list[BaseMessage], add_messages]


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  LLM & TOOLS SETUP
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _create_llm():
    """
    Initialize the ChatOllama LLM with tool-calling support.

    Uses the model specified in config (default: gemma4:31b-cloud).
    bind_tools() attaches the tool schemas so the model can call them.
    """
    llm = ChatOllama(
        model=settings.ollama_model,
        base_url=settings.ollama_base_url,
        temperature=0,  # deterministic for tool-calling reliability
    )
    # Bind all tools — the LLM receives their names and docstrings
    llm_with_tools = llm.bind_tools(ALL_TOOLS)
    logger.info(
        f"LLM initialized: model={settings.ollama_model}, "
        f"tools_bound={len(ALL_TOOLS)}"
    )
    return llm_with_tools


# ─── Cache the LLM instance (created once, reused) ──────────────────
_llm_with_tools = None


def _get_llm():
    """Get or create the cached LLM instance."""
    global _llm_with_tools
    if _llm_with_tools is None:
        _llm_with_tools = _create_llm()
    return _llm_with_tools


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  GRAPH NODES
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def agent_node(state: AgentState) -> dict:
    """
    The 'agent' node — invokes the LLM with the current conversation.

    The LLM reads all messages (including the system prompt and tool results)
    and decides whether to:
      a) Call a tool (returns an AIMessage with tool_calls)
      b) Respond with text (returns a plain AIMessage)

    Args:
        state: Current graph state containing the message history.

    Returns:
        Updated state with the LLM's response appended to messages.
    """
    llm = _get_llm()
    response = llm.invoke(state["messages"])
    logger.debug(
        f"Agent responded — tool_calls: {len(response.tool_calls) if response.tool_calls else 0}"
    )
    return {"messages": [response]}


# ─── The tool execution node ─────────────────────────────────────────
# ToolNode automatically executes the tool that the LLM requested
# and returns the result as a ToolMessage
_tool_node = ToolNode(ALL_TOOLS)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  GRAPH CONSTRUCTION
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# Graph builder instance will be cached and reused for compilation with the async checkpointer
_graph_builder = None

def get_graph_builder():
    """Builds and returns the uncompiled StateGraph builder."""
    global _graph_builder
    if _graph_builder is not None:
        return _graph_builder

    # ─── Build the graph ──────────────────────────────────────────────
    builder = StateGraph(AgentState)

    # ─── Add nodes ────────────────────────────────────────────────────
    builder.add_node("agent", agent_node)
    builder.add_node("tools", _tool_node)

    # ─── Add edges ────────────────────────────────────────────────────
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")

    _graph_builder = builder
    return _graph_builder


def create_agent_graph():
    """
    Build and compile the LangGraph StateGraph.

    Returns:
        Compiled LangGraph (without checkpointer).
    """
    builder = get_graph_builder()
    graph = builder.compile()
    logger.info("LangGraph agent compiled statically")
    return graph


# ─── Cached graph instance (without checkpointer, for utility use) ────
_graph = None

def _get_graph():
    """Get or create the cached graph instance."""
    global _graph
    if _graph is None:
        _graph = create_agent_graph()
    return _graph


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  SYSTEM PROMPT
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# Pre-render the system prompt with all tool names
_system_prompt = render_system_prompt(
    tool_names=[t.name for t in ALL_TOOLS]
)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  VECTOR STORE (Permanent Memory)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _create_vector_store():
    """
    Initialize the ChromaDB vector store with Ollama embeddings.

    This provides permanent memory — important interactions can be
    stored and retrieved across sessions using semantic search.
    """
    embeddings = OllamaEmbeddings(
        model=settings.ollama_embedding_model,
        base_url=settings.ollama_base_url,
    )
    vector_store = Chroma(
        collection_name="assistant_memory",
        embedding_function=embeddings,
        persist_directory=settings.chroma_persist_dir,
    )
    logger.info(
        f"ChromaDB vector store initialized at: {settings.chroma_persist_dir}"
    )
    return vector_store


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  PUBLIC API
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


async def run_agent(
    message: str,
    thread_id: str | None = None,
    source: str = "text",
) -> dict:
    """
    Send a message to the agent and get a response.

    This is the main entry point for the API layer. It:
      1. Wraps the user message with source metadata
      2. Invokes the LangGraph with session context (thread_id)
      3. Extracts the final text response and any tool call logs

    Args:
        message: The user's input text (typed or transcribed from speech).
        thread_id: Session identifier for conversation continuity.
                   If None, generates a new session ID.
        source: How the message was received — "text" or "speech".

    Returns:
        dict with keys:
            - "response": The agent's text response (str)
            - "tool_calls": List of tools that were called (list[dict])
            - "thread_id": The session ID used (str)
    """
    # ─── Generate thread_id if not provided ───────────────────────────
    if thread_id is None:
        thread_id = str(uuid.uuid4())

    # ─── Build the message with source metadata ──────────────────────
    user_content = render_user_message(message, source=source)

    # ─── Prepare input messages ───────────────────────────────────────
    # The system prompt is included as the first message
    input_messages = [
        SystemMessage(content=_system_prompt),
        HumanMessage(content=user_content),
    ]

    # ─── Configure the graph invocation with session thread ──────────
    config = {"configurable": {"thread_id": thread_id}}

    # ─── Invoke the graph with the Async Checkpointer ─────────────────
    logger.info(f"Agent invoked — thread: {thread_id}, source: {source}")
    
    async with AsyncSqliteSaver.from_conn_string(settings.sqlite_db_path) as saver:
        # Ensure the checkpoints schema is created in case this is a fresh DB
        await saver.setup()
        
        # Compile the pre-built graph structure with this active checkpointer
        graph = get_graph_builder().compile(checkpointer=saver)
        
        result = await graph.ainvoke(
            {"messages": input_messages},
            config=config,
        )

    # ─── Extract results ──────────────────────────────────────────────
    all_messages = result["messages"]

    # The last message is the agent's final text response
    final_message = all_messages[-1]
    response_text = final_message.content if hasattr(final_message, "content") else str(final_message)

    # Collect all tool calls from the conversation
    tool_calls_log = []
    for msg in all_messages:
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for tc in msg.tool_calls:
                tool_calls_log.append({
                    "tool": tc.get("name", "unknown"),
                    "args": tc.get("args", {}),
                })
        # Also collect tool results
        if msg.type == "tool":
            tool_calls_log.append({
                "tool": msg.name,
                "result": msg.content,
            })

    logger.info(
        f"Agent completed — tools_called: {len(tool_calls_log)}, "
        f"response_length: {len(response_text)}"
    )

    return {
        "response": response_text,
        "tool_calls": tool_calls_log,
        "thread_id": thread_id,
    }


def get_graph_structure() -> dict:
    """
    Return the LangGraph structure as a JSON-serializable dict.

    Used by the frontend GraphView component to visualize the
    agent's decision-making flow (nodes and edges).

    Returns:
        dict with "nodes" and "edges" keys.
    """
    return {
        "nodes": [
            {"id": "start", "label": "START", "type": "input"},
            {"id": "agent", "label": "Agent (LLM)", "type": "process"},
            {"id": "tools", "label": "Tool Executor", "type": "process"},
            {"id": "end", "label": "END", "type": "output"},
        ],
        "edges": [
            {"from": "start", "to": "agent", "label": ""},
            {"from": "agent", "to": "tools", "label": "has tool calls"},
            {"from": "agent", "to": "end", "label": "no tool calls"},
            {"from": "tools", "to": "agent", "label": "tool result"},
        ],
        "tools": [t.name for t in ALL_TOOLS],
        "model": settings.ollama_model,
    }


def get_sessions() -> list[str]:
    """
    Retrieve a list of all historical thread_ids from the SQLite database.
    """
    try:
        with sqlite3.connect(settings.sqlite_db_path) as conn:
            cursor = conn.cursor()
            # The checkpoints table is created by SqliteSaver
            cursor.execute("SELECT DISTINCT thread_id FROM checkpoints ORDER BY thread_id DESC")
            rows = cursor.fetchall()
            return [row[0] for row in rows]
    except Exception as e:
        logger.error(f"Error fetching sessions: {e}")
        return []
