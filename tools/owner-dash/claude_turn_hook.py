#!/usr/bin/env python3
"""Claude Code hook: `owner-dash turn` at session start and at every prompt, for the session Claude Code names on stdin.
Its output (a service down, an approval not acted on) is added to the model's context; silence means all is well.

In ~/.claude/settings.json:
  "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "<this file>"}]}],
            "SessionStart":     [{"hooks": [{"type": "command", "command": "<this file>"}]}]}
"""
import json
import subprocess
import sys
from pathlib import Path

event = json.load(sys.stdin)
command = [str(Path(__file__).resolve().parents[2] / "bin" / "owner-dash"), "turn", "--runtime", "claude"]
if event.get("transcript_path"):
    command += ["--session", event["transcript_path"], "--session-cwd", event.get("cwd") or str(Path.cwd())]
sys.stdout.write(subprocess.run(command, cwd=event.get("cwd") or None, capture_output=True, text=True, timeout=60).stdout)
