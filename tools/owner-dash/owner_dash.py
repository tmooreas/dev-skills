#!/usr/bin/env python3
"""Owner dashboard: a local web page of PR walkthroughs, reviews and the PR matrix.

    owner-dash --repo owner/name put walkthrough 362 file.md     (or - for stdin; also stores the PR's diff)
    owner-dash put review 362 file.md
    owner-dash put proposal settings-match file.md               (a proposal awaiting or past owner approval, by name)
    owner-dash put report compare-rts file.md                    (an eval or comparison result the owner reads, by name; no approval)
    owner-dash put matrix file.md
    owner-dash show walkthrough 362
    owner-dash approvals                                          (each PR's and proposal's latest decision, and whether it is current)
    owner-dash serve [--port 8765]
    owner-dash watch                                              (copies new approvals into each project's inbox)
    owner-dash turn                                               (start of a turn: a service down or an approval not acted on)
    owner-dash ack pr 362                                         (an inbox approval acted on)
    owner-dash notice "tracker: briefs now carry the stop rule"   (one line every project's session reads at its next turn)
    owner-dash merge 362 [--check]                                (merge, or refuse by name; --check only checks)
    owner-dash merges                                             (merged PRs that never passed `merge`)
    owner-dash ack notice 3fa9c1                                  (a notice read)
    owner-dash install [--port 8765]                              (serve and watch as systemd user services, plus the omp hook)

Every command takes --project NAME (default: the current git repo's name).
Files live in $OWNER_DASH_DIR (default ~/.local/share/owner-dash)/<project>/.
Run through bin/owner-dash, which provides its venv.
"""
import argparse
import ast
import functools
import hashlib
import difflib
import html
import json
import re
import mimetypes
import shutil
import subprocess
import sys
import threading
from urllib.parse import parse_qs, quote, unquote
from urllib.request import urlopen
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from os import environ, getuid
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.token import Token
from pygments.lexers import PythonLexer
from pygments.token import STANDARD_TYPES

import briefs
import disk
import merge_gate

ROOT = Path(environ.get("OWNER_DASH_DIR", Path.home() / ".local/share/owner-dash"))
HTMX = Path(__file__).parent / "static" / "htmx.min.js"
MARKDOWN = MarkdownIt("commonmark", {"linkify": False}).enable("table")


def image_html(self, tokens, idx, options, env):
    """A picture is drawn no wider than its container (STYLE) and links to its own file for the full size. One
    already inside a link keeps that link."""
    img = self.image(tokens, idx, options, env)
    inside = sum((t.type == "link_open") - (t.type == "link_close") for t in tokens[:idx])
    return img if inside else f'<a href="{html.escape(tokens[idx].attrGet("src") or "", quote=True)}">{img}</a>'


MARKDOWN.add_render_rule("image", image_html)
KINDS = ("walkthrough", "review", "brief", "report")
# The owner's word for a brief they approve is "proposal" (owner 2026-12-29). Stored files, folders and approval rows
# keep "brief", so an older checkout and this one read the same store; `kind_arg` and `shown` are the only crossings.
PROPOSAL = {"proposal": "brief", "proposals": "briefs"}


def kind_arg(word):
    return PROPOSAL.get(word, word)


def shown(kind):
    return {v: k for k, v in PROPOSAL.items()}.get(kind, kind)

BRIEF_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


def default_project():
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(out.stdout.strip()).name if out.returncode == 0 else "default"


def target(project, kind, number=None):
    base = ROOT / project
    if kind == "matrix":
        return base / "matrix.md"
    if kind in ("brief", "report"):
        if not BRIEF_NAME.fullmatch(number):
            sys.exit(f"owner-dash: a {shown(kind)}'s name is lowercase letters, digits and dashes, not {number!r}")
        return base / f"{kind}s" / f"{number}.md"
    return base / f"{kind}s" / f"pr{number}.md"


def put(args):
    text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
    path = target(args.project, args.kind, args.number)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    body = re.sub(r"\A\s*\*Posted [^*\n]*\*\s*", "", text)
    path.write_text(f"*Posted {stamp}*\n\n{body.strip()}\n", encoding="utf-8")
    print(path)
    # A new project starts the watcher here, so its first approval is new rather than history the watcher skips.
    cursor, log = ROOT / args.project / "watch.cursor", ROOT / args.project / "approvals.jsonl"
    if not cursor.is_file():
        cursor.write_text(str(len(log.read_text(encoding="utf-8").splitlines()) if log.is_file() else 0), encoding="utf-8")
    # The session that posts a project's pages is the one `turn` tells of its approvals.
    if environ.get("PI_SESSION_FILE"):
        (ROOT / args.project / "poster.txt").write_text(environ["PI_SESSION_FILE"], encoding="utf-8")
    folder = path.with_suffix(".files")
    for item in args.attach:
        folder.mkdir(exist_ok=True)
        if Path(item).resolve() != (folder / Path(item).name).resolve():
            shutil.copy2(item, folder / Path(item).name)
    if args.kind == "walkthrough":
        if fetch_diff(args):
            missing, report = coverage_report(path)
            print(report, file=sys.stderr)
            if missing:
                sys.exit(1)


def show(args):
    path = target(args.project, args.kind, args.number)
    if not path.is_file():
        sys.exit(f"owner-dash: nothing posted at {path}")
    print(path.read_text(encoding="utf-8"))


def render(md):
    return MARKDOWN.renderer.render(fold_sections(index_bullets(MARKDOWN.parse(md))), MARKDOWN.options, {})


def fold_sections(tokens):
    """Wrap each numbered section (**3. Title** rest, or ## 3. Title) in an open <details>, its title the summary. A
    section ends at the next numbered one or at a heading of its own level or above."""
    def raw(text):
        token = Token("html_block", "", 0)
        token.content = text
        return token
    out, ranks, i = [], [], 0
    while i < len(tokens):
        token = tokens[i]
        heading = token.type == "heading_open"
        if token.level or not (heading or token.type == "paragraph_open"):
            out.append(token)
            i += 1
            continue
        block, line = tokens[i:i + 3], tokens[i + 1]
        numbered = re.match(r"\d+[a-z]?[.)]" if heading else r"\*\*\d+[a-z]?[.)]", line.content)
        rank = int(token.tag[1]) if heading else 7
        while (heading or numbered) and ranks and ranks[-1] >= rank:
            ranks.pop()
            out.append(raw("</details>"))
        if numbered:
            ranks.append(rank)
            rest = []
            ends = [k for k, t in enumerate(line.children) if t.type == "strong_close"]
            if not heading and ends and not re.match(r"\*\*\d+[a-z]?[.)]\*\*", line.content):
                rest = line.children[ends[0] + 1:]
                line.children = line.children[:ends[0] + 1]
            out += [raw("<details class=sec open><summary>"), *(block if heading else [line]), raw("</summary>")]
            if any(t.content.strip() or t.type not in ("text", "softbreak") for t in rest):
                body = Token("inline", "", 0)
                body.children = rest
                out += [block[0], body, block[2]]
        else:
            out += block
        i += 3
    return out + [raw("</details>") for _ in ranks]


def index_bullets(tokens):
    """Label every list item with its section and its place there (3.12; nested 3.12.2), counted across the
    section's lists, so the owner can point at one bullet. A section starts at a heading or a paragraph led by a bold
    number (**3.); without a number the count carries on."""
    section, count, path = "", 0, []
    for i, token in enumerate(tokens):
        if token.type == "inline" and not path:
            m = re.match(r"\s*(?:\*\*)?(\d+a?)[.)\s]", token.content)
            if m and (tokens[i - 1].type == "heading_open" or token.content.lstrip().startswith("**")):
                section, count = m.group(1), 0
        elif token.type in ("bullet_list_open", "ordered_list_open"):
            path.append(count if not path else 0)
        elif token.type in ("bullet_list_close", "ordered_list_close"):
            done = path.pop()
            count = done if not path else count
        elif token.type == "list_item_open":
            path[-1] += 1
            mark = Token("html_inline", "", 0)
            mark.content = f"<span class=ix>{'.'.join([section] * bool(section) + [str(n) for n in path])}</span> "
            first = next(t for t in tokens[i:] if t.type == "inline")
            first.children = [mark] + (first.children or [])
    return tokens


def repo_of(args):
    saved = ROOT / args.project / "repo.txt"
    if args.repo:
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(args.repo, encoding="utf-8")
        return args.repo
    if saved.is_file():
        return saved.read_text(encoding="utf-8").strip()
    out = subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
                         capture_output=True, text=True)
    return out.stdout.strip() or None


def fetch_diff(args):
    repo = repo_of(args)
    if not repo:
        return print("owner-dash: no --repo and none known; walkthrough posted without its diff", file=sys.stderr)
    path = target(args.project, "walkthrough", args.number).with_suffix(".diff")
    stored = re.search(r" base (\S+)", path.read_text(encoding="utf-8").split("\n", 1)[0]) if path.is_file() else None
    pr = subprocess.run(["gh", "pr", "view", args.number, "-R", repo, "--json", "headRefOid,baseRefName",
                         "-q", ".headRefOid+\" \"+.baseRefName"], capture_output=True, text=True)
    if pr.returncode:
        return print(f"owner-dash: gh failed; no diff stored: {pr.stderr.strip()}", file=sys.stderr)
    sha, pr_base = pr.stdout.split()
    base = args.base or (stored and stored.group(1)) or pr_base
    compare = f"repos/{repo}/compare/{base}...{sha}"
    merge_base = subprocess.run(["gh", "api", compare, "--jq", ".merge_base_commit.sha"], capture_output=True, text=True)
    diff = subprocess.run(["gh", "api", compare, "-H", "Accept: application/vnd.github.diff"],
                          capture_output=True, text=True)
    if merge_base.returncode or diff.returncode:
        return print(f"owner-dash: gh failed; no diff stored: {(merge_base.stderr + diff.stderr).strip()}",
                     file=sys.stderr)
    path.write_text(f"# head {sha} base {base}\n{diff.stdout}", encoding="utf-8")
    names = touched_names(repo, merge_base.stdout.strip(), sha, parse_diff(diff.stdout))
    path.with_suffix(".names.json").write_text(json.dumps(names), encoding="utf-8")
    return True


def source(repo, ref, file):
    out = subprocess.run(["gh", "api", f"repos/{repo}/contents/{quote(file)}?ref={ref}", "-H",
                          "Accept: application/vnd.github.raw"], capture_output=True, text=True)
    return out.stdout if out.returncode == 0 else ""


