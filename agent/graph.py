"""
Coding agent graph — self-correcting code generation loop.

Graph structure:

    START
      │
      ▼
  plan_solution          ← think before coding
      │
      ▼
  generate_code          ← write implementation + tests
      │
      ▼
  execute_and_test       ← run pytest in sandbox subprocess
      │
      ▼
  evaluate ──── passed ──────────────────────► write_explanation → END
      │
      └── failed, attempts < MAX ──► fix_code → execute_and_test (loop)
      │
      └── failed, attempts >= MAX ──────────► write_explanation → END

The fix → execute loop continues until either:
  a) All tests pass  →  success
  b) MAX_FIX_ATTEMPTS is reached  →  partial result, flagged for review
"""

import os
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), ".."))

from typing import Literal
from langgraph.graph import StateGraph, START, END

from agent.state import CodeAgentState, MAX_FIX_ATTEMPTS
from agent.nodes import (
    plan_solution,
    generate_code,
    execute_and_test,
    fix_code,
    write_explanation,
)


def route_after_execution(
    state: CodeAgentState,
) -> Literal["write_explanation", "fix_code"]:
    """
    Decide what to do after running the tests:
    - Tests passed → write explanation and finish
    - Tests failed but attempts remain → fix and retry
    - Tests failed and max attempts hit → write explanation anyway (partial)
    """
    if state.get("test_status") == "passed":
        return "write_explanation"

    if state.get("attempt_count", 0) >= MAX_FIX_ATTEMPTS:
        print(f"[Router] Max fix attempts ({MAX_FIX_ATTEMPTS}) reached — finishing with partial result.")
        return "write_explanation"

    return "fix_code"


def build_graph():
    """Build and compile the coding agent graph."""
    builder = StateGraph(CodeAgentState)

    builder.add_node("plan_solution",    plan_solution)
    builder.add_node("generate_code",    generate_code)
    builder.add_node("execute_and_test", execute_and_test)
    builder.add_node("fix_code",         fix_code)
    builder.add_node("write_explanation", write_explanation)

    # Linear entry sequence
    builder.add_edge(START,            "plan_solution")
    builder.add_edge("plan_solution",  "generate_code")
    builder.add_edge("generate_code",  "execute_and_test")

    # Branch: pass → explain, fail → fix (loop)
    builder.add_conditional_edges(
        "execute_and_test",
        route_after_execution,
        ["write_explanation", "fix_code"],
    )

    # Fix loops back to re-test
    builder.add_edge("fix_code", "execute_and_test")

    # Explanation is always the final step
    builder.add_edge("write_explanation", END)

    return builder.compile()


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph
