"""
Coding Agent — CLI

Give the agent a Python coding task. It will:
  1. Plan a solution
  2. Write the implementation + tests
  3. Run the tests in a sandboxed subprocess
  4. Fix any failures and re-run (up to 5 times)
  5. Return the working code with an explanation

Usage:
    python main.py "Write a function that finds all prime numbers up to N using the Sieve of Eratosthenes"
    python main.py "Implement a LRU cache with get and put operations"
    python main.py "Write a function to validate email addresses using only the standard library"
    python main.py --interactive      # prompt mode
"""

import sys
import os
import argparse
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.dirname(__file__))

from agent.graph import get_graph
from agent.state import MAX_FIX_ATTEMPTS


def _separator(char: str = "─", width: int = 60) -> str:
    return char * width


def run_task(task: str) -> dict:
    """
    Run the coding agent on a single task and print a formatted result.

    Args:
        task: Natural language description of the Python coding task.

    Returns:
        Final state dict with code, explanation, success flag, etc.
    """
    graph = get_graph()

    print(f"\n{_separator('═')}")
    print(f"  CODING AGENT")
    print(f"{_separator('═')}")
    print(f"  Task: {task}")
    print(f"  Max fix attempts: {MAX_FIX_ATTEMPTS}")
    print(f"{_separator()}\n")

    initial_state = {
        "task": task,
        "plan": "",
        "code": "",
        "execution_output": "",
        "execution_error": "",
        "test_status": "",
        "attempt_count": 0,
        "success": False,
        "code_history": [],
        "explanation": "",
    }

    result = graph.invoke(initial_state)

    # ---------------------------------------------------------------------------
    # Print results
    # ---------------------------------------------------------------------------

    print(f"\n{_separator('═')}")
    print(f"  RESULT")
    print(f"{_separator('═')}")

    status_icon = "✓" if result["success"] else "✗"
    attempts = result["attempt_count"]
    attempt_str = f"{attempts} fix iteration{'s' if attempts != 1 else ''}" if attempts > 0 else "first try"
    print(f"  {status_icon} {'PASSED' if result['success'] else 'PARTIAL'} — {attempt_str}")

    print(f"\n{_separator()}")
    print("  FINAL CODE")
    print(f"{_separator()}")
    print(result["code"])

    print(f"\n{_separator()}")
    print("  EXPLANATION")
    print(f"{_separator()}")
    print(result["explanation"])

    if not result["success"]:
        print(f"\n  ⚠ Could not fully pass all tests in {MAX_FIX_ATTEMPTS} attempts.")
        print("  The partial solution above may need manual review.")

    print(f"\n{_separator('═')}\n")

    # Show iteration history summary
    history = result.get("code_history", [])
    if len(history) > 1:
        print(f"  Iteration history: {len(history)} code version(s) generated")
        for i, code_version in enumerate(history, 1):
            print(f"    v{i}: {len(code_version.splitlines())} lines")

    return result


def interactive_mode():
    """Prompt for tasks in a loop until the user quits."""
    print("\nCoding Agent — Interactive Mode")
    print("Type a Python coding task, or 'quit' to exit.\n")

    while True:
        try:
            task = input("Task: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye!")
            break

        if not task:
            continue
        if task.lower() in ("quit", "exit"):
            break

        run_task(task)


def main():
    parser = argparse.ArgumentParser(
        description="Self-correcting Python coding agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py "Implement binary search"
  python main.py "Write a function to flatten a nested list"
  python main.py "Build a simple in-memory key-value store with TTL expiry"
  python main.py --interactive
        """,
    )
    parser.add_argument(
        "task",
        nargs="?",
        default=None,
        help="Coding task description",
    )
    parser.add_argument(
        "--interactive", "-i",
        action="store_true",
        help="Run in interactive prompt mode",
    )
    args = parser.parse_args()

    if args.interactive:
        interactive_mode()
    elif args.task:
        run_task(args.task)
    else:
        # Default demo task
        run_task("Write a function that checks if a string is a valid palindrome, ignoring spaces and punctuation")


if __name__ == "__main__":
    main()