def spans(text):
    """(first line, last line, name) for top-level functions, classes, their methods and module-level names."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    out = []
    def add(node, name):
        start = min([d.lineno for d in getattr(node, "decorator_list", [])] + [node.lineno])
        out.append((start, node.end_lineno, name))
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            add(node, node.name)
            for member in node.body if isinstance(node, ast.ClassDef) else []:
                if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    add(member, member.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            target = node.targets[0] if isinstance(node, ast.Assign) else node.target
            if isinstance(target, ast.Name):
                add(node, target.id)
    return out


def name_at(found, line):
    inside = [s for s in found if s[0] <= line <= s[1]]
    return max(inside)[2] if inside else None


def touched_names(repo, old_ref, new_ref, files):
    py = [f for f in files if f["path"].endswith(".py")]
    with ThreadPoolExecutor(8) as pool:
        old = list(pool.map(lambda f: spans(source(repo, old_ref, f["old"])), py))
        new = list(pool.map(lambda f: spans(source(repo, new_ref, f["path"])), py))
    result = {}
    for f, old_spans, new_spans in zip(py, old, new):
        if old_spans is None or new_spans is None:
            continue
        per_hunk = []
        for hunk in f["hunks"]:
            a, c = (int(n) for n in re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)", hunk["header"]).groups())
            names = []
            for line in hunk["lines"]:
                kind = line[:1]
                names.append(name_at(old_spans, a) if kind == "-" else name_at(new_spans, c) if kind in " +" else None)
                a += kind in " -"
                c += kind in " +"
            per_hunk.append(names)
        spans_of = {}
        for first, last, name in new_spans:
            spans_of.setdefault(name, []).append([first, last])
        result[f["path"]] = {"hunks": per_hunk, "spans": spans_of}
    return result


def parse_diff(text):
    files, hunk = [], None
    for line in text.splitlines():
        if line.startswith("diff --git "):
            old, new = re.match(r"diff --git a/(.*) b/(.*)", line).groups()
            files.append({"path": new, "old": old, "hunks": []})
            hunk = None
        elif line.startswith("@@") and files:
            hunk = {"header": line, "lines": []}
            files[-1]["hunks"].append(hunk)
        elif hunk is not None and line[:1] in ("+", "-", " ", "\\"):
            hunk["lines"].append(line)
    return files


def inline(old, new):
    """One line showing a mostly-unchanged line's edit: removed words struck, added words marked; None when the
    two lines share less than half their text, so they read better as a removed line and an added one."""
    a, b = re.findall(r"\w+|\s+|[^\w\s]", old[1:]), re.findall(r"\w+|\s+|[^\w\s]", new[1:])
    ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    kept = sum(len("".join(a[i1:i2])) for tag, i1, i2, _, _ in ops if tag == "equal")
    if kept * 2 < max(len(old), len(new)) - 1:
        return None
    out = ["~"]
    for tag, i1, i2, j1, j2 in ops:
        gone, added = html.escape("".join(a[i1:i2])), html.escape("".join(b[j1:j2]))
        out.append(gone if tag == "equal" else (gone and f"<del>{gone}</del>") + (added and f"<ins>{added}</ins>"))
    return "".join(out)


def python_lines(lines):
    """Each diff line's text as syntax-coloured html. The old side (context and removed lines) and the new side
    (context and added lines) are each lexed whole, so a docstring spanning lines colours right."""
    shown = [html.escape(l[1:]) for l in lines]
    for side in "-+":
        picked = [k for k, l in enumerate(lines) if l[:1] in (" ", side)]
        out, line = [], []
        for kind, value in PythonLexer(stripnl=False, ensurenl=False).get_tokens("\n".join(lines[k][1:] for k in picked)):
            css = STANDARD_TYPES.get(kind) or STANDARD_TYPES.get(kind.parent, "")
            for n, part in enumerate(value.split("\n")):
                if n:
                    out.append("".join(line))
                    line = []
                if part:
                    line.append(f"<i class=y{css}>{html.escape(part)}</i>" if css else html.escape(part))
        out.append("".join(line))
        for k, text in zip(picked, out):
            if lines[k][:1] == side or side == "+":
                shown[k] = text
    return shown


def starts(header):
    """The old and new files' first line numbers in a git hunk header."""
    return tuple(int(n) for n in re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)", header).groups())


def numbered(lines, old, new):
    """Each diff line's (old, new) line numbers; a side the line is not in is blank."""
    out = []
    for line in lines:
        in_old, in_new = line[:1] in ("-", " "), line[:1] in ("+", " ")
        out.append((old if in_old else "", new if in_new else ""))
        old, new = old + in_old, new + in_new
    return out


def diff_html(path, hunks):
    """Prose (.md) shows an edited line once with its changed words marked; code keeps plain removed/added lines,
    syntax-coloured for Python. The numbers are attributes that CSS draws, so copied code has none."""
    rows, prose = [], path.endswith(".md")

    def row(css, content, old, new):
        rows.append(f'<span class={css} data-o="{old}" data-n="{new}">{content}</span>')

    for hunk in hunks:
        rows.append(f'<span class=dh>{html.escape(hunk["header"])}</span>')
        lines, i = hunk["lines"], 0
        at = numbered(lines, *(hunk.get("at") or starts(hunk["header"])))
        code = python_lines(lines) if path.endswith(".py") else [html.escape(l[1:]) for l in lines]
        while i < len(lines):
            minus = i
            while minus < len(lines) and lines[minus][:1] == "-":
                minus += 1
            plus = minus
            while plus < len(lines) and lines[plus][:1] == "+":
                plus += 1
            if prose and minus > i and plus > minus:
                shown = minus
                for o in range(i, minus):
                    hit = next(((n, edit) for n in range(shown, plus) if (edit := inline(lines[o], lines[n]))), None)
                    if not hit:
                        row("dd", html.escape(lines[o]), *at[o])
                        continue
                    n, edit = hit
                    for k in range(shown, n):
                        row("da", html.escape(lines[k]), *at[k])
                    row("dm", edit, at[o][0], at[n][1])
                    shown = n + 1
                for k in range(shown, plus):
                    row("da", html.escape(lines[k]), *at[k])
                i = plus
                continue
            line = lines[i]
            row({"+": "da", "-": "dd"}.get(line[:1], "dc"), html.escape(line[:1]) + code[i], *at[i])
            i += 1
    return f'<div class=diff><div class=df>{html.escape(path)}</div><pre>{"".join(rows)}</pre></div>'


DEF = re.compile(r"\s*(?:async\s+)?(?:def|class)\s+(\w+)")


def line_names(path, hunk):
    if "defs" in hunk:
        return hunk["defs"]
    if not path.endswith(".py"):
        return [None] * len(hunk["lines"])
    current = (DEF.match(hunk["header"].split("@@")[-1]) or [None, None])[1]
    names = []
    for line in hunk["lines"]:
        body = line[1:]
        if m := DEF.match(body):
            current = m.group(1)
        elif body[:1] not in ("", " ", "\t", "#", "@", ")", "]", "}"):
            current = (re.match(r"(\w+)\s*[:=]", body) or [None, None])[1]
        names.append(current)
    return names


def pieces(path, hunk):
    lines, names = hunk["lines"], line_names(path, hunk)
    o, c = starts(hunk["header"])
    old_at, at, runs, run = [], [], [], []
    for k, line in enumerate(lines):
        old_at.append(o)
        at.append(c)
        o += line[:1] in " -"
        c += line[:1] in " +"
        if line[:1] != " ":
            run.append(k)
        elif run:
            runs, run = runs + [run], []
    parts, new_side = [], {n for n, l in zip(names, lines) if l[:1] in " +"}
    for run in runs + [run]:
        real = [k for k in run if lines[k][:1] in "+-" and lines[k][1:].strip()]
        name = names[real[0]] if real else None
        for k in run:
            name = names[k] if k in real else name
            if lines[k][:1] not in "+-":
                continue
            if parts and parts[-1][0][-1] == name and k - parts[-1][2] <= 5:
                parts[-1][2] = k
            elif (parts and parts[-1][2] == k - 1 and lines[k - 1][:1] + lines[k][:1] == "-+"
                  and parts[-1][0][-1] and parts[-1][0][-1] not in new_side):
                parts[-1][0].append(name)
                parts[-1][2] = k
            else:
                parts.append([[name], k, k])
    out = []
    for n, (owners, first, last) in enumerate(parts):
        lo = parts[n - 1][2] + 1 if n else 0
        hi = parts[n + 1][1] - 1 if n + 1 < len(parts) else len(lines) - 1
        start, end = first, last
        while start > max(lo, first - 2) and lines[start - 1][:1] == " " and names[start - 1] in owners:
            start -= 1
        while end < hi and (lines[end + 1][:1] == "\\" or end < last + 2 and lines[end + 1][:1] == " "
                            and names[end + 1] in owners):
            end += 1
        owners = [o for o in owners if o]
        real = [at[k] for k in range(first, last + 1) if lines[k][:1] in "+-" and lines[k][1:].strip()] or [at[first]]
        out.append({"header": " ".join([f"{Path(path).name}:{at[start]}", ", ".join(owners)]).strip(),
                    "at": (old_at[start], at[start]), "lines": lines[start:end + 1], "names": owners,
                    "span": (real[0], real[-1])})
    return out


def touched(piece):
    return set(piece["names"])


def load_diff(path):
    raw = path.with_suffix(".diff").read_text(encoding="utf-8")
    files = parse_diff(raw)
    names_file = path.with_suffix(".names.json")
    names = json.loads(names_file.read_text(encoding="utf-8")) if names_file.is_file() else {}
    for f in files:
        stored = names.get(f["path"], {})
        for hunk, found in zip(f["hunks"], stored.get("hunks", [])):
            hunk["defs"] = found
        f["spans"] = stored.get("spans")
        f["pieces"] = [p for h in f["hunks"] for p in pieces(f["path"], h)]
        for p in f["pieces"]:
            p["outer"] = sorted({n for n, found in (f["spans"] or {}).items() for first, last in found
                                 if first <= p["span"][0] and p["span"][1] <= last} - touched(p))
    return raw, files


def units(files):
    """(path, name) for every touched name in a .py file."""
    return sorted({(f["path"], n) for f in files if f["path"].endswith(".py") for h in f["pieces"] for n in touched(h)})


def section(md, number):
    """A walkthrough section: from its bold heading (`**4. ...` or `4. **...`) to the next one's. A plain numbered
    list inside another section is not a heading."""
    head = lambda n: rf"^(?:\*\*{n}\.|{n}\.\s+\*\*)"
    m = re.search(rf"{head(number)}.*?(?={head(number + 1)}|\Z)", md, re.S | re.M)
    return m.group(0) if m else ""


def blocks(md):
    """The text's paragraphs, top-level list items (with what is nested under them) and table rows, each as one
    string; fenced code is left out."""
    out, current = [], []
    for line in re.sub(r"(?ms)^```.*?^```[^\n]*$", "", md).splitlines():
        starts = not line.strip() or re.match(r"(?:[-*+]|\d+[.)]|\|)\s", line)
        if starts and current:
            out.append(" ".join(current))
            current = []
        if line.strip():
            current.append(line)
    return out + ([" ".join(current)] if current else [])


def explained(md, names):
    """The names a paragraph, list item or table row says something about: at least three words of text outside
    code spans, and at least one for each touched name it holds. A run of names is not an explanation (owner
    2026-12-15). Each block is searched once for all names; once per name took over a minute on a big PR."""
    out = set()
    for block in blocks(md):
        held = {n for n in names if n in block and re.search(rf"\b{re.escape(n)}\b", block)}
        words = re.findall(r"[A-Za-z]{2,}", re.sub(r"`[^`]*`", " ", block))
        if len(words) >= max(3, len(held)):
            out |= held
    return out


def unnamed(md, files):
    """Touched names not explained where they must be: code in section 4, tests anywhere."""
    found = units(files)
    names = {n for _, n in found}
    anywhere, how = explained(md, names), explained(section(md, 4), names)
    return [(p, n) for p, n in found if n not in (anywhere if is_test(p) else how)]


def added_lines(f):
    """(line number in the new file, text) for every line the diff adds to this file."""
    out = []
    for hunk in f["hunks"]:
        number = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", hunk["header"]).group(1))
        for line in hunk["lines"]:
            if line[:1] == "+":
                out.append((number, line[1:]))
            number += line[:1] in " +"
    return out


def unjustified(md, files):
    """(path, name) for each new function, class or module-level name in code that no other added line of the PR
    uses, and that the walkthrough has no "Why declared:" line for (owner 2026-12-15, the #699 question)."""
    added = {f["path"]: added_lines(f) for f in files}
    out = []
    for f in files:
        if is_test(f["path"]) or not f.get("spans"):
            continue
        mine = {number for number, _ in added[f["path"]]}
        for name, found in f["spans"].items():
            new = [(first, last) for first, last in found if all(n in mine for n in range(first, last + 1))]
            if not new or re.fullmatch(r"__\w+__", name):
                continue
            inside = lambda path, number: path == f["path"] and any(a <= number <= b for a, b in new)
            used = any(re.search(rf"\b{re.escape(name)}\b", text) for path, lines in added.items()
                       for number, text in lines if not inside(path, number))
            why = any("why declared:" in line.lower() and re.search(rf"\b{re.escape(name)}\b", line)
                      for line in md.splitlines())
            if not used and not why:
                out.append((f["path"], name))
    return sorted(out)


