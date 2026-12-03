"""Write one self-contained HTML page from the port reports and target test runs in runs/.

usage: python -m portpilot.report [--runs runs] [--out runs/report.html]
The page lists each library with its build result per CPU, the fixes PortPilot applied, any AI patch rounds, and the
project's own test results on the QNX target. It carries no timing figures: the reports record host build times only,
and QNX performance results are not published.
"""
import argparse
import html
import json
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .agent import build_candidate
from .target import VERDICTS, library_coverage, parse_serial, serial_finished

CPUS = ("x86_64", "aarch64le")
ROOT = Path(__file__).resolve().parent.parent

CSS = """
:root { --ink:#1b1b1b; --muted:#5d5d5d; --line:#d9d9d6; --paper:#fbfbf9; --panel:#f1f1ee; --ok:#1f6f43; --bad:#a1281e;
        --warn:#8a5a00; color-scheme: light dark; }
@media (prefers-color-scheme: dark) { :root { --ink:#e8e8e4; --muted:#a3a39e; --line:#3a3a37; --paper:#151514;
        --panel:#1f1f1d; --ok:#6fcf97; --bad:#ff8a7a; --warn:#e3b45c; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink); font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 1080px; margin: 0 auto; padding: 32px 16px 64px; }
h1 { font-size: 26px; margin: 0 0 4px; letter-spacing: -0.01em; }
h2 { font-size: 17px; margin: 36px 0 10px; }
.lede { color: var(--muted); margin: 0 0 20px; max-width: 72ch; }
.facts { display: flex; flex-wrap: wrap; gap: 8px 28px; padding: 12px 0; border-top: 1px solid var(--line);
         border-bottom: 1px solid var(--line); font-size: 14px; }
.facts b { display: block; font-size: 22px; font-variant-numeric: tabular-nums; }
.facts span { color: var(--muted); }
.wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }
thead th { font-weight: 600; color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; }
th.library { min-width: 150px; }
th.library span { display: block; font-weight: 400; }
td.num { font-variant-numeric: tabular-nums; white-space: nowrap; }
.ok { color: var(--ok); } .bad { color: var(--bad); } .warn { color: var(--warn); } .muted { color: var(--muted); }
code, .mono { font: 13px/1.45 ui-monospace, "SF Mono", Menlo, Consolas, monospace; }
details { border-bottom: 1px solid var(--line); padding: 10px 0; }
summary { cursor: pointer; font-weight: 600; }
summary:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.round { margin: 8px 0 0 0; padding: 8px 12px; background: var(--panel); border-radius: 6px; }
.round p { margin: 2px 0; }
pre { margin: 6px 0 0; padding: 8px 10px; background: var(--panel); border-radius: 6px; overflow-x: auto; font-size: 12px; }
ul { margin: 4px 0; padding-left: 20px; }
footer { margin-top: 40px; color: var(--muted); font-size: 13px; }
.patch summary { font-weight: 400; color: var(--muted); font-size: 13px; }
.patch pre { max-height: 420px; }
pre .add { color: var(--ok); } pre .del { color: var(--bad); } pre .hunk { color: var(--muted); }
.nowrap { white-space: nowrap; }
.tag { display: inline-block; padding: 1px 7px; margin: 1px 2px 1px 0; border: 1px solid var(--line); border-radius: 10px;
       font-size: 12px; white-space: nowrap; }
.tag.ai { border-color: var(--ok); color: var(--ok); }
a { color: inherit; text-underline-offset: 2px; }
"""


USER_DIR = re.compile(r"([A-Za-z]:[/\\])Users[/\\][^/\\\s\"']+", re.I)


def _work_dir_pattern():
    try:
        from .host import from_env
        work = from_env().work
    except Exception:
        return None
    parts = [re.escape(x) for x in re.split(r"[/\\]", work) if x]
    return re.compile(r"[/\\]".join(parts), re.I) if parts else None


WORK_DIR = _work_dir_pattern()


