"""
macOS AI Accessibility Assistant — Backend Package.

Actuators + sensors + executor. No LLM in the loop.

# TODO: LLM integration needs to be added later.
# When re-adding LLM, restore:
#   - models.py: Pydantic v2 data contracts (UIElement, ScreenState, Action, Plan,
#     ActionResult, AgentState, WebSocketEvent, PastPlan, RetrievalResult)
#   - workflow.py: LangGraph StateGraph with sense → plan → execute → verify loop
"""