def is_test(path):
    return any(part.startswith("test") for part in Path(path).parts)


DATA_DIRS = ("dev/evals/chat/frozen/",)
DATA_SUFFIXES = {".csv", ".json", ".jsonl", ".parquet", ".xlsx", ".xlsm", ".xlsb", ".pptx", ".png", ".jpg"}
TEXT_SUFFIXES = {".md", ".txt", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".rst", ".lock"}


def is_skill(path):
    return "skills" in Path(path).parts or Path(path).name == "SKILL.md"


def is_reading(path):
    """Code and skill text: what the owner reads first. Tests, data, docs, specs and dumps stay folded (owner
    2026-11-25: "minimize the diffs that i am not possibly going to review.. leave the code and skill changes")."""
    suffix = Path(path).suffix.lower()
    return not (is_test(path) or path.startswith(DATA_DIRS) or suffix in DATA_SUFFIXES
                or (suffix in TEXT_SUFFIXES and not is_skill(path)))


def mentions(hunk, names):
    text = "\n".join(l for l in hunk["lines"] if l[:1] in "+-")
    return bool((touched(hunk) | set(hunk["outer"])) & set(names)) or any(re.search(rf"\b{re.escape(n)}\b", text)
                                                                        for n in names)


def hunks_for(span, files):
    span = re.sub(r"^([\w.]+)\(.*\)$", r"\1", span)
    parts = [p for p in re.split(r"[./:()\s,]+", span) if p]
    method = re.fullmatch(r"([A-Za-z_]\w*)\.([A-Za-z_]\w*)", span)
    head = span.split(":")[0]
    found = []
    for f in files:
        path = Path(f["path"])
        by_path = "/" in head or " " in head or head == f["path"]
        if ("/" + f["path"]).endswith("/" + head) if by_path else path.stem in parts:
            words = [p for p in re.split(r"[./:()\s,]+", span[len(head):] if by_path else span) if p]
            names = [p for p in words if p not in path.parts and p not in (path.stem, path.suffix[1:])
                     and not re.fullmatch(r"\d+(?:[–-]\d+)?", p)]
            found += [(f, h, strength(h, names), True) for h in f["pieces"] if not names or mentions(h, names)]
        elif method:
            found += [(f, h, 4, False) for h in f["pieces"]
                      if method.group(2) in touched(h) and (f["spans"] is None or method.group(1) in h["outer"])]
        elif len(parts) == 1 and re.fullmatch(r"[A-Za-z_]\w*", span) and (
                "_" in span or re.search(r"[a-z][A-Z]", span) or any(span in touched(h) for h in f["pieces"])):
            found += [(f, h, strength(h, parts), False) for h in f["pieces"] if mentions(h, parts)]
    return found


def strength(hunk, names):
    return 1 if not names else 4 if touched(hunk) & set(names) else 3 if set(hunk["outer"]) & set(names) else 2


def changed(hunk):
    return sum(1 for l in hunk["lines"] if l[:1] in "+-")


REF = re.compile(r"(?:([\w./-]+\.\w+))?:(\d+)(?:[–-](\d+))?")


def cites(f, h, cited):
    mine = [(lo, hi) for file, lo, hi in cited if not file or ("/" + f["path"]).endswith("/" + file)]
    if not cited:
        return 2
    if any(lo <= h["span"][1] and hi >= h["span"][0] for lo, hi in mine):
        return 0
    if mine and (f["spans"] is None or any(lo <= last and hi >= first for lo, hi in mine for n in touched(h)
                                           for first, last in f["spans"].get(n, []))):
        return 1
    return 3


def place(path):
    raw, files = load_diff(path)
    tokens = MARKDOWN.parse(path.read_text(encoding="utf-8"))
    claims, sections, current, number = {}, {}, [], None
    for i, token in enumerate(tokens):
        if token.type == "inline":
            number = m.group(1) if (m := re.match(r"\s*\*\*(\d+a?)\.", token.content)) else number
            children, words = token.children or [], 0
            for k, child in enumerate(children):
                if child.type == "code_inline":
                    after = re.match(r"\s*(\([^)]*\))?", children[k + 1].content if k + 1 < len(children) else "")
                    cited = [(m.group(1), int(m.group(2)), int(m.group(3) or m.group(2)))
                             for m in REF.finditer(child.content + " " + after.group(0))]
                    lead = words <= 3 or bool(re.match(r"\([\w./-]*:\d", after.group(1) or ""))
                    current += [(f, h, s, by_file, lead and s >= 3, cites(f, h, cited))
                                for f, h, s, by_file in hunks_for(child.content, files)]
                    words += len(child.content.split())
                else:
                    tail = re.split(r"[.!?:](?:\s|$)", child.content)
                    words = (words if len(tail) == 1 else 0) + len(tail[-1].split())
        elif token.type == "paragraph_close" and current:
            claims[i], sections[i], current = current, number, []
    best = {}
    for i, found in claims.items():
        breadth, named = len({id(h) for _, h, *_ in found}), {f["path"] for f, _, _, by_file, *_ in found if by_file}
        for f, h, s, by_file, lead, cited in found:
            key = (s < 3, sections[i] != ("8" if is_test(f["path"]) else "4"), cited, s == 3, not lead,
                   0 if by_file else 1 if f["path"] in named else 2, -s, breadth, i)
            if id(h) not in best or key < best[id(h)][0]:
                best[id(h)] = (key, i, f)
    out = []
    for i, token in enumerate(tokens):
        out.append(token)
        by_file = {}
        for f, h in {id(h): (f, h) for f, h, *_ in claims.get(i, []) if best[id(h)][1] == i}.values():
            by_file.setdefault(f["path"], []).append(h)
        if not by_file:
            continue
        for opened in (True, False):
            group = {p: hs for p, hs in by_file.items() if is_reading(p) == opened}
            if not group:
                continue
            blocks = "".join(diff_html(p, sorted(hs, key=lambda h: h["span"])) for p, hs in sorted(group.items()))
            block = Token("html_block", "", 0)
            block.content = (f"<details class=dx{' open' if opened else ''}><summary>diff: "
                             f"{sum(changed(h) for hs in group.values() for h in hs)} lines"
                             f"{'' if opened else ' (not code: tests, data, docs, specs)'}</summary>{blocks}</details>")
            out.append(block)
    return out, files, set(best), raw.split("\n", 1)[0].removeprefix("# head ")[:8]


def unplaced(files, placed):
    return [(f, h) for f in files for h in f["pieces"] if id(h) not in placed and changed(h)]


def coverage(path, files, placed):
    """Deterministic checks: every changed line is shown beside the text; every touched name is named."""
    total = sum(changed(h) for f in files for h in f["hunks"])
    missing = unplaced(files, placed)
    md = path.read_text(encoding="utf-8")
    return total, missing, unnamed(md, files), unjustified(md, files)


def coverage_report(path):
    _, files, placed, head = place(path)
    total, missing, names, whys = coverage(path, files, placed)
    lines = [f"owner-dash: diff at {head}: {total - sum(changed(h) for _, h in missing)}/{total} changed lines placed; "
             f"{len(names)} touched names not explained (code: section 4; tests: anywhere; a list of names does not "
             f"count); {len(whys)} new names nothing in the PR uses with no \"Why declared:\" line"]
    lines += [f"  not placed: {f['path']} {h['header']} ({changed(h)} lines)" for f, h in missing]
    lines += [f"  not explained: {p} {n}" for p, n in names]
    lines += [f"  no caller and no \"Why declared:\" line: {p} {n}" for p, n in whys]
    return bool(missing or names or whys), "\n".join(lines)


def attachments(path):
    folder = path.with_suffix(".files")
    return sorted(folder.iterdir()) if folder.is_dir() else []


RENDERED = {}


def render_walkthrough(path):
    """(html, digest). Rendering a big diff takes seconds; it is redone only when the walkthrough, its diff or its
    files change."""
    key = [(p.name, p.stat().st_mtime_ns) for p in (path, path.with_suffix(".diff"), path.with_suffix(".names.json"),
                                                     path.with_suffix(".files")) if p.exists()]
    hit = RENDERED.get(path)
    if not hit or hit[0] != key:
        body = walkthrough_html(path)
        hit = RENDERED[path] = (key, body, hashlib.sha256(body.encode()).hexdigest()[:12])
    return hit[1:]


def walkthrough_html(path):
    files_html = "".join(f'<li><a href="{file_url(a)}">{html.escape(a.name)}</a></li>' for a in attachments(path))
    files_html = f"<p><strong>Files:</strong></p><ul>{files_html}</ul>" if files_html else ""
    if not path.with_suffix(".diff").is_file():
        return files_html + link_files(path, render(path.read_text(encoding="utf-8")))
    out, files, placed, head = place(path)
    out = fold_sections(index_bullets(out))
    total, missing, names, whys = coverage(path, files, placed)
    shown = total - sum(changed(h) for _, h in missing)
    status = (f'<p class={"ok" if not missing else "bad"}>Diff at {html.escape(head)}: {shown} of {total} changed lines '
              f'shown next to the text.</p>')
    if names:
        status += ("<p class=bad>Touched but not explained (code in section 4, tests anywhere; a list of names "
                   "does not count): "
                   + ", ".join(f"<code>{html.escape(n)}</code> ({html.escape(Path(p).name)})" for p, n in names) + "</p>")
    if whys:
        status += ("<p class=bad>New, used by nothing else in this PR, and no \"Why declared:\" line: "
                   + ", ".join(f"<code>{html.escape(n)}</code> ({html.escape(Path(p).name)})" for p, n in whys) + "</p>")
    tail = Token("html_block", "", 0)
    tail.content = ""
    if missing:
        by_file = {}
        for f, h in missing:
            by_file.setdefault(f["path"], []).append(h)
        tail.content += "<h3 class=bad>Not placed in the text</h3>" + "".join(diff_html(p, hs) for p, hs in by_file.items())
    tail.content += (f"<h3>Full diff at {html.escape(head)}</h3>"
                     + "".join(f"<details class=dx><summary>{html.escape(f['path'])}</summary>"
                               f"{diff_html(f['path'], f['hunks'])}</details>" for f in files))
    out.append(tail)
    return status + files_html + link_files(path, MARKDOWN.renderer.render(out, MARKDOWN.options, {}))


def file_url(item):
    project = item.parent.parent.parent.name
    return f"/{project}/{item.parent.parent.name}/{quote(item.parent.name)}/{quote(item.name)}"


PICTURES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


def picture(item):
    return mimetypes.guess_type(item.name)[0] in PICTURES


def link_files(path, body):
    """Point the page at its attached files, and show every attached picture: where the text shows it, else below the
    paragraph, list item or table that first links it, else on top."""
    places, top = [], ""
    for a in attachments(path):
        if picture(a) and f'src="{a.name}"' not in body:
            shown = f'<p><a href="{file_url(a)}"><img src="{file_url(a)}" alt="{html.escape(a.name)}"></a></p>'
            at = body.find(f'href="{a.name}"')
            end = re.compile(r"</p>|</table>|(?=</li>)").search(body, at) if at >= 0 else None
            if end:
                places.append((end.end(), at, shown))
            else:
                top += shown
    for end, _, shown in sorted(places, reverse=True):
        body = body[:end] + shown + body[end:]
    for a in attachments(path):
        body = body.replace(f'href="{a.name}"', f'href="{file_url(a)}"').replace(f'src="{a.name}"', f'src="{file_url(a)}"')
    return top + body


def version(path):
    """What an approval is pinned to: the head a walkthrough's diff was stored at, or a brief's text (less the
    posting stamp and the **Status:** line, which change when it is approved)."""
    if path.parent.name == "briefs":
        body = re.sub(r"\A\*Posted [^*\n]*\*\s*", "", path.read_text(encoding="utf-8"))
        body = re.sub(r"(?m)^\*\*Status:.*\n?", "", body)
        return hashlib.sha256(body.encode()).hexdigest()[:12]
    diff = path.with_suffix(".diff")
    return diff.read_text(encoding="utf-8").split()[2] if diff.is_file() else None


