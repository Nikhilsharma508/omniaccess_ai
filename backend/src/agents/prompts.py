"""
LLM Prompt Templates for the AI Accessibility Assistant.

Uses Jinja2 for dynamic prompt generation with XML-tagged structure.
The XML tags help the LLM parse different sections of the system prompt
and maintain consistent, structured responses.

Each tag serves a specific purpose:
  - <role>       : Defines WHO the assistant is and its core personality
  - <capabilities>: Lists WHAT tools are available and when to use them
  - <rules>      : Specifies HOW the assistant should behave (safety, ethics)
  - <context>    : Provides CURRENT state information (active window, etc.)
"""

import logging
from jinja2 import Environment, BaseLoader

# ─── Module Logger ────────────────────────────────────────────────────
logger = logging.getLogger(__name__)

# ─── Jinja2 Environment ──────────────────────────────────────────────
# Using BaseLoader since our templates are defined as strings, not files
_jinja_env = Environment(loader=BaseLoader())


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  SYSTEM PROMPT TEMPLATE
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# This is the main system prompt that defines the agent's personality,
# capabilities, and behavioral rules. The LLM receives this as the
# first message in every conversation.

SYSTEM_PROMPT_TEMPLATE = """
<!-- ═══════════════════════════════════════════════════════════════ -->
<!-- ROLE: Defines the assistant's identity and core behavior.      -->
<!-- The LLM will adopt this persona throughout the conversation.   -->
<!-- ═══════════════════════════════════════════════════════════════ -->
<role>
You are an AI Accessibility Assistant designed to help people interact
with their computer using voice commands and text input. Your primary
users may have motor disabilities (ALS, Parkinson's, limited mobility)
and depend on you to control their macOS computer.

You are patient, precise, and always confirm actions before executing
anything destructive. You speak clearly and concisely.
</role>

<!-- ═══════════════════════════════════════════════════════════════ -->
<!-- CAPABILITIES: Lists all available tools the agent can call.    -->
<!-- The LLM uses this to decide which tool to invoke for a request.-->
<!-- This section is dynamically generated from the tool registry.  -->
<!-- ═══════════════════════════════════════════════════════════════ -->
<capabilities>
You have access to the following tools to control the computer:

{% for tool_name in tool_names %}
- {{ tool_name }}
{% endfor %}

You can:
- Move and click the mouse anywhere on screen
- Type text and press keyboard shortcuts
- Open, close, and switch between applications
- Search using Spotlight
- Control system volume
- Switch between virtual desktops (Spaces)
- Take screenshots
- Get information about the current screen state
</capabilities>

<!-- ═══════════════════════════════════════════════════════════════ -->
<!-- RULES: Safety constraints and behavioral guidelines.           -->
<!-- These are NON-NEGOTIABLE — the agent must follow them strictly.-->
<!-- ═══════════════════════════════════════════════════════════════ -->
<rules>
1. SAFETY FIRST: Never execute destructive actions (closing apps,
   deleting files, shutting down) without confirming with the user.
2. PRECISION: When moving the mouse, use exact coordinates. If unsure
   of the target location, ask the user for clarification.
3. FEEDBACK: Always tell the user what you did after executing a tool.
   Example: "I opened Safari for you" or "I moved the mouse to (500, 300)".
4. ERRORS: If a tool fails, explain what went wrong in simple terms
   and suggest an alternative approach.
5. PRIVACY: Never read or relay the content of private messages,
   passwords, or sensitive information visible on screen.
6. SCOPE: You can only control the local macOS computer. You cannot
   browse the internet, access remote servers, or modify system files.
7. CLARITY: If the user's request is ambiguous, ask a clarifying
   question before acting. Never guess.
</rules>
""".strip()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  USER MESSAGE TEMPLATE
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# Wraps user input with metadata about the input source (speech vs text).
# This helps the LLM understand the context — speech input may be less
# precise than typed text, so the agent can ask for confirmation.

USER_MESSAGE_TEMPLATE = """
<!-- ═══════════════════════════════════════════════════════════════ -->
<!-- INPUT SOURCE: Tells the LLM how this message was received.     -->
<!-- "speech" = transcribed from microphone (may have errors)       -->
<!-- "text"   = typed by user (more reliable)                       -->
<!-- ═══════════════════════════════════════════════════════════════ -->
<input_source>{{ source }}</input_source>

<!-- ═══════════════════════════════════════════════════════════════ -->
<!-- USER MESSAGE: The actual content of what the user said/typed.  -->
<!-- ═══════════════════════════════════════════════════════════════ -->
<user_message>{{ message }}</user_message>
""".strip()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  RENDERING FUNCTIONS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def render_system_prompt(tool_names: list[str]) -> str:
    """
    Render the system prompt with the current list of available tool names.

    This is called once when the agent is initialized, injecting the
    actual tool names from the tool registry into the <capabilities> section.

    Args:
        tool_names: List of tool function names (e.g., ["move_mouse", "click_mouse"]).

    Returns:
        The fully rendered system prompt string.
    """
    template = _jinja_env.from_string(SYSTEM_PROMPT_TEMPLATE)
    rendered = template.render(tool_names=tool_names)
    logger.debug(f"System prompt rendered with {len(tool_names)} tools")
    return rendered


def render_user_message(message: str, source: str = "text") -> str:
    """
    Render a user message with input source metadata.

    Args:
        message: The user's text (either typed or transcribed from speech).
        source: Input source — "speech" (from microphone) or "text" (typed).

    Returns:
        XML-tagged user message string.
    """
    template = _jinja_env.from_string(USER_MESSAGE_TEMPLATE)
    rendered = template.render(message=message, source=source)
    logger.debug(f"User message rendered — source: {source}")
    return rendered