def scrub(s):
    """Hide build-host details in paths copied from logs: the work directory becomes C:/build-host/work and any other
    C:/Users/<name>/ becomes C:/Users/<user>/."""
    s = str(s)
    if WORK_DIR:
        s = WORK_DIR.sub("C:/build-host/work", s)
    return USER_DIR.sub(lambda m: m.group(1) + "Users/<user>", s)


def esc(s):
    return html.escape(scrub(s), quote=True)


def run_entry(run, name, record, serial):
    return {"cpu": run["cpu"], "tag": run["tag"], "run_id": run.get("run_id"), "config": run.get("config"),
            "results": [r for r in run["results"] if r["library"] == name], "coverage": library_coverage(run, name),
            "record": record, "serial": serial if serial.is_file() else None}


def load(runs: Path, tags=()):
    """Select one run per library. An explicitly listed tag takes precedence over earlier listed tags."""
    ports = {}
    for f in sorted(runs.glob("*/report_*.json")):
        r = json.loads(f.read_text())
        ports.setdefault(r["name"], {})[r["cpu"]] = r
    selected = {}
    paths = [runs / f"target_x86_64_{tag}.json" for tag in tags] if tags else sorted(runs.glob("target_*.json"))
    for f in paths:
        t = json.loads(f.read_text())
        t.setdefault("tag", f.stem.removeprefix(f"target_{t['cpu']}_"))
        if t.get("rejected") or t.get("pending_review"):
            continue
        config = t.get("config") or {}
        if not tags and (t["tag"].startswith(("dbg", "first")) or config.get("only") or config.get("pre")):
            continue
        selected[t["tag"]] = (t, f)
    tests = {}
    ordered = (selected[tag] for tag in tags if tag in selected) if tags else sorted(selected.values(), key=lambda item: (
        item[0].get("started_at", ""), item[0]["tag"]))
    for t, f in ordered:
        serial = runs / "target" / f"serial_{t['cpu']}_{t['tag']}.log"
        for name in t.get("libraries", sorted({r["library"] for r in t["results"]})):
            tests[name] = run_entry(t, name, f, serial)
    return ports, tests


def load_recorded(root=ROOT):
    archive = root / "results"
    selection = json.loads((archive / "selection.json").read_text(encoding="utf-8"))
    recipes = {}
    for path in sorted((root / "ports").glob("*/recipe.json")):
        recipe = json.loads(path.read_text(encoding="utf-8"))
        recipes[recipe["name"]] = recipe
    if recipes.keys() != selection["runs"].keys():
        raise ValueError("results/selection.json must specify a run tag or null for every recipe")

    ports, runs, tests = {}, {}, {}
    cpu = selection["cpu"]
    for name, recipe in recipes.items():
        ports[name] = {
            arch: {"result": settings["result"], "round_count": settings["rounds"], "fixes": settings["fixes"],
                   "ref": recipe["ref"], "url": recipe["url"], "rounds": []}
            for arch, settings in recipe["cpus"].items()
        }
        tag = selection["runs"][name]
        if not tag:
            continue
        record, serial = archive / f"target_{cpu}_{tag}.json", archive / f"serial_{cpu}_{tag}.log"
        if tag not in runs:
            t = json.loads(record.read_text(encoding="utf-8"))
            if (t["tag"], t["cpu"]) != (tag, cpu) or t.get("rejected"):
                raise ValueError(f"unexpected run identity or rejected result for {tag}")
            text = serial.read_text(encoding="utf-8", errors="replace")
            t["results"] = parse_serial(text)
            t["finished"] = t["finished"] and serial_finished(text)
            runs[tag] = t
        if name not in runs[tag]["libraries"]:
            raise ValueError(f"{name} was not staged in {tag}")
        tests[name] = run_entry(runs[tag], name, record, serial)
    return ports, tests, recipes, selection