def item(path):
    return ("brief", path.stem) if path.parent.name == "briefs" else ("pr", str(pr_number(path)))


def decisions(base):
    """{(kind, name): latest decision}, from the project's append-only approvals.jsonl."""
    log = base / "approvals.jsonl"
    found = {}
    for line in log.read_text(encoding="utf-8").splitlines() if log.is_file() else []:
        d = json.loads(line)
        found[(d["kind"], d["name"])] = d
    return found


def standing(path):
    """(latest decision or None, current version, whether an approval stands for the current version)."""
    d, now = decisions(path.parent.parent).get(item(path)), version(path)
    return d, now, bool(d and now and d["action"] == "approve" and d["version"] == now)


def spot(path):
    return "-".join(item(path))


def approval_html(path):
    kind, name = item(path)
    d, now, approved = standing(path)
    if now is None:
        return "<p class=when>No diff stored for this walkthrough, so it cannot be approved yet.</p>"
    label = f"#{name}" if kind == "pr" else name
    if approved:
        state = f'<span class=ok>Approved {html.escape(d["at"])} at {now[:8]}.</span>'
        action, text = "withdraw", "Withdraw approval"
    else:
        state = (f'<span class=bad>You approved an earlier version ({html.escape(d["version"][:8])}); this is '
                 f'{now[:8]}.</span>' if d and d["action"] == "approve" else "<span>Not approved.</span>")
        action, text = "approve", f"Approve {label} at {now[:8]}"
    fields = (("kind", kind), ("name", name), ("version", now), ("action", action))
    return (f'<form class=ap data-item={spot(path)} method=post action="/{quote(path.parent.parent.name)}/approve" '
            f'hx-post="/{quote(path.parent.parent.name)}/approve" hx-swap=none>{state} '
            + "".join(f'<input type=hidden name={k} value="{html.escape(v)}">' for k, v in fields)
            + f"<button>{text}</button></form>")


def badge(path):
    d, _, approved = standing(path)
    if approved:
        return f" <b class=ok data-item={spot(path)}>approved</b>"
    if d and d["action"] == "approve":
        return f" <b class=stale data-item={spot(path)}>approved an older version</b>"
    return f" <b class=no data-item={spot(path)}>not approved</b>"


def approved_mark(path):
    return f'<span class=mk data-item={spot(path)}>{" · approved" if standing(path)[2] else ""}</span>'


def standing_update(path):
    key = spot(path)
    return "".join(re.sub(r"^\s*<(\w+)", rf'<\1 hx-swap-oob="outerHTML:{sel}[data-item={key}]"', part, count=1)
                   for sel, part in (("form.ap", approval_html(path)), (".mk", approved_mark(path)),
                                     ("b", badge(path))))


OPEN = {}


def open_prs(base):
    """The project's open PR numbers, asked of GitHub at most once a minute; the last answer stands while GitHub is
    slow or failing, so a page never waits on it for more than a few seconds."""
    saved = base / "repo.txt"
    if not saved.is_file():
        return None
    asked, numbers = OPEN.get(base, (0, None))
    if time.time() - asked > 60:
        try:
            out = subprocess.run(["gh", "pr", "list", "-R", saved.read_text(encoding="utf-8").strip(), "--state",
                                  "open", "--limit", "1000", "--json", "number", "--jq", ".[].number"],
                                 capture_output=True, text=True, timeout=8)
            numbers = numbers if out.returncode else set(out.stdout.split())
        except subprocess.TimeoutExpired:
            pass
        OPEN[base] = (time.time(), numbers)
    return numbers


def with_walkthroughs(base, matrix_html, have=()):
    """`have`: ids of walkthrough bodies the page already shows; they are sent empty, and htmx keeps the page's own."""
    still_open, gone = open_prs(base), []

    def expand(row):
        found = re.search(r"#(\d+)", row.group(0))
        if found and still_open is not None and found.group(1) not in still_open:
            gone.append(f"#{found.group(1)}")
            return ""
        if not found:
            return row.group(0)
        n, path = found.group(1), base / "walkthroughs" / f"pr{found.group(1)}.md"
        if not path.is_file():
            return f'<tr data-pr={n} data-head="">{row.group(0)[4:]}'
        _, now, approved = standing(path)
        width = row.group(0).count("<td")
        approvable = f' data-approvable="{now}"' if now and not approved else ""
        body, digest = render_walkthrough(path)
        kept = f"wb{n}-{digest}"
        return (f'<tr data-pr={n} data-head="{now or ""}">{row.group(0)[4:]}<tr class=wt data-wt={n}{approvable}>'
                f'<td colspan={width}><details><summary>Walkthrough #{n}'
                f'{approved_mark(path)}</summary>{approval_html(path)}<div id={kept} hx-preserve>'
                f'{"" if kept in have else body}</div>{approval_html(path)}<button class=fold onclick="var d=this.closest(\'details\');'
                f'd.open=false;d.scrollIntoView({{block:\'nearest\'}})">Collapse walkthrough #{n}'
                f'</button></details></td></tr>')
    body = re.sub(r"<tr>\s*<td.*?</tr>", expand, matrix_html, flags=re.S)
    note = ("<p class=when>Could not ask GitHub which PRs are open; showing every row.</p>" if still_open is None
            else f"<p class=when>Hidden, merged or closed: {', '.join(gone)}</p>" if gone else "")
    return note + body


def stamp(base):
    """Changes whenever the matrix page would: cheap enough to ask every few seconds."""
    files = [base / "matrix.md", base / "approvals.jsonl", *sorted((base / "walkthroughs").glob("pr*"))]
    still_open = open_prs(base)
    seen = [(f.name, s.st_mtime_ns, s.st_size) for f in files if f.exists() for s in [f.stat()]]
    return hashlib.sha256(repr((seen, still_open and sorted(still_open))).encode()).hexdigest()[:12]


def live(project, base, have=()):
    """The matrix body, polled every 10s while the tab is visible; the server answers 204 until `stamp` moves."""
    now, matrix = stamp(base), base / "matrix.md"
    body = with_walkthroughs(base, render(matrix.read_text(encoding="utf-8")), have) if matrix.is_file() \
        else "<p>No matrix posted.</p>"
    shown = "[document.visibilityState=='visible']"
    return (f'<div id=live hx-get="/{quote(project)}/live?since={now}" hx-swap=outerHTML '
            f'hx-trigger="every 10s {shown}, visibilitychange{shown} from:document">{body}</div>')


# Two palettes, one set of names. Dark (Tokyo Night) is the default; light is Solarized's paper with darker ink, used
# when the reader picks it with the button in the top bar (kept in localStorage).
LIGHT = ("--bg:#fdf6e3;--bar:#f5eed9;--zone:#f7f0dc;--card:#eee8d5;--line:#ddd5bd;--ink:#22343c;--soft:#52666e;"
         "--dim:#7b8b8f;--link:#1b6aa8;--ok:#4f7300;--bad:#c2302d;--warn:#8f6a00;--tag:#cb4b16;--tagink:#fff;"
         "--add:#e4efd0;--del:#f8ddd6;--mod:#f6ecc4;--ins:#bfe0a3;--cut:#f3b3a8;--cutink:#7a1512;--hunk:#eee8d5;"
         "--flash:#f8e9a8;--mark:#f2d36b;--markink:#22343c;--shadow:#0002;--hover:#f1e9d2;"
         "--k:#6c5fc7;--s:#b0541f;--c:#7b8b8f;--f:#1b6aa8;--b:#1f7f78;--n:#a13c7d")
