"""What each session told the owner, beside the message it answers, read from the transcripts Claude Code and omp already
write. Nothing is stored: a transcript is read once, then only what was added to it."""
import json
import re
import threading
import time
from collections import Counter
from pathlib import Path

RECENT = 14 * 86400
NOT_OWNER = re.compile(r"\s*(<(?!pasted_content)|Caveat: The messages below|\[Request interrupted|This session is being continued|owner-dash:|Another Claude session sent a message|Base directory for this skill:)")
LOADED = re.compile(r"\A(\s*Tool loaded\.(?=\s|\Z))+")
# Claude Code hands over a message typed mid-turn inside this wrapper; only the middle is the owner's.
MID_TURN = re.compile(r"\AThe user sent a new message while you were working:\n(.*?)(\n\nThis is how Claude Code surfaces.*)?\Z", re.S)
REMINDER = re.compile(r"<system-reminder[^>]*>.*?</system-reminder>", re.S)


def text_of(content):
    if isinstance(content, str):
        return content.strip()
    return "\n\n".join(b["text"] for b in content or [] if b.get("type") == "text" and b.get("text")).strip()


def owner_text(d):
    """What the owner typed on this line, or None."""
    message = d.get("message") or {}
    if d.get("type") == "queue-operation" and d.get("operation") == "enqueue":  # typed while the agent was working
        text = d.get("content") if isinstance(d.get("content"), str) else ""
    elif message.get("role") != "user" or d.get("isMeta") or d.get("isSidechain"):
        return None
    elif d["type"] == "user" and (d.get("origin") or {}).get("kind") != "human":
        return None
    elif d["type"] == "message" and message.get("attribution") != "user":
        return None
    else:
        text = text_of(message.get("content"))
    text = LOADED.sub("", REMINDER.sub("", text)).strip()
    text = MID_TURN.sub(r"\1", text).strip()
    return text if text and not NOT_OWNER.match(text) else None


def answer_text(d):
    """The text a turn ended with, or None."""
    message = d.get("message") or {}
    if message.get("role") != "assistant" or d.get("isSidechain"):
        return None
    done = (message.get("stop_reason") or message.get("stopReason")) in ("end_turn", "stop")
    return text_of(message.get("content")) or None if done else None


class Session:
    def __init__(self, path):
        self.path, self.offset, self.title, self.worker, self.questions, self.waiting = path, 0, "", False, [], []
        self.folders = Counter()

    def read(self):
        with self.path.open("rb") as file:
            file.seek(self.offset)
            for line in file:
                if not line.endswith(b"\n"):  # still being written
                    break
                self.offset += len(line)
                if b'"role":"user"' in line or b'"role":"assistant"' in line or b"title" in line[:40].lower() \
                        or b'"enqueue"' in line:
                    self.take(json.loads(line))

    def take(self, d):
        self.title = d.get("aiTitle") or d.get("customTitle") or (d.get("type") == "title" and d.get("title")) or self.title
        self.worker = self.worker or d.get("entrypoint") == "sdk-cli"  # started by a program, not by the owner
        self.folders[d.get("cwd") or ""] += 1
        asked, answer = owner_text(d), answer_text(d)
        last = self.questions[-1]["asked"] if self.questions else []
        if asked and asked not in self.waiting + last:  # a message typed mid-turn is written twice
            self.waiting.append(asked)
        if answer and self.waiting:
            self.questions.append({"id": d.get("uuid") or d.get("id"), "n": len(self.questions) + 1, "asked": self.waiting,
                                   "session": self.path.stem, "answers": []})
            self.waiting = []
        if answer and self.questions:
            self.questions[-1]["answers"].append((d["timestamp"], answer))

    def project(self, names):
        """The project named by the folder the session started in, else by the folder it worked in most. A dashboard
        with one project has only that project's sessions."""
        if len(names) == 1:
            return names[0]
        for folder in [self.path.parent.name] + [f for f, _ in self.folders.most_common()]:
            for name in sorted(names, key=len, reverse=True):
                if name in folder:
                    return name
        return None


class Briefs:
    def __init__(self, home=None):
        self.home, self.sessions, self.lock = Path(home or Path.home()), {}, threading.Lock()

    def questions(self, names=()):
        """Every question answered in the last two weeks with its answers, the latest answer first. A session omp
        continued in a new file repeats the old one's messages, so a question is listed once, from the newest file."""
        found, since = {}, time.time() - RECENT
        with self.lock:
            for pattern in (".claude/projects/*/*.jsonl", ".omp/agent/sessions/*/*.jsonl"):
                for path in self.home.glob(pattern):
                    if path.stat().st_mtime >= since:
                        self.sessions.setdefault(path, Session(path)).read()
            for s in sorted(self.sessions.values(), key=lambda s: s.path.stat().st_mtime if s.path.is_file() else 0):
                for q in [] if s.worker else s.questions:
                    found[q["id"]] = {**q, "title": s.title or s.path.parent.name, "project": s.project(names)}
        oldest = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(since))
        latest = lambda q: q["answers"][-1][0]
        return sorted((q for q in found.values() if latest(q) >= oldest), key=latest, reverse=True)


def short(text, limit):
    """The first line with words in it, without its markdown, cut at a word."""
    line = next((l for l in text.splitlines() if re.search(r"\w", l)), "")
    line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", re.sub(r"^\s*(#+ |> |[-*] )*|\*\*|`", "", line)).strip()
    return line if len(line) <= limit else line[:limit].rsplit(" ", 1)[0] + " ..."