def fixes_applied(report):
    seen = list(report.get("fixes", []))
    for rnd in report["rounds"]:
        for item in rnd.get("matched_rules", []) + rnd.get("patches", []) + rnd.get("fixes", []):
            if item not in seen:
                seen.append(item)
    return seen


def rounds_text(report):
    n = report.get("round_count", len(report["rounds"]))
    return f"{n} round" + ("" if n == 1 else "s")


def build_cell(report):
    if not report:
        return '<td class="muted">not run</td>'
    if report["result"] == "built":
        return f'<td class="ok nowrap">built <span class="muted">· {rounds_text(report)}</span></td>'
    return f'<td class="bad nowrap">needs patch <span class="muted">· {rounds_text(report)}</span></td>'


def verdict_cells(entry):
    if not entry:
        return ["—"] * (len(VERDICTS) + 1)
    counts = Counter(r["verdict"] for r in entry["results"])
    return [str(counts[v]) for v in VERDICTS] + [str(entry["coverage"]["unreported"])]


def run_links(entry, relative_to, html_output=False):
    if not entry:
        return "Not run"
    link = html_link if html_output else md_link
    links = [link(entry["tag"], entry["record"], relative_to)]
    if entry["serial"]:
        links.append(link("serial", entry["serial"], relative_to))
    return " · ".join(links)


def html_link(label, path, relative_to):
    return f'<a href="{esc(Path(os.path.relpath(path, relative_to)).as_posix())}">{esc(label)}</a>'


def md_link(label, path, relative_to):
    return f'[{label}]({Path(os.path.relpath(path, relative_to)).as_posix()})'


def port_links(name, recipe, relative_to, html_output=False):
    root = ROOT / "ports" / name
    link = html_link if html_output else md_link
    patch = recipe.get("patch")
    return link("recipe", root / "recipe.json", relative_to) + (" · " + link("patch", root / patch, relative_to) if patch
                                                                 else " · no patch")


def diff_html(path):
    """A saved patch as a collapsible, line-classed block; empty if the file is missing."""
    if not path.exists():
        return ""
    rows = []
    for line in path.read_text(errors="ignore").splitlines():
        cls = ("add" if line.startswith("+") and not line.startswith("+++") else
               "del" if line.startswith("-") and not line.startswith("---") else
               "hunk" if line.startswith("@@") else "")
        rows.append(f'<span class="{cls}">{esc(line)}</span>' if cls else esc(line))
    return f'<details class="patch"><summary>Show patch</summary><pre>{chr(10).join(rows)}</pre></details>'


def round_html(i, rnd, libdir):
    status = "built" if rnd["build_exit"] == "0" and rnd["configure_exit"] == "0" else (
        "configure failed" if rnd["configure_exit"] != "0" else f'{rnd["errors"]} errors')
    cls = "ok" if status == "built" else "bad"
    lines = [f'<div class="round"><p><b>Round {i}</b> · <span class="{cls}">{esc(status)}</span></p>']
    if rnd.get("matched_rules"):
        lines.append(f'<p>Catalogue rules: <code>{esc(", ".join(rnd["matched_rules"]))}</code></p>')
    for p in rnd.get("patches", []):
        lines.append(f"<p>Change: {esc(p)}</p>")
    for ai in rnd.get("ai", []):
        verdict = "build candidate" if build_candidate(ai) else ("reverted" if ai.get("applied") else "not applied")
        files = ", ".join(ai.get("files", [])) or "no files"
        lines.append(f'<p>AI patch {ai["round"]} ({esc(ai["model"])}): <code>{esc(files)}</code> · '
                     f'<b class="{"warn" if build_candidate(ai) else "bad"}">{verdict}</b></p>')
        lines.append(diff_html(libdir / f'ai_round{ai["round"]}.patch'))
    lines.append("</div>")
    return "\n".join(lines)


SHORT = {"posix-extensions": "_QNX_SOURCE", "posix-types": "_QNX_SOURCE", "sockets": "-lsocket", "regex": "-lregex",
         "libm": "-lm", "pic": "-fPIC", "signed-char": "-fsigned-char", "werror": "-Wno-error",
         "doctest-std-headers": "doctest std headers"}