STYLE = """<meta name=viewport content="width=device-width,initial-scale=1"><script>
try{var t=localStorage.getItem("owner-dash-theme");if(t)document.documentElement.dataset.theme=t}catch(e){}
</script><style>
:root{color-scheme:dark;--bg:#1a1b26;--bar:#16161e;--zone:#1f2335;--card:#24283b;--line:#2f3549;--ink:#c0caf5;
--soft:#9aa5ce;--dim:#737aa2;--link:#7aa2f7;--ok:#9ece6a;--bad:#f7768e;--warn:#e0af68;--tag:#ff9e64;--tagink:#1a1b26;
--add:#1c3329;--del:#3a2230;--mod:#33301f;--ins:#2f5a3a;--cut:#6b2a3a;--cutink:#ffc9d2;--hunk:#1f2335;
--flash:#3d3a23;--mark:#e0af68;--markink:#1a1b26;--shadow:#0008;--hover:#1d2030;
--k:#bb9af7;--s:#9ece6a;--c:#737aa2;--f:#7aa2f7;--b:#7dcfff;--n:#ff9e64;
--pad:clamp(16px,7vw,128px);
--mono:ui-monospace,"Cascadia Code","JetBrains Mono","SF Mono",Menlo,Consolas,monospace}
:root[data-theme=light]{color-scheme:light;/*LIGHT*/}
html{scroll-padding-top:6rem}
body{font:clamp(15px,.55vw + 9px,17px)/1.6 system-ui,-apple-system,"Segoe UI",sans-serif;max-width:1500px;
margin:0 auto;padding:0 var(--pad) 64px;color:var(--ink);background:var(--bg)}
h1,h2,h3,h4{line-height:1.25;margin:1.6em 0 .5em}h1{font-size:1.5em}h2{font-size:1.25em;padding-bottom:.25em;
border-bottom:1px solid var(--line)}h3{font-size:1.08em}h4{font-size:1em;color:var(--soft)}
p,li{max-width:100ch}li:has(details,pre,table,.diff){max-width:none}hr{border:0;border-top:1px solid var(--line);margin:1.5em 0}
blockquote{margin:1em 0;padding:.1em 1em;border-left:3px solid var(--line);color:var(--soft)}
a{color:var(--link);text-decoration-thickness:1px;text-underline-offset:2px}a:hover{text-decoration-thickness:2px}
img{max-width:100%;height:auto}
table{border-collapse:collapse;margin:12px 0}td,th{border:1px solid var(--line);padding:5px 10px;vertical-align:top}
th{background:var(--card);text-align:left;font-size:.9em;color:var(--soft)}
tr:not(.wt):hover>td{background:var(--hover)}
li{border-radius:4px;transition:background .15s}li:hover:not(:has(li:hover)){background:var(--hover);box-shadow:-8px 0 var(--hover)}
pre,.diff,form.ap,details.dx[open]{transition:border-color .15s}
pre:hover,.diff:hover,form.ap:hover{border-color:var(--dim)}form.ap:hover{border-left-color:var(--link)}details.dx[open]:hover{border-left-color:var(--link)}
tr.wt>td:hover{box-shadow:inset 2px 0 var(--line)}
pre,code,.ix,.df{font-family:var(--mono)}
pre{background:var(--zone);border:1px solid var(--line);border-radius:4px;padding:10px 12px;overflow-x:auto;font-size:.87em;
line-height:1.5}
code{background:var(--card);border-radius:3px;padding:.05em .3em;font-size:.88em;overflow-wrap:anywhere}pre code{background:none;
padding:0;font-size:1em}
header.top{position:sticky;top:0;z-index:5;display:flex;flex-wrap:wrap;align-items:center;gap:2px 18px;
margin:0 calc(-1*var(--pad)) 20px;padding:8px var(--pad);background:var(--bar);
border-bottom:1px solid var(--line)}
header.top nav{display:flex;flex-wrap:wrap;gap:2px}
header.top a{padding:3px 10px;border-radius:4px;text-decoration:none;color:var(--soft);font-weight:600}
header.top a:hover{background:var(--card);color:var(--ink)}
header.top a.here{background:var(--card);color:var(--ink);box-shadow:inset 0 -2px var(--link)}
nav.proj{font-size:.85em}nav.proj::after{content:"";align-self:center;width:1px;height:1.2em;margin-left:16px;background:var(--line)}
nav.proj:last-of-type::after{display:none}
#theme{margin-left:auto;padding:2px 9px;border:1px solid var(--line);border-radius:4px;background:none;color:var(--soft);
font:inherit;font-size:.85em;cursor:pointer}#theme:hover{color:var(--ink);background:var(--card)}
.when{color:var(--dim);font-size:.85em;margin-left:8px}
summary{cursor:pointer;list-style:none}summary::-webkit-details-marker{display:none}
summary::before{content:"\\203A";display:inline-block;width:1em;font-size:1.2em;line-height:1;margin-right:.15em;text-align:center;font-weight:700;
color:var(--dim);transition:transform .12s}
details[open]>summary::before{transform:rotate(90deg)}summary:hover::before{color:var(--link)}
tr.wt>td{max-width:0;border-top:none;background:var(--zone)}tr.wt table{display:block;max-width:100%;overflow-x:auto}
tr.wt summary,details.dx>summary{color:var(--link);font-size:.87em}
tr.wt details[open]>summary{margin-bottom:8px;padding-bottom:6px;border-bottom:1px solid var(--line)}
details.sec{margin:1em 0}details.sec>summary,tr.wt details.sec>summary{margin:0;padding:0;border:0;color:inherit;font-size:1em}
details.sec>summary>:is(h1,h2,h3,h4,h5,h6){display:inline}
details.ses{margin:1.5em 0}details.ses>summary>strong{font-size:1.2em}details.ses>summary{margin-bottom:.6em}
details.qa{padding:10px 0;border-top:1px solid var(--line);content-visibility:auto;contain-intrinsic-size:auto 400px}
details.qa>summary .when,details.an>summary .when{margin:0}details.qa>summary strong,.first{display:block;margin-left:1.15em}
span.first{color:var(--soft)}details[open]>summary>.first,details:not([open])>summary>.asked{display:none}details.an{margin:.6em 0 .6em 1.15em}
.asked{white-space:pre-wrap}
details.dx{margin:4px 0 10px}details.dx[open]{padding-left:10px;border-left:2px solid var(--line)}
button{font:inherit}
button.fold,form.ap button,#foldfix,#folddiff{padding:4px 12px;border:1px solid var(--line);border-radius:4px;
background:var(--card);color:var(--ink);cursor:pointer;font-size:.9em}
button.fold:hover,form.ap button:hover,#foldfix:hover,#folddiff:hover{border-color:var(--link)}
button.fold{margin:12px 0 4px}
form.ap{margin:8px 0 14px;padding:8px 12px;border:1px solid var(--line);border-left:3px solid var(--link);border-radius:4px;
background:var(--card)}
form.ap button{margin-left:10px}form.ap .msg{margin-left:10px}
#foldfix,#folddiff{position:fixed;right:12px;top:50%;display:none;box-shadow:0 1px 6px var(--shadow)}
#folddiff{top:calc(50% + 40px)}
.ix{color:var(--dim);font-size:.8em;margin-right:2px}
.diff{border:1px solid var(--line);border-radius:4px;margin:6px 0;overflow:hidden}
.df{background:var(--card);border-bottom:1px solid var(--line);padding:3px 10px;font-size:.84em;color:var(--soft)}
.diff pre{margin:0;padding:4px 0;border:0;border-radius:0;font-size:.82em;background:var(--bg)}
.diff pre span{display:block;position:relative;padding:0 10px 0 13ch;white-space:pre-wrap;overflow-wrap:anywhere}
.diff pre span::before,.diff pre span::after{position:absolute;top:0;width:5ch;text-align:right;color:var(--dim)}
.diff pre span::before{content:attr(data-o);left:0}.diff pre span::after{content:attr(data-n);left:6ch}
.da{background:var(--add)}.dd{background:var(--del)}.dh{color:var(--dim);background:var(--hunk)}
.dm{background:var(--mod)}.dm del{background:var(--cut);color:var(--cutink)}.dm ins{background:var(--ins);text-decoration:none}
i[class^=y]{font-style:normal}[class^=yk],.yow{color:var(--k)}[class^=ys]{color:var(--s)}
[class^=yc]{color:var(--c);font-style:italic}.ynf,.ync,.ynd{color:var(--f)}.ynb,.ybp{color:var(--b)}[class^=ym]{color:var(--n)}
.ok{color:var(--ok)}.bad{color:var(--bad);font-weight:600}
p.ok,p.bad{padding:4px 10px;border-left:3px solid currentColor;background:var(--zone);max-width:none}
li b{font-size:.8em;margin-left:8px}li b.stale{color:var(--warn)}li b.no{color:var(--dim);font-weight:400}
::highlight(same){background:var(--mark);color:var(--markink)}
tr[data-pr]>td,tr.wt summary{transition:background 1s}tr.fresh>td,summary.fresh{background:var(--flash)}
.tag{margin-left:8px;padding:0 7px;border-radius:8px;background:var(--tag);color:var(--tagink);font-size:.72em;font-weight:700}
@media(max-width:700px){td,th{padding:4px 6px}#theme{margin-left:0}}
@media print{header.top,#foldfix,#folddiff,button.fold{display:none}}
</style>""".replace("/*LIGHT*/", LIGHT)

SCRIPT = """<button id=foldfix></button><button id=folddiff></button><script>
// Sections the user opened or closed are remembered per page, against how the page first draws them (code diffs
// open, the rest folded). Each <details> is keyed by its summaries' text, outermost first, plus how many earlier
// sections share that text. A numbered section is left out of the keys of what is inside it.
const store = "open:" + location.pathname;
let keyed = new Map();
const label = d => [...(d.querySelector(":scope>summary")?.childNodes || [])]
  .filter(n => !n.classList?.contains("mk") && !n.classList?.contains("tag")).map(n => n.textContent).join("");
function reopen() {
  const seen = {};
  keyed = new Map();
  for (const d of document.querySelectorAll("details")) {
    d.dataset.dflt ??= d.open ? "1" : "";
    const names = [];
    for (let e = d; e; e = e.parentElement.closest("details:not(.sec)")) names.unshift(label(e));
    const name = names.join(" / ");
    seen[name] = (seen[name] || 0) + 1;
    keyed.set(d, `${name} #${seen[name]}`);
  }
  let saved = JSON.parse(localStorage.getItem(store) || "{}");
  if (Array.isArray(saved)) saved = Object.fromEntries(saved.map(k => [k, true]));
  for (const [d, key] of keyed) if (key in saved) d.open = saved[key];
}
reopen();
document.addEventListener("toggle", () => {
  let saved = JSON.parse(localStorage.getItem(store) || "{}");
  if (Array.isArray(saved)) saved = Object.fromEntries(saved.map(k => [k, true]));
  for (const [d, key] of keyed) {
    if (d.open === !!d.dataset.dflt) delete saved[key]; else saved[key] = d.open;
  }
  localStorage.setItem(store, JSON.stringify(saved));
  placeFold();
}, true);

// Two collapse buttons pinned to the right edge: one for the open walkthrough the middle of the screen is in,
// one for the open diff inside it. Each closes only its own section.
const fold = document.getElementById("foldfix"), foldDiff = document.getElementById("folddiff");
let showing = null, showingDiff = null;
function atMiddle(selector) {
  return [...document.querySelectorAll(selector)].find(d => {
    const r = d.getBoundingClientRect();
    return r.top < innerHeight / 2 && r.bottom > innerHeight / 2;
  }) || null;
}
function placeFold() {
  showing = atMiddle("tr.wt>td>details[open]");
  showingDiff = showing && atMiddle("tr.wt details.dx[open]");
  fold.style.display = showing ? "block" : "none";
  foldDiff.style.display = showingDiff ? "block" : "none";
  if (showing) fold.textContent = "Collapse " + showing.querySelector(":scope>summary").textContent;
  if (showingDiff) foldDiff.textContent = "Collapse " + showingDiff.querySelector(":scope>summary").textContent;
}
fold.onclick = () => {
  const row = showing.closest("tr").previousElementSibling;
  showing.open = false;
  row.scrollIntoView({block: "center"});
  placeFold();
};
foldDiff.onclick = () => {
  showingDiff.open = false;
  showingDiff.scrollIntoView({block: "center"});
  placeFold();
};
addEventListener("scroll", placeFold, {passive: true});
addEventListener("resize", placeFold);
addEventListener("toggle", placeFold, true);
placeFold();

document.addEventListener("selectionchange", () => {
  if (!window.CSS || !CSS.highlights) return;
  CSS.highlights.delete("same");
  const word = String(getSelection()).trim();
  if (!/^\\w{2,}$/.test(word)) return;
  const find = new RegExp(`(?<!\\\\w)${word}(?!\\\\w)`, "g"), ranges = [];
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node; (node = walk.nextNode()) && ranges.length < 5000;) {
    for (const m of node.data.matchAll(find)) {
      const r = new Range(); r.setStart(node, m.index); r.setEnd(node, m.index + word.length); ranges.push(r);
    }
  }
  CSS.highlights.set("same", new Highlight(...ranges));
});

// Matrix rows not seen in this browser before, or seen at another head, and walkthroughs newly ready to approve
// stay marked until looked at: hovered, clicked, or half on screen for 4 seconds.
const freshStore = "seen:" + location.pathname, keyOf = new Map(), watched = new Map();
const arm = x => watched.set(x, document.hidden ? 0 : setTimeout(() => looked(x), 4000));
const watcher = new IntersectionObserver(entries => {
  for (const e of entries) {
    clearTimeout(watched.get(e.target));
    watched.delete(e.target);
    if (e.isIntersecting) arm(e.target);
  }
}, {threshold: 0.5});
document.addEventListener("visibilitychange", () => {
  for (const x of watched.keys()) clearTimeout(watched.get(x)), arm(x);
});
function looked(x) {
  if (!keyOf.has(x)) return;
  const known = new Set(JSON.parse(localStorage.getItem(freshStore) || "[]"));
  localStorage.setItem(freshStore, JSON.stringify([...known.add(keyOf.get(x))]));
  keyOf.delete(x);
  watcher.unobserve(x);
  clearTimeout(watched.get(x));
  watched.delete(x);
  x.classList.remove("fresh");
  x.querySelector(".tag")?.remove();
}
function fresh() {
  watcher.disconnect();
  for (const t of watched.values()) clearTimeout(t);
  watched.clear();
  keyOf.clear();
  const items = [...document.querySelectorAll("#live tr[data-pr]")].map(r => [r, r.dataset.pr, `pr${r.dataset.pr}@${r.dataset.head}`])
    .concat([...document.querySelectorAll("#live tr[data-approvable]")]
      .map(r => [r.querySelector("summary"), r.dataset.wt, `ready${r.dataset.wt}@${r.dataset.approvable}`]));
  const stored = localStorage.getItem(freshStore), shown = new Set(items.map(i => i[1]));
  const known = JSON.parse(stored || "[]").filter(k => shown.has(k.match(/[0-9]+/)[0]));
  if (stored === null) known.push(...items.map(i => i[2]));
  localStorage.setItem(freshStore, JSON.stringify(known));
  for (const [x, pr, key] of items) {
    if (known.includes(key)) continue;
    const tag = document.createElement("span");
    tag.className = "tag";
    tag.textContent = key.startsWith("ready") ? "ready to approve" : known.some(k => k.startsWith(`pr${pr}@`)) ? "updated" : "new";
    (x.matches("summary") ? x : [...x.cells].find(c => c.textContent.includes("#" + pr)) || x.cells[0]).append(tag);
    x.classList.add("fresh");
    keyOf.set(x, key);
    watcher.observe(x);
    x.addEventListener("pointerenter", () => looked(x), {once: true});
    x.addEventListener("click", () => looked(x), {once: true});
  }
}
if (document.getElementById("live")) fresh();

const before = new WeakMap(), folds = new WeakMap();
document.addEventListener("htmx:beforeRequest", e => {
  const form = e.detail.elt;
  if (!form.matches("form.ap")) return;
  saving++;
  clicks++;
  const approve = form.elements.action.value === "approve";
  const spots = [...document.querySelectorAll(`[data-item="${form.dataset.item}"]`)];
  before.set(form, spots.map(s => [s, s.innerHTML]));
  if (approve) folds.set(form, form.closest("tr.wt details"));
  for (const s of spots) {
    if (s.matches(".mk")) s.textContent = approve ? " · approved" : "";
    if (!s.matches("form.ap")) continue;
    s.querySelector(".msg")?.remove();
    const state = s.querySelector("span"), button = s.querySelector("button");
    state.className = approve ? "ok" : "";
    state.textContent = approve ? "Approved (saving…)." : "Not approved (saving…).";
    button.textContent = approve ? "Withdraw approval" : "Approve";
    button.disabled = true;
  }
});
document.addEventListener("htmx:beforeSwap", e => {
  if (!e.detail.elt.matches("form.ap") || !e.detail.shouldSwap) return;
  const t = document.createElement("template");
  t.innerHTML = e.detail.serverResponse;
  for (const x of t.content.querySelectorAll("[hx-swap-oob]"))
    if (!document.querySelector(x.getAttribute("hx-swap-oob").split(":")[1])) x.remove();
  e.detail.serverResponse = t.innerHTML;
});
document.addEventListener("htmx:afterRequest", e => {
  const form = e.detail.requestConfig.elt, saved = before.get(form);
  if (!saved) return;
  before.delete(form);
  saving--;
  const d = folds.get(form);
  folds.delete(form);
  if (e.detail.successful) {
    // An approved walkthrough is done with: fold it and bring its matrix row back into view.
    if (d && d.open) { d.open = false; d.closest("tr").previousElementSibling.scrollIntoView({block: "center"}); }
    return;
  }
  for (const [s, was] of saved) s.innerHTML = was;
  const msg = document.createElement("span"), xhr = e.detail.xhr;
  msg.className = "bad msg";
  msg.textContent = xhr.status ? xhr.responseText : "Could not reach the dashboard. Reload the page to see what was recorded.";
  form.append(msg);
});

// The matrix redraws itself when the server has a new one (it answers 204 until then): open sections come back
// from their memory and the row at the top of the screen stays put. A redraw is dropped while an approval is being
// saved or if one was clicked since it was asked for; the next poll fetches it again.
let saving = 0, clicks = 0, asked = 0, anchors = null;
const twin = x => x.dataset.pr || x.dataset.wt
  ? () => document.querySelector(`#live tr[data-${x.dataset.pr ? "pr" : "wt"}="${x.dataset.pr || x.dataset.wt}"]`)
  : (text => () => [...document.querySelectorAll(`#live > ${x.tagName}`)].find(y => y.textContent === text))(x.textContent);
document.addEventListener("htmx:beforeRequest", e => {
  if (e.detail.elt.id === "live") asked = clicks;
});
document.addEventListener("htmx:configRequest", e => {
  if (e.detail.elt.id === "live")
    e.detail.parameters.have = [...document.querySelectorAll("#live [hx-preserve]")].map(x => x.id).join(" ");
});
document.addEventListener("htmx:beforeSwap", e => {
  if (e.detail.elt.id !== "live" || !e.detail.shouldSwap) return;
  if (saving || asked !== clicks) return e.detail.shouldSwap = false;
  const rows = [...document.querySelectorAll("#live tr[data-pr], #live tr[data-wt], #live > *")]
    .sort((a, b) => !!b.closest("tr") - !!a.closest("tr"));
  anchors = !scrollY ? [] : rows.map(x => [x, x.getBoundingClientRect()]).filter(([, r]) => r.bottom > 0 && r.top < innerHeight)
    .map(([x, r]) => [twin(x), r.top]);
});
document.addEventListener("htmx:afterSwap", () => {
  if (!anchors) return;
  const kept = anchors;
  anchors = null;
  reopen();
  fresh();
  const [find, top] = kept.find(([find]) => find()) || [];
  if (find) scrollBy(0, find().getBoundingClientRect().top - top);
  placeFold();
});
// The top bar marks where the reader is: the project, and the section whose address the page's starts with.
for (const nav of document.querySelectorAll("header.top nav")) {
  const here = [...nav.querySelectorAll("a")].filter(a => location.pathname.startsWith(a.pathname))
    .sort((a, b) => b.pathname.length - a.pathname.length)[0];
  here?.classList.add("here");
}
document.getElementById("theme").onclick = () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === "light" ? "dark" : "light";
  try { localStorage.setItem("owner-dash-theme", root.dataset.theme) } catch (e) {}
};
</script>"""


