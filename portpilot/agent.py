"""AI patch stage: when the fix catalogue has nothing left to try, ask a language model for a source patch.

The model sees the project's own compiler errors and the upstream source lines around them, never QNX SDP files:
diagnostics that point into the SDP are dropped before the prompt is built. Its answer must be a unified diff. A diff that
advances the build is kept as a build candidate; a diff that does not is reverted. Target triage is a separate decision.

Backends (PORTPILOT_LLM): claude-cli (default; the local Claude Code CLI in print mode with no tools, model
PORTPILOT_LLM_MODEL, optional PORTPILOT_LLM_EFFORT) or openai
(any OpenAI-compatible chat endpoint, including a local Ollama: PORTPILOT_LLM_BASE_URL, PORTPILOT_LLM_MODEL).
"""
import json
import os
import re
import subprocess
import urllib.request
from pathlib import Path

ERROR = re.compile(r"^(?P<file>(?:[A-Za-z]:)?[^:\n]+?):(?P<line>\d+):(?P<col>\d+): (?:fatal )?error: (?P<msg>.+)$", re.M)
CMAKE_ERROR = re.compile(r"^CMake Error at (?P<file>[^\n]+?):(?P<line>\d+) \((?P<cmd>\w+)\):\n(?P<msg>(?: {2}.*\n?)+)", re.M)
UNDEFINED = re.compile(r"undefined reference to `([^']+)'")
MISSING_LIB = re.compile(r"cannot find -l([A-Za-z0-9_+.-]+)")
EXTERNAL_STEP = re.compile(r"FAILED: .*?-stamp[/\\]([A-Za-z0-9_.+-]+?)-(download|update|patch|configure|build|install)\b")
MISSING_INPUT = re.compile(r"ninja: error: '([^']+)', needed by '([^']+)', missing and no known rule to make it")
SDP_MARKERS = ("qnx800", "/target/qnx/", "\\target\\qnx\\", "/host/win64/", "\\host\\win64\\")
MAX_ERRORS = 8
CONTEXT = 12
WHOLE_FILE = 200   # files this short go into the prompt whole, so a rewrite is possible

QNX_FACTS = """Porting notes for this build: QNX SDP 8.0, qcc (GCC 12.2), libc++.
Use -D_QNX_SOURCE for the POSIX and BSD declarations needed by the project and -lsocket for socket references.
When a diagnostic points to a Linux-specific header or event API, look for the project's existing portable backend,
such as poll or select. Remove unnecessary link flags when the project's symbols already resolve in its libc link.
Use __QNX__ to scope a source change intended for this port.
The libarchive port opens directories with O_DIRECTORY for the *at() calls. Its filesystem-query wrappers can open
a separate O_RDONLY descriptor for the same directory to use with fstatvfs() and fpathconf().
For Cyclone DDS, the port uses the io-sock path: its getifaddrs() code selects AF_LINK entries for interface counters
instead of using the project's older io-pkt devctl path."""

PROMPT = """You are porting the open-source project {name} ({ref}) to QNX 8.0. The build still fails after these
QNX fixes were applied: {applied}.

{facts}

{errors}

Reply with one unified diff in git format (a/ and b/ prefixes, paths relative to the project root), or UNFIXABLE.
Make the smallest change that lets this code build and behave correctly on QNX. Guard QNX-only code with
#if defined(__QNX__) so other platforms are unaffected. Keep features, tests and expected results intact."""


SYSTEM = ("You are a porting engineer answering one request. You cannot run commands, open files or browse; everything "
          "available is in the message. Answer with the requested unified diff only, or with the single word UNFIXABLE "
          "when the message asks for that option.")


def _from_sdp(path):
    return any(m in path for m in SDP_MARKERS)


def collect_errors(log, project_root):
    """[(relative file, line, message)] for distinct errors in the project's own files."""
    root = project_root.replace("\\", "/").rstrip("/") + "/"
    out, seen = [], set()
    for m in CMAKE_ERROR.finditer(log):   # configure errors come first: nothing compiles until they are fixed
        f = m["file"].replace("\\", "/")
        if _from_sdp(f) or "/share/cmake" in f.lower():
            continue
        rel = f[len(root):] if f.lower().startswith(root.lower()) else f
        msg = " ".join(m["msg"].split())
        if (rel, msg) not in seen:
            seen.add((rel, msg))
            out.append((rel, int(m["line"]), f"CMake {m['cmd']}: {msg}"))
    for m in ERROR.finditer(log):
        f = m["file"].replace("\\", "/")
        if _from_sdp(f):
            continue
        rel = f[len(root):] if f.lower().startswith(root.lower()) else f
        key = (rel, m["msg"].strip())
        if key in seen:
            continue
        seen.add(key)
        out.append((rel, int(m["line"]), m["msg"].strip()))
        if len(out) >= MAX_ERRORS:
            break
    return out


def undefined_symbols(log):
    return sorted(set(UNDEFINED.findall(log)))[:20]