def short(fix):
    """A table-sized name for a catalogue rule or recorded change."""
    if fix in SHORT:
        return SHORT[fix]
    for key, label in (("replayed ", "recorded patch"), ("CMAKE_POLICY_VERSION_MINIMUM", "CMake policy 3.5"),
                       ("linker launcher", "link launcher"),
                       ("stub archives", "libc stubs"), ("endian", "endian header"), ("queue header", "queue header"),
                       ("netinet", "<netinet/in.h>"), ("->", "header swap")):
        if key in fix:
            return label
    return fix[:28]


def ai_tag(reps):
    kept = sum(1 for r in reps.values() for rnd in r["rounds"] for a in rnd.get("ai", []) if build_candidate(a))
    tri = sum(1 for r in reps.values() for t in r.get("triage", []) if t.get("accepted"))
    tags = []
    if kept:
        tags.append(f'<span class="tag">AI build candidates ×{kept}</span>')
    if tri:
        tags.append(f'<span class="tag ai">AI triage ×{tri}</span>')
    return (" " + " ".join(tags)) if tags else ""


def statistics(ports, tests):
    both = sum(all(reps.get(c, {}).get("result") == "built" for c in CPUS) for reps in ports.values())
    verdicts = Counter(r["verdict"] for entry in tests.values() for r in entry["results"])
    return both, len(tests), verdicts, sum(verdicts.values())