def page(project, title, body):
    nav = "".join(f'<a href="/{p.name}/">{html.escape(p.name)}</a>' for p in sorted(ROOT.glob("*/")) if p.is_dir())
    sub = "" if not project else (f'<nav><a href="/{project}/">Matrix</a><a href="/{project}/walkthroughs/">Walkthroughs</a>'
                                  f'<a href="/{project}/reviews/">Reviews</a><a href="/{project}/proposals/">Proposals</a>'
                                  f'<a href="/{project}/reports/">Reports</a><a href="/{project}/brief">Brief</a>'
                                  f'<a href="/{project}/disk">Disk</a></nav>')
    return (f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title>{STYLE}"
            f'<script src="/static/htmx.min.js"></script><header class=top><nav class=proj>{nav}</nav>{sub}'
            f'<button id=theme title="Switch between light and dark">light / dark</button></header>{body}{SCRIPT}')


BRIEFS = briefs.Briefs()


def local(at):
    return datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone().strftime("%m-%d %H:%M")


@functools.lru_cache(maxsize=4096)
def answer_html(text):
    return render(text)


def briefs_page(project):
    """The owner's questions and what sessions answered, by session, each in full and open, folding to one line:
    those of one project's sessions, or without a project those of sessions that belong to none."""
    def fold(kind, head, text, body):
        first = html.escape(briefs.short(text, 160))
        return f"<details class={kind} open><summary>{head}<span class=first>{first}</span></summary>{body}</details>"

    def entry(q):
        asked = "\n\n".join(q["asked"])
        title = briefs.short(" / ".join(q["asked"]), 160) or asked
        full = f"<strong class=asked>{html.escape(asked)}</strong>"
        answers = [(local(at), text, answer_html(text)) for at, text in q["answers"]]
        body = answers[0][2] if len(answers) == 1 else "".join(
            fold("an", f"<span class=when>{at}</span>", text, shown) for at, text, shown in answers)
        return fold("qa", f'<span class=when>{q["n"]} · {answers[-1][0]}</span>'
                          f"{full}<strong class=first>{html.escape(title)}</strong>", answers[-1][1], body)
    every = "document.querySelectorAll('details.qa').forEach(d=>d.open={})"
    sessions, others = {}, 0
    for q in BRIEFS.questions(projects_known()):
        if q["project"] == project:
            sessions.setdefault(q["session"], []).append(q)
        others += q["project"] is None
    whose = f"{html.escape(project)} sessions" if project else "sessions that belong to no project here"
    more = f'<p><a href="/brief">{others} more</a> from sessions that belong to no project here.</p>' if project and others else ""
    return page(project, "Brief", f"<h1>Brief</h1><p>The last two weeks in {whose}, latest "
                f'answer first. <button class=fold onclick="{every.format("false")}">Collapse all</button> '
                f'<button class=fold onclick="{every.format("true")}">Expand all</button></p>'
                + "".join(fold("ses", f'<strong>{html.escape(qs[0]["title"])}</strong>', qs[0]["answers"][-1][1],
                               "".join(map(entry, qs))) for qs in sessions.values()) + more)


def disk_page(project):
    """Free space, and the old scratch of everyone on this machine for the owner to choose from. Deletes nothing."""
    space = ""
    if disk.WINDOWS.is_dir():
        back = disk.returnable()
        space = f"<p>C: has {disk.free():.0f} GB free." + (
            f" Compacting WSL would give back about {back:.0f} GB, plus anything deleted from the list below." if back else "") + "</p>"
    out = ROOT / "scratch.json"
    if not out.is_file():
        return page(project, "Disk", f"<h1>Disk</h1>{space}<p>Scratch has not been measured yet. It is measured once a day.</p>")
    rows, small, count = disk.leftovers(out)
    table = "".join(f'<tr><td>{r["gb"]:.1f} GB</td><td>{(time.time() - r["changed"]) / disk.DAY:.0f} days ago</td>'
                    f'<td>{html.escape(r["path"])}</td><td>{"yes" if (Path(r["path"]) / ".git").exists() else ""}</td></tr>' for r in rows)
    return page(project, "Disk", f"<h1>Disk</h1>{space}<h2>Old scratch: {sum(r['gb'] for r in rows) + small:.0f} GB</h2>"
                f"<p>Nothing inside these changed for {disk.OLD_DAYS} days, which does not mean nobody needs them. Measured {time.strftime('%m-%d %H:%M', time.localtime(out.stat().st_mtime))}. "
                "Nothing is deleted from here: tell a session which ones can go, and it checks each for unsaved work first.</p>"
                f"<table><tr><th>Size</th><th>Last change</th><th>Folder</th><th>Git checkout</th></tr>{table}</table>"
                f"<p>And {count} smaller ones, {small:.0f} GB together.</p>")


