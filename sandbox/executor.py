"""
Safe code execution sandbox.

Runs Python code in a subprocess with:
  - A hard timeout (default 10s) to prevent infinite loops
  - Stdout and stderr captured separately
  - No access to the parent process environment beyond PATH

We use subprocess rather than exec() or eval() so that:
  1. The parent process cannot be affected by the generated code
  2. Imports, globals, and side-effects are fully isolated
  3. The timeout is enforceable at the OS level

SECURITY NOTE: This sandbox is suitable for a development/demo environment.
For production use, run the subprocess inside a Docker container or gVisor
to prevent filesystem access and network calls from generated code.
"""

import subprocess
import sys
import tempfile
import os
from dataclasses import dataclass


@dataclass
class ExecutionResult:
    """Output from a sandboxed code execution."""
    stdout: str
    stderr: str
    returncode: int
    timed_out: bool

    @property
    def success(self) -> bool:
        """True if the process exited cleanly with no errors."""
        return self.returncode == 0 and not self.timed_out and not self.stderr.strip()

    @property
    def summary(self) -> str:
        """One-line human-readable status."""
        if self.timed_out:
            return "TIMEOUT: execution exceeded time limit"
        if self.returncode != 0:
            return f"FAILED (exit code {self.returncode})"
        return "PASSED"


def run_code(code: str, timeout_seconds: int = 10) -> ExecutionResult:
    """
    Write `code` to a temp file and execute it with the current Python interpreter.

    Args:
        code: Valid Python source code to execute.
        timeout_seconds: Kill the process after this many seconds.

    Returns:
        ExecutionResult with stdout, stderr, returncode, and timed_out flag.
    """
    # Write to a temp file so we get proper tracebacks with line numbers
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".py",
        delete=False,
        encoding="utf-8",
    ) as f:
        f.write(code)
        tmp_path = f.name

    try:
        proc = subprocess.run(
            [sys.executable, tmp_path],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            # Minimal environment — just enough for Python to run
            env={"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "")},
        )
        return ExecutionResult(
            stdout=proc.stdout,
            stderr=proc.stderr,
            returncode=proc.returncode,
            timed_out=False,
        )
    except subprocess.TimeoutExpired:
        return ExecutionResult(
            stdout="",
            stderr=f"Execution timed out after {timeout_seconds} seconds.",
            returncode=-1,
            timed_out=True,
        )
    finally:
        os.unlink(tmp_path)


def run_with_pytest(code: str, timeout_seconds: int = 15) -> ExecutionResult:
    """
    Write `code` to a temp file and run it with pytest.

    Use this when the generated code includes pytest-style test functions
    (functions named test_*). pytest output is more structured and easier
    for the LLM to parse than raw assertion errors.

    Args:
        code: Python source containing both implementation and test functions.
        timeout_seconds: Kill pytest after this many seconds.

    Returns:
        ExecutionResult with pytest output in stdout.
    """
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".py",
        delete=False,
        encoding="utf-8",
    ) as f:
        f.write(code)
        tmp_path = f.name

    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", tmp_path, "-v", "--tb=short", "--no-header"],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env={"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "")},
        )
        return ExecutionResult(
            stdout=proc.stdout,
            stderr=proc.stderr,
            returncode=proc.returncode,
            timed_out=False,
        )
    except subprocess.TimeoutExpired:
        return ExecutionResult(
            stdout="",
            stderr=f"pytest timed out after {timeout_seconds} seconds.",
            returncode=-1,
            timed_out=True,
        )
    finally:
        os.unlink(tmp_path)
