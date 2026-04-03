"""
Graph nodes for the self-correcting coding agent.

Flow:
  plan_solution → generate_code → execute_and_test → evaluate
                                        ▲                 │
                                        │    (failed)      │
                                        └── fix_code  ◄───┘
                                                          │
                                              (passed or max attempts)
                                                          │
                                                   write_explanation → END
"""

import os
import sys
import re

sys.path.append(os.path.join(os.path.dirname(__file__), ".."))

from langchain_core.messages import HumanMessage, SystemMessage
from agent.state import CodeAgentState, MAX_FIX_ATTEMPTS
from sandbox.executor import run_with_pytest, run_code


def _get_llm(temperature: float = 0.0):
    from dotenv import load_dotenv
    load_dotenv()
    provider = os.getenv("MODEL_PROVIDER", "anthropic").lower()
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model="claude-opus-4-6", temperature=temperature, max_tokens=4096)
    else:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="gpt-4o", temperature=temperature)


def _extract_code_block(text: str) -> str:
    """
    Pull the Python code out of a markdown code block.
    Falls back to the raw text if no fenced block is found.
    """
    match = re.search(r"```(?:python)?\n(.*?)```", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()


# ---------------------------------------------------------------------------
# Node 1: plan_solution
# ---------------------------------------------------------------------------

PLAN_PROMPT = """You are an expert Python engineer. Before writing code, think through the solution.

Given a coding task, produce a concise implementation plan:
1. What the function/class should do
2. Key edge cases to handle
3. What test cases will verify correctness

Keep the plan to 5-8 bullet points. Be specific — vague plans lead to buggy code."""


def plan_solution(state: CodeAgentState) -> dict:
    """
    Think through the solution before writing any code.

    Planning first significantly reduces the number of fix iterations needed.
    This mirrors how good engineers approach problems: understand before coding.
    """
    llm = _get_llm(temperature=0.0)

    response = llm.invoke([
        SystemMessage(content=PLAN_PROMPT),
        HumanMessage(content=f"Task: {state['task']}"),
    ])

    plan = response.content.strip()
    print(f"\n[Plan]\n{plan}\n")
    return {"plan": plan}


# ---------------------------------------------------------------------------
# Node 2: generate_code
# ---------------------------------------------------------------------------

GENERATE_PROMPT = """You are an expert Python engineer who writes clean, correct, tested code.

Given a task and a plan, write a complete Python solution that includes:
1. The implementation (functions, classes, etc.)
2. pytest-style test functions (def test_*) that verify correctness
3. Edge case tests

Rules:
- Use only Python standard library — no external packages
- Include at least 4 test cases covering normal use, edge cases, and error cases
- Tests must be self-contained — no fixtures or conftest needed
- Do NOT include a if __name__ == "__main__" block

Return ONLY a Python code block, no explanation:
```python
# your code here
```"""


def generate_code(state: CodeAgentState) -> dict:
    """
    Generate the initial Python implementation + tests.

    The code is written to a single file that will be run with pytest.
    Both implementation and tests live together so the file is self-contained.
    """
    llm = _get_llm(temperature=0.1)  # slight creativity for code generation

    response = llm.invoke([
        SystemMessage(content=GENERATE_PROMPT),
        HumanMessage(content=(
            f"Task: {state['task']}\n\n"
            f"Plan:\n{state['plan']}"
        )),
    ])

    code = _extract_code_block(response.content)
    print(f"\n[Generate] Code written ({len(code.splitlines())} lines)")
    return {"code": code, "code_history": [code]}


# ---------------------------------------------------------------------------
# Node 3: execute_and_test
# ---------------------------------------------------------------------------

def execute_and_test(state: CodeAgentState) -> dict:
    """
    Run the current code through pytest in a sandboxed subprocess.

    Captures stdout (pytest output) and stderr (import errors, syntax errors).
    The result is stored so the evaluate node can decide what to do next.
    """
    print(f"\n[Execute] Running tests (attempt {state.get('attempt_count', 0) + 1})...")

    result = run_with_pytest(state["code"])

    print(f"[Execute] {result.summary}")
    if result.stdout:
        # Print first 20 lines of pytest output for visibility
        lines = result.stdout.strip().splitlines()
        print("\n".join(lines[:20]))
        if len(lines) > 20:
            print(f"  ... ({len(lines) - 20} more lines)")

    return {
        "execution_output": result.stdout,
        "execution_error": result.stderr,
        "test_status": "passed" if result.success else "failed",
    }


# ---------------------------------------------------------------------------
# Node 4: fix_code
# ---------------------------------------------------------------------------

FIX_PROMPT = """You are an expert Python debugger. A piece of code failed its tests.

Your job: fix the code so all tests pass. Read the error output carefully.

Common causes:
- Logic errors in the implementation (check the failing test cases)
- Off-by-one errors, wrong return types, missing edge cases
- Syntax errors (check the line number in the traceback)
- Missing imports

Rules:
- Fix the IMPLEMENTATION, not the tests (unless a test is clearly wrong)
- Keep all existing tests — do not delete them
- You may add new tests if they help catch the bug

Return ONLY a Python code block with the corrected code:
```python
# corrected code here
```"""


def fix_code(state: CodeAgentState) -> dict:
    """
    Analyse the test failure output and produce a corrected version of the code.

    The LLM sees: the original task, the current code, and the full error output.
    This gives it enough context to understand what went wrong and why.
    """
    llm = _get_llm(temperature=0.0)

    attempt = state.get("attempt_count", 0) + 1
    print(f"\n[Fix] Attempt {attempt}/{MAX_FIX_ATTEMPTS}...")

    error_context = state["execution_error"] or state["execution_output"]

    response = llm.invoke([
        SystemMessage(content=FIX_PROMPT),
        HumanMessage(content=(
            f"Original task: {state['task']}\n\n"
            f"Current code:\n```python\n{state['code']}\n```\n\n"
            f"Test output / error:\n{error_context}"
        )),
    ])

    fixed_code = _extract_code_block(response.content)
    return {
        "code": fixed_code,
        "attempt_count": attempt,
        "code_history": [fixed_code],  # appended by the reducer
    }


# ---------------------------------------------------------------------------
# Node 5: write_explanation
# ---------------------------------------------------------------------------

EXPLAIN_PROMPT = """You are a senior engineer writing documentation for a code solution.

Given a coding task and the final working implementation, write a clear explanation:
1. What the solution does and why the approach was chosen
2. Key implementation decisions
3. How to use it (with a quick example)
4. Time and space complexity (if relevant)

Be concise — 150-250 words."""


def write_explanation(state: CodeAgentState) -> dict:
    """
    Produce a human-readable explanation of the final solution.

    This runs only once the code has passed tests (or max attempts were hit).
    It's the final node before END.
    """
    llm = _get_llm(temperature=0.2)

    attempts_taken = state.get("attempt_count", 0)
    status_note = (
        "The code passed all tests on the first try."
        if attempts_taken == 0
        else f"The code required {attempts_taken} fix iteration(s) to pass all tests."
    )

    response = llm.invoke([
        SystemMessage(content=EXPLAIN_PROMPT),
        HumanMessage(content=(
            f"Task: {state['task']}\n\n"
            f"Final code:\n```python\n{state['code']}\n```\n\n"
            f"Note: {status_note}"
        )),
    ])

    success = state.get("test_status") == "passed"
    print(f"\n[Done] {'✓ All tests passed' if success else '✗ Max attempts reached — manual review needed'}")
    return {"explanation": response.content.strip(), "success": success}