def pr_number(path):
    return int(re.sub(r"\D", "", path.stem) or 0)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parts = [unquote(p) for p in self.path.split("?")[0].split("/")]
        parts = [p for p in parts if p and p not in (".", "..") and "/" not in p]
        projects = [p.name for p in ROOT.iterdir() if p.is_dir()] if not parts else []
        if len(projects) == 1:
            parts = projects
        elif not parts:
            return self.send(page(None, "owner-dash", "<p>Pick a project above.</p>"))
        if parts == ["static", "htmx.min.js"]:
            return self.send(HTMX.read_text(encoding="utf-8"), kind="text/javascript; charset=utf-8")
        if parts == ["brief"]:
            return self.send(briefs_page(None))
        project = parts[0]
        parts[1:2] = [kind_arg(p) for p in parts[1:2]]
        base = ROOT / project
        if not base.is_dir():
            return self.send(page(None, "Not found", "<p>No such project.</p>"), 404)
        if len(parts) == 1:
            return self.send(page(project, f"{project} matrix", live(project, base)))
        if parts[1:] == ["brief"]:
            return self.send(briefs_page(project))
        if parts[1:] == ["disk"]:
            return self.send(disk_page(project))
        if parts[1] == "live":
            query = parse_qs(self.path.partition("?")[2])
            if query.get("since") == [stamp(base)]:
                self.send_response(204)
                return self.end_headers()
            return self.send(live(project, base, set(query.get("have", [""])[0].split())))
        folder = base / parts[1]
        if parts[1] not in (f"{k}s" for k in KINDS):
            return self.send(page(project, "Not found", "<p>Not found.</p>"), 404)
        if len(parts) == 2 and parts[1] in ("briefs", "reports"):
            files = sorted(folder.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True) if folder.is_dir() else []
            body = f"<h1>{shown(parts[1]).title()}</h1><ul>" + "".join(
                f'<li><a href="/{project}/{shown(parts[1])}/{f.name}">{html.escape(f.stem)}</a>{badge(f) if parts[1] == "briefs" else ""}'
                f'<span class=when>{time.strftime("%m-%d %H:%M", time.localtime(f.stat().st_mtime))}</span></li>'
                for f in files) + "</ul>"
            return self.send(page(project, shown(parts[1]), body))
        if len(parts) == 2:
            files = sorted(folder.glob("pr*.md"), key=pr_number, reverse=True) if folder.is_dir() else []
            still_open = open_prs(base)

            def items(chosen):
                return "".join(
                    f'<li><a href="/{project}/{parts[1]}/{f.name}">#{pr_number(f)}</a>{badge(f) if parts[1] == "walkthroughs" else ""}'
                    f'<span class=when>{time.strftime("%m-%d %H:%M", time.localtime(f.stat().st_mtime))}</span></li>'
                    for f in chosen)
            done = [f for f in files if still_open is not None and str(pr_number(f)) not in still_open]
            body = f"<h1>{parts[1].title()}</h1><ul>{items([f for f in files if f not in done])}</ul>"
            if done:
                body += f"<details class=dx><summary>Merged or closed ({len(done)})</summary><ul>{items(done)}</ul></details>"
            return self.send(page(project, parts[1], body))
        if len(parts) == 4 and parts[2].endswith(".files"):
            return self.send_file(folder / parts[2] / parts[3])
        path = folder / parts[2]
        if len(parts) != 3 or not path.is_file():
            return self.send(page(project, "Not found", "<p>Not found.</p>"), 404)
        body = render_walkthrough(path)[0] if parts[1] == "walkthroughs" else link_files(path, render(path.read_text(encoding="utf-8")))
        if parts[1] in ("walkthroughs", "briefs"):
            body = approval_html(path) + body
        self.send(page(project, path.stem, body))

    def do_POST(self):
        """An approve or withdraw click. Refused unless it comes from this dashboard's own page (same origin) and
        names the version that page showed, so a stale tab cannot approve a newer head or brief."""
        parts = [unquote(p) for p in self.path.split("?")[0].split("/") if p]
        host = f"http://{self.headers.get('Host', '')}"
        htmx = self.headers.get("HX-Request") == "true"
        if len(parts) != 2 or parts[1] != "approve" or parts[0] in (".", "..") or "/" in parts[0] \
                or self.headers.get("Origin") != host or not (ROOT / parts[0]).is_dir():
            return self.send("Refused." if htmx else page(None, "Refused", "<p>Refused.</p>"), 403)
        form = parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode())
        kind, name, seen, action = (form.get(k, [""])[0] for k in ("kind", "name", "version", "action"))
        valid = (kind == "pr" and name.isdigit()) or (kind == "brief" and BRIEF_NAME.fullmatch(name))
        path = valid and target(parts[0], "walkthrough" if kind == "pr" else "brief", name)
        if not path or action not in ("approve", "withdraw") or not path.is_file() or version(path) != seen:
            stale = "This page is out of date. Reload it and look again."
            return self.send(stale if htmx else page(parts[0], "Out of date", f"<p>{stale}</p>"), 409)
        record(parts[0], kind, name, seen, action, "dashboard")
        if htmx:
            return self.send(standing_update(path))
        back = self.headers.get("Referer", "")
        self.send_response(303)
        self.send_header("Location", back[len(host):] if back.startswith(host + "/") else f"/{quote(parts[0])}/")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send(self, body, status=200, kind="text/html; charset=utf-8"):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, path):
        if not path.is_file():
            return self.send(page(None, "Not found", "<p>Not found.</p>"), 404)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Disposition", f'{"inline" if picture(path) else "attachment"}; filename="{path.name}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def serve(args):
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "serve.json").write_text(json.dumps({"port": args.port}), encoding="utf-8")
    print(f"owner-dash: serving {ROOT} on http://localhost:{args.port}", flush=True)
    threading.Thread(target=briefs_page, args=(None,), daemon=True).start()  # the first read takes seconds
    ThreadingHTTPServer(("0.0.0.0", args.port), Handler).serve_forever()


WAKE_AFTER, WAKE_EVERY = 180, 1800
POWERSHELL = Path("/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe")
TOAST = """$t = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$x = $t.GetElementsByTagName('text'); [void]$x.Item(0).AppendChild($t.CreateTextNode('owner-dash'))
[void]$x.Item(1).AppendChild($t.CreateTextNode('{text}'))
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}}\\WindowsPowerShell\\v1.0\\powershell.exe').Show([Windows.UI.Notifications.ToastNotification]::new($t))"""


def inbox_lines(project):
    inbox = ROOT / project / "inbox.jsonl"
    return [f"owner-dash: the owner chose {d['action']} for {shown(d['kind'])} {d['name']} at {d['version']} ({d['at']}); "
            f"act on it, then: owner-dash --project {project} ack {shown(d['kind'])} {d['name']}"
            for d in map(json.loads, inbox.read_text(encoding="utf-8").splitlines() if inbox.is_file() else [])]


def projects_known():
    return sorted(p.name for p in ROOT.iterdir() if p.is_dir() and p.name != "live") if ROOT.is_dir() else []


def notice_lines(project):
    path = ROOT / project / "notices.jsonl"
    return [f"owner-dash: notice {d['id']} ({d['at']}): {d['text']} Once read: owner-dash --project {project} ack notice {d['id']}"
            for d in map(json.loads, path.read_text(encoding="utf-8").splitlines() if path.is_file() else [])]


def notice(args):
    """Leave one line for the session of every project (or of each --to project): `turn` prints it until that session
    acks it. A notice is kept apart from the approvals inbox, so it never wakes or resumes a session; it is read at
    the session's next turn (owner 2026-12-17: whoever merges tells the child sessions)."""
    known = projects_known()
    unknown = [p for p in args.to if p not in known]
    if unknown:
        sys.exit(f"owner-dash: no such project: {', '.join(unknown)} (known: {', '.join(known)})")
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    row = {"id": hashlib.sha256(f"{at}{args.text}".encode()).hexdigest()[:6], "at": at, "text": args.text.strip()}
    for project in args.to or known:
        with (ROOT / project / "notices.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")
    print(f"owner-dash: notice {row['id']} left for {', '.join(args.to or known)}")


def notify(text):
    """A Windows toast for the owner; nothing off WSL."""
    if POWERSHELL.is_file():
        subprocess.run([str(POWERSHELL), "-NoProfile", "-Command", TOAST.format(text=text.replace("'", "''"))],
                       cwd="/mnt/c", capture_output=True, timeout=30)


def wake(project, woken):
    """An approval waiting over WAKE_AFTER seconds while the session last told about it shows no heartbeat: resume that
    session headless with the approvals as its prompt, and tell the owner. At most once per WAKE_EVERY seconds, so a
    session that exits before finishing (a suite still running) is woken again until every approval is acked."""
    base, lines = ROOT / project, inbox_lines(project)
    inbox, mark = base / "inbox.jsonl", base / "wake.json"
    if not lines or time.time() - inbox.stat().st_mtime < WAKE_AFTER:
        return
    if mark.is_file() and time.time() - mark.stat().st_mtime < WAKE_EVERY:
        return
    session = json.loads((base / "session.json").read_text(encoding="utf-8")) if (base / "session.json").is_file() else None
    if session:
        beat = ROOT / "live" / f"{Path(session['file']).stem}.beat"
        if beat.is_file() and time.time() - beat.stat().st_mtime < WAKE_AFTER:
            return
    if session and Path(session["file"]).is_file():
        prompt = "\n".join(["The owner approved these while this session was down. Act on each now, then ack it:", *lines])
        claude = session.get("runtime") == "claude"
        if claude and subprocess.run(["pgrep", "-u", str(getuid()), "-x", "claude"], capture_output=True).returncode == 0:
            what = "a Claude Code session is open but idle; prompt it"
        else:
            command = (["claude", "--resume", Path(session["file"]).stem, "-p", prompt] if claude else
                       ["omp", "--resume", session["file"], "--cwd", session["cwd"], "--max-time", "90m", "-p", prompt])
            try:
                with (base / "wake.log").open("a", encoding="utf-8") as log:
                    woken.append(subprocess.Popen(command, cwd=session["cwd"], stdin=subprocess.DEVNULL, stdout=log,
                                                  stderr=subprocess.STDOUT, start_new_session=True))
                what = "the session was down, so a resume was started"
            except OSError as error:
                what = f"the session is down and a resume could not be started ({error}); start one"
    else:
        what = "no session is known to resume; start one"
    mark.write_text(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "what": what}), encoding="utf-8")
    print(f"owner-dash: {project}: {len(lines)} approval(s) waiting; {what}", flush=True)
    notify(f"{project}: {len(lines)} approval(s) waiting; {what}")


READY_EVERY, PRESENCE_EVERY = 900, 60


def ready(base):
    """{PR number: head} for the matrix's table rows with a posted walkthrough the owner has not approved."""
    matrix, found = base / "matrix.md", {}
    for line in matrix.read_text(encoding="utf-8").splitlines() if matrix.is_file() else []:
        m = re.search(r"#(\d+)", line) if line.startswith("|") else None
        path = m and base / "walkthroughs" / f"pr{m.group(1)}.md"
        if path and path.is_file():
            _, now, approved = standing(path)
            if now and not approved:
                found[m.group(1)] = now
    return found


def owner_idle():
    """Whether `owner-presence` says the owner is away; not knowing counts as here."""
    command = Path(__file__).resolve().parents[2] / "bin" / "owner-presence"
    out = subprocess.run([str(command)], capture_output=True, text=True, timeout=30)
    return out.returncode == 0 and json.loads(out.stdout)["state"] == "idle"


def announce(state):
    """One Windows toast for the PRs that became ready to approve since the last one: at most every READY_EVERY seconds,
    and held while the owner is away. `ready.json` keeps the heads already told, so each is told once."""
    mark = ROOT / "ready.json"
    told = json.loads(mark.read_text(encoding="utf-8")) if mark.is_file() else {}
    new = {p: {n: h for n, h in ready(ROOT / p).items() if told.get(p, {}).get(n) != h} for p in projects_known()}
    if not any(new.values()) or time.time() < state.get("next", 0):
        return
    state["next"] = time.time() + PRESENCE_EVERY
    lines = []
    for project, heads in new.items():
        still_open = open_prs(ROOT / project) if heads else None
        if heads and still_open is not None:
            told.setdefault(project, {}).update(heads)
            numbers = sorted((n for n in heads if n in still_open), key=int)
            lines += [f"{project} " + ", ".join(f"#{n}" for n in numbers)] if numbers else []
    if lines and owner_idle():
        return
    mark.write_text(json.dumps(told), encoding="utf-8")
    if lines:
        state["next"] = time.time() + READY_EVERY
        notify("Ready to approve: " + "; ".join(lines))


def watch(args):
    """Copy each project's new approval rows into its inbox.jsonl until acked, and wake the session when one waits. A
    per-project cursor survives restarts; `put` starts a new project's cursor, and a project seen for the first time
    without one starts at its current end, so history is not replayed. Chat approvals are recorded by the orchestrator itself and are skipped."""
    woken, state, space = [], {}, {}
    while True:
        for log in ROOT.glob("*/approvals.jsonl"):
            lines, cursor = log.read_text(encoding="utf-8").splitlines(), log.with_name("watch.cursor")
            seen = int(cursor.read_text()) if cursor.is_file() else len(lines)
            new = [line for line in lines[seen:] if json.loads(line).get("via") != "chat"]
            if new:
                with log.with_name("inbox.jsonl").open("a", encoding="utf-8") as inbox:
                    inbox.writelines(line + "\n" for line in new)
                print(f"owner-dash: {log.parent.name}: {len(new)} new approval row(s)", flush=True)
            cursor.write_text(str(len(lines)), encoding="utf-8")
            wake(log.parent.name, woken)
        try:
            announce(state)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(f"owner-dash: could not announce the PRs ready to approve: {error}", flush=True)
        try:
            disk.measure_daily(ROOT / "scratch.json", space)
            if low := disk.warning(space, owner_idle):
                print(f"owner-dash: {low}", flush=True)
                notify(low)
        except (OSError, subprocess.SubprocessError) as error:
            print(f"owner-dash: could not check C: for space: {error}", flush=True)
        for failed in [p for p in woken if p.poll()]:
            what = f"the session resume failed (exit {failed.returncode}); see */wake.log and start the session by hand"
            print(f"owner-dash: {what}", flush=True)
            notify(what)
        woken[:] = [p for p in woken if p.poll() is None]
        (ROOT / "watch.heartbeat").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
        time.sleep(args.every)


