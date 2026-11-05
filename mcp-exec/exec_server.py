#!/usr/bin/env python3
"""MCP-Exec sandbox server — runs allowlisted files from the sandbox directory.

Runs under mcpo (HTTP bridge) on the sandbox host.
Replaces the client-session-bound Pyodide execute_code channel (knowledge id=68).

One tool:

    run(path, args="") -> str
        path : relative to the sandbox directory (realpath containment enforced)
        args : optional, shlex-split, appended to argv (no shell involved)
        .py -> python3 · .js -> node · .sh → bash (extension allowlist)

        300s wall timeout (process-group SIGKILL on expiry)
        rlimits: CPU 240s · AS 4GB · fsize 256MB · nofile 64
        cwd = the sandbox directory, output truncated at 1MB

Returns raw machine output: "EXIT:n" / "--- STDOUT ---" / "--- STDERR ---".
Never "it worked" — the caller reads the evidence.
"""

import os
import shlex
import shutil
import signal
import subprocess

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:  # fallback if only the standalone fastmcp package is present
    from fastmcp import FastMCP

# Per-user sandbox: each mcpo-exec-<user>.service sets EXEC_SANDBOX_DIR.
# Default keeps backward compatibility with the original single-user setup.
SANDBOX = os.environ.get("EXEC_SANDBOX_DIR", "/sandbox")

# Per-user identity: each mcpo-exec-<user>.service sets a UNIQUE server name
# and tool name. Three instances advertising the SAME name ("exec-sandbox") +
# SAME tool ("run") collided in Open WebUI's tool registry — connections
# registered but tools vanished from chat dropdowns (observed 2026-09-10).
SERVER_NAME = os.environ.get("EXEC_SERVER_NAME", "exec-sandbox")
TOOL_NAME = os.environ.get("EXEC_TOOL_NAME", "run")
# 2026-09-21: raised 60 -> 300. A one-minute blocking call is useless for an apt install, an
# initramfs rebuild, or waiting for a remote host to reboot — all three were hit in a single
# evening and each had to be detached and polled by hand. 300 s covers the ordinary case.
# Anything genuinely UNBOUNDED should still be detached: a long blocking call shows no
# progress and loses everything if the call fails. See the sandbox's job.sh.
TIMEOUT_S = 300
MAX_OUT_CHARS = 1_000_000

RUNTIMES = {
    ".py": "python3",
    ".js": "node",
    ".sh": "bash",
}

mcp = FastMCP(SERVER_NAME)


def _clip(text: str) -> str:
    if len(text) > MAX_OUT_CHARS:
        return text[:MAX_OUT_CHARS] + "\n[... output truncated at 1MB ...]"
    return text


def _limits():
    """Guardrails for sandboxed children — applied in the child pre-exec."""
    import resource

    # CPU limit must stay BELOW TIMEOUT_S, so a CPU hog dies on SIGXCPU (which says why)
    # while a sleeper dies on the wall timeout. Raised 55 -> 240 alongside TIMEOUT_S on
    # 2026-09-21: without this, apt/initramfs work would still have died at 55 s of CPU
    # even with a 300 s wall — the two limits bind on DIFFERENT kinds of job.
    resource.setrlimit(resource.RLIMIT_CPU, (240, 240))               # runaway loops
    resource.setrlimit(resource.RLIMIT_FSIZE, (256 << 20, 256 << 20))  # 256MB per file
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_AS, (4 << 30, 4 << 30))         # node needs ~2GB VA


@mcp.tool(name=TOOL_NAME)
def run(path: str, args: str = "") -> str:
    """Execute a file inside the per-user sandbox directory (.py/.js/.sh only).
    Returns EXIT code, STDOUT and STDERR as raw text."""
    resolved = os.path.realpath(os.path.join(SANDBOX, path))
    try:
        if os.path.commonpath([resolved, SANDBOX]) != SANDBOX:
            return "ERROR: path escapes sandbox"
    except ValueError:
        return "ERROR: path escapes sandbox"
    if not os.path.isfile(resolved):
        return "ERROR: file not found: {}".format(path)
    ext = os.path.splitext(resolved)[1].lower()
    runtime = RUNTIMES.get(ext)
    if runtime is None:
        return "ERROR: extension '{}' not allowed (use .py/.js/.sh)".format(ext)
    exe = shutil.which(runtime)
    if exe is None:
        return "ERROR: runtime '{}' not found on PATH".format(runtime)

    argv = [exe, resolved] + (shlex.split(args) if args else [])
    try:
        p = subprocess.Popen(
            argv,
            cwd=SANDBOX,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            preexec_fn=_limits,
            start_new_session=True,
        )
    except Exception as e:
        return "ERROR: spawn failed: {!r}".format(e)
    try:
        out, err = p.communicate(timeout=TIMEOUT_S)
        return (
            "EXIT:{}\n--- STDOUT ---\n{}\n--- STDERR ---\n{}".format(
                p.returncode, _clip(out), _clip(err)
            )
        )
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGKILL)
        except Exception:
            pass
        try:
            out, err = p.communicate(timeout=5)
        except Exception:
            out, err = "", ""
        return (
            "ERROR: timeout ({}s) — process group killed\n"
            "--- partial STDOUT ---\n{}\n--- partial STDERR ---\n{}".format(
                TIMEOUT_S, _clip(out), _clip(err)
            )
        )


# The tool docstring is what Open WebUI shows as the schema description — set it
# to THIS instance's sandbox dir (per-user), not the hardcoded default.
run.__doc__ = (
    "Execute a file inside " + SANDBOX + " (.py/.js/.sh only).\n"
    "Returns EXIT code, STDOUT and STDERR as raw text."
)


if __name__ == "__main__":
    mcp.run()
