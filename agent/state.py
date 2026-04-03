"""
State for the coding agent graph.

The agent works in iterations:
  plan → generate → execute → evaluate → (fix → execute → evaluate) × N → done

All intermediate code versions are stored in `code_history` so you can see
how the agent debugged its way to a working solution.
"""

from typing import Annotated, Optional
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages

MAX_FIX_ATTEMPTS = 5  # max debug iterations before giving up


class CodeAgentState(TypedDict):
    # The original task description from the user
    task: str

    # Step-by-step plan produced before writing code
    plan: str

    # The current version of the generated code (including tests)
    code: str

    # Raw stdout from the last execution
    execution_output: str

    # Raw stderr from the last execution (empty string if no error)
    execution_error: str

    # Structured test result: "passed" | "failed" | "error"
    test_status: str

    # How many fix attempts have been made so far
    attempt_count: int

    # Whether the final code passed all tests
    success: bool

    # Every version of the code, in order — useful for debugging the agent itself
    code_history: Annotated[list[str], lambda a, b: a + b]

    # Final explanation written for the user
    explanation: str