def posts_to(project, session):
    """Whether the project's last `put` came from this session or one of its subagents; omp keeps a subagent's session
    file in a folder named after its parent's."""
    poster = ROOT / project / "poster.txt"
    if not poster.is_file():
        return False
    by = Path(poster.read_text(encoding="utf-8").strip())
    return by == Path(session) or Path(session).with_suffix("") in by.parents


def turn(args):
    """One line per thing the orchestrator must act on before anything else: the dashboard or the watcher down, or an
    approval in the inbox not yet acted on. Outside a dashboard project's checkout, a named session is told of the
    projects it posts to (`posts_to`), and a caller naming no session of every project.
    With --session (the omp hook passes its session file each minute), it leaves that session's heartbeat, and a project
    whose approvals it reports remembers the session as the one `watch` resumes when it goes quiet."""
    known = projects_known()
    projects = ([args.project] if args.project in known
                else [p for p in known if posts_to(p, args.session)] if args.session else known)
    if not projects:
        return
    if args.session:
        (ROOT / "live").mkdir(exist_ok=True)
        (ROOT / "live" / f"{Path(args.session).stem}.beat").touch()
    out, served = [], ROOT / "serve.json"
    port = json.loads(served.read_text(encoding="utf-8"))["port"] if served.is_file() else 8765
    try:
        urlopen(f"http://localhost:{port}/static/htmx.min.js", timeout=3).close()
    except OSError as e:
        out.append(f"owner-dash: the dashboard is not answering on :{port} ({e}); systemctl --user restart owner-dash")
    beat = ROOT / "watch.heartbeat"
    if not beat.is_file() or time.time() - beat.stat().st_mtime > 60:
        out.append("owner-dash: the approval watcher is not running; systemctl --user restart owner-dash-watch")
    for project in projects:
        lines = inbox_lines(project)
        if lines and args.session:
            (ROOT / project / "session.json").write_text(json.dumps(
                {"file": args.session, "cwd": args.session_cwd or str(Path.cwd()), "runtime": args.runtime}),
                encoding="utf-8")
        out += lines + notice_lines(project)
    print("\n".join(out), end="\n" if out else "")


def ack(args):
    read = args.kind == "notice"
    inbox = ROOT / args.project / ("notices.jsonl" if read else "inbox.jsonl")
    rows = inbox.read_text(encoding="utf-8").splitlines() if inbox.is_file() else []
    same = lambda d: d["id"] == args.name if read else (d["kind"], d["name"]) == (args.kind, args.name)
    keep = [r for r in rows if not same(json.loads(r))]
    if len(keep) == len(rows):
        sys.exit(f"owner-dash: no {'notice' if read else 'inbox approval for ' + shown(args.kind)} {args.name}")
    inbox.write_text("".join(r + "\n" for r in keep), encoding="utf-8")
    print(f"owner-dash: acked {shown(args.kind)} {args.name}; {len(keep)} left")


UNIT = """[Unit]
Description={description}

[Service]
ExecStart={command}
Environment="PATH={path}"
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
"""


def install(args):
    """`serve` and `watch` as systemd user services (start at boot with linger, restart on failure), and the omp hook that
    runs `turn` at the start of every main-session turn and every minute while the session is open."""
    here, units = Path(__file__).resolve().parent, Path.home() / ".config/systemd/user"
    command = here.parent.parent / "bin" / "owner-dash"
    units.mkdir(parents=True, exist_ok=True)
    (units / "owner-dash.service").write_text(
        UNIT.format(description="Owner dashboard", command=f"{command} serve --port {args.port}", path=environ["PATH"]),
        encoding="utf-8")
    (units / "owner-dash-watch.service").write_text(
        UNIT.format(description="Owner dashboard approval watcher", command=f"{command} watch", path=environ["PATH"]),
        encoding="utf-8")
    hook = Path.home() / ".omp/agent/hooks/pre/owner-dash-turn.ts"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(f'export {{ default }} from "{here / "omp_turn_hook.ts"}";\n', encoding="utf-8")
    user = environ["USER"]
    if subprocess.run(["loginctl", "enable-linger", user]).returncode:
        sys.exit(f"owner-dash: could not turn on linger, so the services would stop at logout; run: "
                 f"sudo loginctl enable-linger {user}, then install again")
    run_dir = Path(f"/run/user/{getuid()}")
    for _ in range(20):
        if (run_dir / "bus").exists():
            break
        time.sleep(0.5)
    env = {"XDG_RUNTIME_DIR": str(run_dir), "DBUS_SESSION_BUS_ADDRESS": f"unix:path={run_dir / 'bus'}", **environ}
    for cmd in (["systemctl", "--user", "daemon-reload"],
                ["systemctl", "--user", "enable", "--now", "owner-dash.service", "owner-dash-watch.service"]):
        subprocess.run(cmd, check=True, env=env)
    print(f"owner-dash: services enabled (dashboard on :{args.port}), linger on; omp hook at {hook}")


def kept_diff(project, number):
    return ROOT / project / "approved" / f"pr{number}.diff"


def record(project, kind, name, seen, action, via):
    if kind == "pr" and action == "approve":  # what the owner saw, for `merge` to compare with
        kept = kept_diff(project, name)
        kept.parent.mkdir(exist_ok=True)
        shutil.copy2(target(project, "walkthrough", name).with_suffix(".diff"), kept)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    with (ROOT / project / "approvals.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps({"kind": kind, "name": name, "version": seen, "action": action, "at": stamp,
                              "via": via}) + "\n")


def record_chat(args):
    """An approval the owner gave in chat, pinned to what is posted now so the page shows it."""
    path = target(args.project, "walkthrough" if args.kind == "pr" else "brief", args.name)
    now = version(path) if path.is_file() else None
    if now is None:
        sys.exit(f"owner-dash: nothing approvable posted at {path}")
    record(args.project, args.kind, args.name, now, args.action, "chat")
    print(f"{shown(args.kind)} {args.name} {args.action} at {now} (chat)")


def approved_diff(project, number, decision):
    """The diff the owner approved, or None. An approval from before diffs were kept has it only while the
    walkthrough is still posted at that head."""
    for path in (kept_diff(project, number), target(project, "walkthrough", number).with_suffix(".diff")):
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        if decision and text.startswith(f"# head {decision['version']} "):
            return text
    return None


def merge(args):
    repo, log = repo_of(args), ROOT / args.project / "merges.jsonl"
    if not repo:
        sys.exit("owner-dash: no --repo and none known")
    decision = decisions(ROOT / args.project).get(("pr", args.n))
    try:
        head, draft = merge_gate.passed(repo, args.n, decision, approved_diff(args.project, args.n, decision))
        with log.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"pr": args.n, "head": head, "approved": decision["version"],
                                  "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}) + "\n")
        if not args.check:
            merge_gate.merge(repo, args.n, head, draft)
    except merge_gate.Refused as refusal:
        sys.exit(f"REFUSED {refusal}")
    print(f"{'OK to merge' if args.check else 'MERGED'} #{args.n} at {head}")


def merges(args):
    log = ROOT / args.project / "merges.jsonl"
    if not log.is_file():
        return print("nothing has gone through `merge` yet")
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    try:
        print("\n".join(merge_gate.skipped(repo_of(args), rows)) or "none skipped the gate")
    except merge_gate.Refused as refusal:
        sys.exit(f"owner-dash: {refusal}")


def list_approvals(args):
    base = ROOT / args.project
    for (kind, name), d in sorted(decisions(base).items()):
        path = target(args.project, "walkthrough" if kind == "pr" else "brief", name)
        now = version(path) if path.is_file() else None
        state = "current" if now == d["version"] else f"STALE: posted is now {now}"
        print(f"{shown(kind)} {name} {d['action']} {d['version']} {d['at']} ({state})")


def main():
    parser = argparse.ArgumentParser(prog="owner-dash")
    parser.add_argument("--project", default=None)
    parser.add_argument("--repo", default=None, help="GitHub owner/name for diffs; remembered per project")
    parser.add_argument("--base", default=None,
                        help="diff a stacked PR against this branch, not main; remembered per walkthrough")
    sub = parser.add_subparsers(dest="command", required=True)
    p_put = sub.add_parser("put")
    p_show = sub.add_parser("show")
    for p in (p_put, p_show):
        p.add_argument("kind", type=kind_arg, choices=(*KINDS, "matrix"), metavar="{walkthrough,review,proposal,report,matrix}")
        p.add_argument("rest", nargs="*")
    sub.add_parser("serve").add_argument("--port", type=int, default=8765)
    p_turn = sub.add_parser("turn", help="what to act on before anything else this turn; silent when all is well")
    p_turn.add_argument("--session", help="the session file asking (heartbeat; the session watch resumes)")
    p_turn.add_argument("--runtime", choices=("omp", "claude"), default="omp", help="how watch resumes that session")
    p_turn.add_argument("--session-cwd")
    sub.add_parser("watch").add_argument("--every", type=int, default=10)
    p_ack = sub.add_parser("ack", help="an inbox approval has been acted on, or a notice read")
    p_ack.add_argument("kind", type=kind_arg, choices=("pr", "brief", "notice"), metavar="{pr,proposal,notice}")
    p_ack.add_argument("name")
    p_notice = sub.add_parser("notice", help="one line for every project's session to read at its next turn")
    p_notice.add_argument("text")
    p_notice.add_argument("--to", action="append", default=[], metavar="PROJECT", help="only this project (repeatable)")
    sub.add_parser("install", help="serve and watch as systemd user services, and the omp turn hook").add_argument(
        "--port", type=int, default=8765)
    p_put.add_argument("--attach", action="append", default=[], help="file shown with a walkthrough (repeatable)")
    p_show.set_defaults(attach=[])
    sub.add_parser("check", help="refetch a posted walkthrough's diff and run its checks").add_argument("n")
    sub.add_parser("approvals", help="each PR's and proposal's latest decision, and whether it matches what is posted")
    p_merge = sub.add_parser("merge", help="merge a PR that passes every check, or refuse it by name")
    p_merge.add_argument("n")
    p_merge.add_argument("--check", action="store_true", help="only check; the project's own command merges")
    sub.add_parser("merges", help="merged PRs that never passed `merge`")
    p_rec = sub.add_parser("record", help="record an approval or withdrawal the owner gave in chat")
    p_rec.add_argument("action", choices=("approve", "withdraw"))
    p_rec.add_argument("kind", type=kind_arg, choices=("pr", "brief"), metavar="{pr,proposal}")
    p_rec.add_argument("name")
    args = parser.parse_args()
    args.project = args.project or default_project()
    commands = {"serve": serve, "watch": watch, "turn": turn, "ack": ack, "install": install, "notice": notice,
                "merge": merge, "merges": merges}
    if args.command in commands:
        return commands[args.command](args)
    if args.command == "approvals":
        return list_approvals(args)
    if args.command == "record":
        return record_chat(args)
    if args.command == "check":
        args.number = args.n
        path = target(args.project, "walkthrough", args.n)
        if not path.is_file():
            sys.exit(f"owner-dash: nothing posted at {path}")
        if not fetch_diff(args):
            sys.exit(1)
        failed, report = coverage_report(path)
        print(report)
        sys.exit(1 if failed else 0)
    need = (1 if args.kind == "matrix" else 2) - (args.command == "show")
    if len(args.rest) != need:
        key = {"matrix": "", "brief": "<name> "}.get(args.kind, "<N> ")
        parser.error(f"{args.command} {args.kind} takes {key}{'<file|->' if args.command == 'put' else ''}".strip())
    args.number = None if args.kind == "matrix" else args.rest[0]
    args.file = args.rest[-1] if args.command == "put" else None
    (put if args.command == "put" else show)(args)


if __name__ == "__main__":
    main()
