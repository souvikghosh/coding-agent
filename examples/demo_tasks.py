"""
Demo: run the coding agent on a set of progressively harder tasks.

Shows how the agent handles:
  - Simple tasks (likely first-try pass)
  - Medium tasks (may need 1-2 fixes)
  - Tricky edge cases (tests the self-correction loop)

Run:
    python examples/demo_tasks.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from main import run_task

TASKS = [
    # Easy: well-defined, standard algorithm
    "Write a function that returns the nth Fibonacci number using dynamic programming",

    # Medium: string manipulation with edge cases
    "Write a function that groups anagrams together from a list of strings",

    # Harder: data structure implementation
    "Implement a MinStack that supports push, pop, top, and get_minimum in O(1) time",
]

if __name__ == "__main__":
    for i, task in enumerate(TASKS, 1):
        print(f"\n{'#' * 60}")
        print(f"# Task {i}/{len(TASKS)}")
        print(f"{'#' * 60}")
        run_task(task)
