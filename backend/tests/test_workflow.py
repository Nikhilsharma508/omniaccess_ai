"""
Tests for the LangGraph workflow and planner.

Uses mocks for LLM calls, sensors, and actuators to test the
graph structure and node logic in isolation.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from backend.models import Action, ActionResult, Plan, ScreenState


# ── Planner Tests ─────────────────────────────────────────────────────

class TestPlanner:
    """Test suite for ``planner/planner.py``."""

    def test_render_prompt_understand(self):
        """understand.j2 template renders without errors."""
        from backend.planner.planner import render_prompt

        context = {
            "transcript": "open safari",
            "screen_summary": {"app_name": "Finder", "elements": []},
            "available_tools": [{"name": "launch_app", "description": "Open an app"}],
            "past_plans": [],
            "known_ui_elements": [],
            "max_steps": 15,
        }
        result = render_prompt("understand.j2", context)
        assert "open safari" in result
        assert "launch_app" in result

    def test_render_prompt_verify(self):
        """verify.j2 template renders without errors."""
        from backend.planner.planner import render_prompt

        context = {
            "action_description": "Clicked OK button",
            "before_elements": ["OK", "Cancel"],
            "after_elements": ["Success dialog"],
        }
        result = render_prompt("verify.j2", context)
        assert "Clicked OK button" in result

    def test_render_prompt_vision(self):
        """vision.j2 template renders without errors."""
        from backend.planner.planner import render_prompt

        context = {
            "app_name": "Safari",
            "window_title": "Google",
        }
        result = render_prompt("vision.j2", context)
        assert "Safari" in result


# ── Workflow Structure Tests ──────────────────────────────────────────

class TestWorkflowStructure:
    """Test suite for ``workflow.py`` graph structure."""

    def test_build_graph_has_all_nodes(self):
        """The graph contains all expected nodes."""
        from backend.workflow import build_graph

        graph = build_graph()
        node_names = set(graph.nodes.keys())
        expected = {
            "listen", "sense", "retrieve", "plan",
            "execute", "verify", "index", "respond",
            "handle_error",
        }
        assert expected.issubset(node_names)

    def test_tool_registry_populated(self):
        """Tool registry contains all 6 tools."""
        from backend.workflow import _get_tool_registry

        registry = _get_tool_registry()
        expected_tools = {
            "launch_app", "click_element", "right_click",
            "scroll", "type_text", "wait_for_element",
        }
        assert expected_tools == set(registry.keys())

    def test_tool_descriptions_have_names(self):
        """Tool descriptions include name and description fields."""
        from backend.workflow import _get_tool_descriptions

        descriptions = _get_tool_descriptions()
        assert len(descriptions) >= 6
        for desc in descriptions:
            assert "name" in desc
            assert "description" in desc


# ── Model Validation Tests ────────────────────────────────────────────

class TestModelValidation:
    """Test suite for Pydantic model serialisation."""

    def test_plan_json_round_trip(self):
        """Plan serialises to JSON and back without loss."""
        plan = Plan(
            summary="Open Safari and search",
            steps=[
                Action(tool="launch_app", args={"app_name": "Safari"}, description="Launch Safari"),
                Action(tool="click_element", args={"label": "Search"}, description="Click search"),
            ],
            session_id="test123",
        )
        json_str = plan.model_dump_json()
        restored = Plan.model_validate_json(json_str)
        assert restored.summary == plan.summary
        assert len(restored.steps) == 2

    def test_action_result_json(self):
        """ActionResult serialises correctly."""
        result = ActionResult(
            success=True,
            action=Action(tool="launch_app", args={"app_name": "Safari"}),
            message="Launched Safari",
        )
        data = result.model_dump(mode="json")
        assert data["success"] is True
        assert data["action"]["tool"] == "launch_app"

    def test_after_verify_routing_all_done(self):
        """_after_verify returns 'index' when all steps are complete."""
        from backend.workflow import _after_verify

        state = {
            "plan": Plan(
                steps=[Action(tool="launch_app", args={})],
            ).model_dump(mode="json"),
            "current_step_index": 1,
            "results": [{"success": True}],
            "retry_count": 0,
        }
        assert _after_verify(state) == "index"

    def test_after_verify_routing_more_steps(self):
        """_after_verify returns 'execute' when steps remain."""
        from backend.workflow import _after_verify

        state = {
            "plan": Plan(
                steps=[
                    Action(tool="launch_app", args={}),
                    Action(tool="click_element", args={"label": "OK"}),
                ],
            ).model_dump(mode="json"),
            "current_step_index": 1,
            "results": [{"success": True}],
            "retry_count": 0,
        }
        assert _after_verify(state) == "execute"