def page(ports, tests, generated, runs, *, recipes=None, selection=None, relative_to=None):
    relative_to = relative_to or runs
    names = sorted(set(ports) | set(tests), key=str.lower)
    both, tested, counts, total = statistics(ports, tests)
    ai_all = [a for n in names for r in ports.get(n, {}).values() for rnd in r["rounds"] for a in rnd.get("ai", [])]
    if selection:
        n_recipes = sum(build_candidate(a) for rec in recipes.values() for a in rec["ai_patches"])
        extra = selection["folded_build_candidate"]
        patch = html_link("CivetWeb patch", ROOT / "ports" / extra["port"] / recipes[extra["port"]]["patch"], relative_to)
        video = selection["video_at_recording"]
        notes = (f'<p>Arm (aarch64le) was build-only. The demo video shows {video["ports"]} ports and '
                 f'{video["pass"]:,} of {video["total"]:,} passing entries at recording time.</p>'
                 '<p>One recorded x86_64 QEMU run per tested port. The counts are read from the selected serial logs; '
                 'the original JSON is linked as recorded. The parser recovers an interleaved PASS marker in both '
                 'Mbed TLS and nng. No target was run to generate this page.</p>'
                 f'<p>AI build history: {n_recipes + 1} candidate changes kept for build progress. '
                 f'The recipes list {n_recipes} retained build rounds; an earlier architecture-selection change in '
                 f'<code>{esc(extra["file"])}</code> is folded into the {patch}. '
                 'These are build candidates, not target acceptances.</p>')
    else:
        notes = (f'<p>Arm is build-only. Kept for build progress: {sum(build_candidate(a) for a in ai_all)} '
                 'AI build candidates. Each row shows one target run; use <code>--run</code> to select the exact tags.</p>')
    rows, details = [], []
    for n in names:
        reps = ports.get(n, {})
        any_rep = reps.get("x86_64") or next(iter(reps.values()), None)
        ref = esc(any_rep["ref"]) if any_rep else ""
        entry = tests.get(n)
        links = (port_links(n, recipes[n], relative_to, html_output=True) if recipes else
                 " ".join(f'<span class="tag">{esc(short(f))}</span>' for f in fixes_applied(any_rep or {"rounds": []}))
                 + ai_tag(reps))
        rows.append(f'<tr><th scope="row" class="library"><a href="#port-{esc(n)}">{esc(n)}</a> '
                    f'<span class="muted mono">{ref}</span></th>'
                    + "".join(build_cell(reps.get(c)) for c in CPUS)
                    + "".join(f'<td class="num">{v}</td>' for v in verdict_cells(entry))
                    + f'<td>{run_links(entry, relative_to, html_output=True)}</td><td>{links or "—"}</td></tr>')
        body = []
        for cpu, rep in reps.items() if not selection else []:
            body.append(f'<p class="muted">{esc(cpu)} · <a href="{esc(rep["url"])}">{esc(rep["url"])}</a></p>')
            body += [round_html(i + 1, r, runs / n) for i, r in enumerate(rep["rounds"])]
        for rep in reps.values():
            for t in rep.get("triage", []):
                verdict = ("kept" if t.get("accepted") else "manual review" if t.get("review") else
                           "UNFIXABLE" if t.get("unfixable") else "reverted" if t.get("applied") else "not applied")
                body.append(f'<div class="round"><p><b>Test triage {t["round"]}</b> ({esc(t["model"])}): '
                            f'<code>{esc(", ".join(t.get("files", [])) or "no patch")}</code> · tests passing on QNX '
                            f'{t.get("passed_before", "?")} → {t.get("passed_after", "?")} · '
                            f'<b class="{"ok" if verdict == "kept" else "bad"}">{verdict}</b></p>'
                            + diff_html(runs / n / f'ai_roundt{t["round"]}.patch') + '</div>')
        if recipes:
            recipe = recipes[n]
            body.append(f'<p>Upstream: <a href="{esc(recipe["url"])}">{esc(recipe["url"])}</a></p>')
        if entry:
            cov = entry["coverage"]
            body.append(f'<p>Target run: {run_links(entry, relative_to, html_output=True)}. '
                        f'Staged: {cov["scheduled"]}; unreported: {cov["unreported"]}.</p>')
            if entry.get("run_id"):
                body.append(f'<p>Run ID: <code>{esc(entry["run_id"])}</code> · Runner settings: '
                            f'<code>{esc(json.dumps(entry["config"], sort_keys=True))}</code></p>')
            for key, label in (("missing", "Missing"), ("unexpected", "Unexpected"), ("duplicates", "Duplicate markers"),
                               ("disabled", "Disabled or unstaged"), ("host_only", "Host only")):
                if cov[key]:
                    body.append(f'<p>{label}: <code>{esc(", ".join(cov[key]))}</code></p>')
            if not cov["complete"]:
                body.append('<p class="warn">The run did not report every staged test exactly once.</p>')
        else:
            body.append('<p>No selected target run.</p>')
        failing = [r for r in (entry or {}).get("results", []) if r["verdict"] not in ("PASS", "SKIP")]
        if failing:
            body.append("<p><b>Tests that did not pass on the target</b></p>")
            for r in failing:
                body.append(f'<p class="mono">{esc(r["test"])} · {esc(r["verdict"])} (exit {r["rc"]})</p>')
                if r.get("log") and not selection:
                    body.append("<pre>" + esc("\n".join(r["log"][-12:])) + "</pre>")
        details.append(f'<details id="port-{esc(n)}"><summary>{esc(n)}</summary>{"".join(body)}</details>')
    source = ("Source: published recipes, " + html_link("run selection", runs / "selection.json", relative_to)
              + " and the original result files." if selection else
              f"Generated {esc(generated)} from the selected port and target reports.")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PortPilot report</title><style>{CSS}</style></head><body><main>