def missing_inputs(log):
    """Build inputs no rule produces, e.g. a library an ExternalProject builds without declaring it: (input, needed by)."""
    return sorted(set(MISSING_INPUT.findall(log)))[:5]


def failed_external_steps(log):
    """ExternalProject steps that failed, e.g. a test framework the project downloads and builds: (project, step)."""
    return sorted(set(EXTERNAL_STEP.findall(log)))[:3]


def missing_libraries(log):
    """Libraries the linker could not locate in this build."""
    return sorted(set(MISSING_LIB.findall(log)))[:10]


def build_prompt(name, ref, applied, errors, snippets, symbols, symbol_notes="", libraries=(), library_notes="",
                 inputs=(), input_notes="", installed=(), external=(), external_notes=""):
    parts = ["Build errors (paths relative to the project root) with the source around each one:"] if errors else []
    if installed:
        parts.insert(0, "Ports already built for QNX and installed for this build: " + ", ".join(installed)
                     + ". Their headers, static libraries, CMake package files and pkg-config .pc files are under the "
                       "toolchain's CMake find root, so find_package(), find_library(), find_path() and pkg_check_modules() "
                       "find them; prefer them over downloading and building a copy during the build.")
    for (rel, line, msg), snip in zip(errors, snippets):
        parts.append(f"--- {rel}:{line}: error: {msg}\n{snip}")
    if symbols:
        parts.append("Undefined symbols at link time: " + ", ".join(symbols))
    if symbol_notes:
        parts.append("Where those symbols are defined, and the build-file lines that mention the defining files:\n"
                     + symbol_notes)
    if libraries:
        parts.append("Libraries missing at link time in this build: "
                     + ", ".join(f"-l{n}" for n in libraries))
    if library_notes:
        parts.append("Build-file lines that mention those libraries:\n" + library_notes)
    if inputs:
        parts.append("Build inputs that no rule produces (ninja): "
                     + "; ".join(f"{a} (needed by {b})" for a, b in inputs))
    if input_notes:
        parts.append("Build-file lines that mention those inputs:\n" + input_notes)
    if external:
        parts.append("ExternalProject steps that failed: " + ", ".join(f"{n} ({step})" for n, step in external))
    if external_notes:
        parts.append("Build-file lines that mention those external projects (edit these files):\n" + external_notes)
    return PROMPT.format(name=name, ref=ref, applied=", ".join(applied) or "none", facts=QNX_FACTS,
                         errors="\n\n".join(parts))


def extract_diff(text):
    """The unified diff in a model answer, with any Markdown fence removed; '' if there is none."""
    fence = re.search(r"```(?:diff|patch)?\n(.*?)```", text, re.S)
    body = fence.group(1) if fence else text
    start = re.search(r"^(diff --git |--- a/)", body, re.M)
    return body[start.start():].rstrip() + "\n" if start else ""


def ask(prompt):
    backend = os.environ.get("PORTPILOT_LLM", "claude-cli")
    if backend == "openai":
        base = os.environ.get("PORTPILOT_LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/")
        body = json.dumps({"model": os.environ["PORTPILOT_LLM_MODEL"], "temperature": 0,
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request(f"{base}/chat/completions", body, {"Content-Type": "application/json"})
        key = os.environ.get("PORTPILOT_LLM_API_KEY")
        if key:
            req.add_header("Authorization", f"Bearer {key}")
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.load(r)["choices"][0]["message"]["content"], os.environ["PORTPILOT_LLM_MODEL"]
    model = os.environ.get("PORTPILOT_LLM_MODEL", "claude-opus-5-5")
    env = {k: os.environ[k] for k in ("HOME", "USER", "PATH", "TMPDIR") if k in os.environ}
    cmd = ["claude", "--safe-mode", "-p", "--tools", "", "--model", model, "--output-format", "text",
           "--no-session-persistence", "--system-prompt", SYSTEM]
    if os.environ.get("PORTPILOT_LLM_EFFORT"):   # e.g. medium: faster answers for routine porting errors
        cmd += ["--effort", os.environ["PORTPILOT_LLM_EFFORT"]]
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, env=env, timeout=1800)
    if r.returncode != 0:
        raise RuntimeError(f"claude CLI failed: {r.stderr[-400:]}")
    return r.stdout, model


def patch_files(diff):
    return sorted(set(re.findall(r"^\+\+\+ b/(\S+)", diff, re.M)))


def build_candidate(step):
    """Older build logs called progress 'accepted'; neither form is a target verdict."""
    return step.get("candidate", step.get("accepted", False))


def save_round(dest: Path, k, prompt, answer, diff):
    dest.mkdir(parents=True, exist_ok=True)
    (dest / f"ai_round{k}_prompt.txt").write_text(prompt)
    (dest / f"ai_round{k}_answer.txt").write_text(answer)
    if diff:
        (dest / f"ai_round{k}.patch").write_text(diff)
