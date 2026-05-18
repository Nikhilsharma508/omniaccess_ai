"""
Tools sub-package (DEFERRED).

TODO: Re-add when LLM integration begins:
  - navigation.py: launch_app, click_element, right_click (@tool decorated).
  - input.py: type_text, scroll (@tool decorated).
  - observation.py: wait_for_element (@tool decorated).
  - Each tool wraps actuator/sensor calls with LLM-friendly signatures and docstrings.
  - Fix: _find_element must prefer exact match over substring.
  - Fix: all tools must force target app to foreground before acting.
"""