<h1>PortPilot port report</h1>
<p class="lede">Open-source C and C++ libraries built with QNX SDP 8.0 (qcc, GCC 12.2). Test verdicts are from the
projects' own CTest entries staged on a QNX 8.0 x86_64 QEMU target.</p>
<div class="facts">
<div><b>{both}</b><span>built for both architectures</span></div>
<div><b>{tested}</b><span>ports run on x86_64 QEMU</span></div>
<div><b>{len(names) - tested}</b><span>ports not run</span></div>
<div><b>{counts['PASS']:,}/{total:,}</b><span>reported entries passed</span></div>
</div>
<p>{' · '.join(f'{counts[v]:,} {v}' for v in VERDICTS)}. SKIP is a recorded verdict; it is not a PASS.</p>
{notes}
<h2>Libraries</h2>
<div class="wrap"><table>
<thead><tr><th scope="col">Library</th><th scope="col">x86_64</th><th scope="col">aarch64le</th>
{''.join(f'<th scope="col">{v}</th>' for v in VERDICTS)}<th scope="col">Unreported</th>
<th scope="col">Target run (JSON · serial)</th><th scope="col">{'Recipe and patch' if recipes else 'Fixes applied'}</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<h2>Details</h2>
{''.join(details)}
<footer>{source}</footer>
</main></body></html>
"""


def markdown(ports, tests, recipes=None, relative_to=ROOT):
    """The results table for the README: one row per library."""
    last = "Recipe / patch" if recipes else "Changes"
    rows = [f"| Port | x86_64 | aarch64le | {' | '.join(VERDICTS)} | Unreported | Target run (JSON · serial) | {last} |",
            "|---|---|---|---:|---:|---:|---:|---:|---|---|"]
    for n in sorted(set(ports) | set(tests), key=str.lower):
        reps = ports.get(n, {})
        rep = reps.get("x86_64") or next(iter(reps.values()), None)
        cells = []
        for cpu in CPUS:
            r = reps.get(cpu)
            cells.append("-" if not r else ("built" if r["result"] == "built" else "needs patch"))
        cells += verdict_cells(tests.get(n)) + [run_links(tests.get(n), relative_to)]
        if recipes:
            cells.append(port_links(n, recipes[n], relative_to))
        else:
            changes = dict.fromkeys(short(f) for f in fixes_applied(rep or {"rounds": []}))
            cells.append("; ".join(changes) or "none")
        label = f"{n} `{rep['ref']}`" if rep else n
        rows.append(f"| {label} | {' | '.join(cells)} |")
    return "\n".join(rows) + "\n"


def update_readme(readme, table):
    text = readme.read_text(encoding="utf-8")
    begin, end = "<!-- results:begin -->", "<!-- results:end -->"
    if begin not in text or end not in text:
        raise SystemExit(f"{readme} has no {begin} ... {end} block")
    head, rest = text.split(begin, 1)
    _, tail = rest.split(end, 1)
    readme.write_text(head + begin + "\n" + table + end + tail, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, help="directory containing live run reports (default: runs/)")
    ap.add_argument("--run", action="append", default=[], help="exact live run tag to include; repeat in precedence order")
    ap.add_argument("--recorded", action="store_true", help="rebuild the public snapshot from results/selection.json")
    ap.add_argument("--out")
    ap.add_argument("--readme", help="also rewrite the results block of this README")
    a = ap.parse_args()
    if a.recorded and (a.runs or a.run):
        ap.error("--recorded cannot be used with --runs or --run")
    runs = ROOT / "results" if a.recorded else (a.runs or ROOT / "runs")
    for tag in a.run:
        if not (runs / f"target_x86_64_{tag}.json").is_file():
            ap.error(f"no target run tagged {tag!r} in {runs}; `python -m portpilot test <port> --tag {tag}` "
                     "on the build host writes one")
    if a.recorded:
        ports, tests, recipes, selection = load_recorded()
    else:
        ports, tests = load(runs, a.run)
        recipes = selection = None
    out = Path(a.out) if a.out else runs / "report.html"
    out.write_text(page(ports, tests, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), runs,
                        recipes=recipes, selection=selection, relative_to=out.parent), encoding="utf-8")
    if a.readme:
        readme = Path(a.readme)
        update_readme(readme, markdown(ports, tests, recipes=recipes, relative_to=readme.parent))
    print(out)


if __name__ == "__main__":
    main()
