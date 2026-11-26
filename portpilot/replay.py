"""Build a published recipe without running the fix catalogue or asking a model."""
import argparse
import json
import re
import shutil
from pathlib import Path

from . import remote, scaffold

PORTS = Path(__file__).resolve().parent.parent / "ports"
PUBLISHED_WORK = "C:/build-host/work"
CPUS = ("x86_64", "aarch64le")
SHA = r"[0-9a-f]{40}"


def plan(name, cpu, ports=PORTS):
    """Resolve the whole dependency chain before contacting the build host."""
    ordered = {}

    def visit(port, chain):
        if port in chain:
            raise ValueError(f"cyclic recipe dependencies: {' -> '.join((*chain, port))}")
        if port in ordered:
            return
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*", port):
            raise ValueError(f"invalid port name: {port}")
        path = ports / port / "recipe.json"
        recipe = json.loads(path.read_text(encoding="utf-8"))
        settings = recipe["cpus"].get(cpu)
        if recipe["name"] != port or not settings or settings["result"] != "built":
            raise ValueError(f"{port}: no built recipe for {cpu}")
        saved = f"{port}.patch"
        patch = recipe.get("patch", saved if path.with_name(saved).is_file() else None)
        if patch is not None and (patch != saved or not path.with_name(patch).is_file()):
            raise ValueError(f"{port}: missing published patch ({saved})")
        for dep in recipe.get("needs", []):
            visit(dep, (*chain, port))
        ordered[port] = {"name": port, "url": recipe["url"], "ref": recipe["ref"],
                         "commit": settings.get("commit", recipe.get("commit")),
                         "subdir": recipe.get("subdir", "."), "cpu": cpu,
                         "recipe": f"ports/{port}/recipe.json", "patch": f"ports/{port}/{patch}" if patch else None,
                         "cflags": settings["cflags"], "ldflags": settings["ldflags"],
                         "cmake_args": settings["cmake_args"], "fixes": settings.get("fixes", []),
                         "needs": recipe.get("needs", []), "install": bool(recipe.get("install", False))}

    visit(name, ())
    for dep in ordered.values():
        if dep["name"] != name and not dep["install"]:
            raise ValueError(f"{dep['name']}: a required dependency must have install enabled in its recipe")
    return list(ordered.values())


def checkout(spec):
    """Fetch exactly the saved revision and reset the PortPilot checkout, including its submodules."""
    def quote(value):
        return "'" + value.replace("'", "''") + "'"

    name, url, ref, pinned = (spec[k] for k in ("name", "url", "ref", "commit"))
    fetch_ref = ref if re.fullmatch(SHA, ref) or ref.startswith("refs/") else f"refs/tags/{ref}"
    src = f"{remote.HOST.work}\\{name}"
    script = f"""
$ErrorActionPreference = 'Stop'
function Run-Git {{
    & git @args
    if ($LASTEXITCODE -ne 0) {{ throw "git failed ($LASTEXITCODE)" }}
}}
$src = {quote(src)}
$url = {quote(url)}
if (-not (Test-Path -LiteralPath (Join-Path $src '.git'))) {{
    if (Test-Path -LiteralPath $src) {{ throw 'Replay requires a Git checkout or an unused source directory' }}
    Run-Git init -q $src
    Run-Git -C $src remote add origin $url
}}
if ((Run-Git -C $src remote get-url origin) -cne $url) {{ throw 'Replay checkout has a different origin' }}
Run-Git -C $src config core.autocrlf false
Run-Git -C $src fetch -q --depth=1 origin {quote(fetch_ref)}
$sha = Run-Git -C $src rev-parse 'FETCH_HEAD^{{commit}}'
$pinned = {quote(pinned or '')}
if ($pinned -and $sha -ne $pinned) {{ throw 'The saved ref no longer resolves to the recorded commit' }}
Run-Git -C $src checkout -q --force --detach $sha
Run-Git -C $src submodule sync --recursive
Run-Git -C $src -c core.autocrlf=false submodule update --init --recursive --force --depth=1
"PPCHECKOUT $sha"
"""
    out = remote.HOST.ps(script)
    result = re.search(rf"^PPCHECKOUT ({SHA})\s*$", out, re.M)
    if not result:
        raise RuntimeError(f"{name}: could not prepare the recorded checkout; see the build host's Git output\n{out[-800:]}")
    return result[1]


def build_options(spec):
    """Recreate the porting helpers and rebase captured paths onto this build host."""
    work = remote.HOST.work.replace("\\", "/")
    cflags, ldflags, cmake_args = ([a.replace(PUBLISHED_WORK, work) for a in spec[key]]
                                 for key in ("cflags", "ldflags", "cmake_args"))
    if any(a.endswith("/portpilot_endian.h") for a in cflags):
        remote.push_compat_header("portpilot_endian.h")
    stubs = [lib for change in spec["fixes"] if change.startswith("empty stub archives ")
             for lib in re.findall(r"-l([a-z]+)\b", change)]
    if stubs:
        remote.make_stub_libs(spec["cpu"], stubs)
    if any("/portpilot_link_launcher.py" in a for a in cmake_args):
        launcher = remote.push_compat_header("portpilot_link_launcher.py")
        cmake_args = [a for a in cmake_args if "/portpilot_link_launcher.py" not in a]
        cmake_args += [f'"-DCMAKE_{lang}_LINKER_LAUNCHER={remote.HOST.python};{launcher}"' for lang in ("C", "CXX")]
    if spec["needs"] or any("/portpilot_pkg_config.py" in a for a in cmake_args):
        cmake_args = [a for a in cmake_args if not a.lstrip('"').startswith(("-DPKG_CONFIG_EXECUTABLE=", "-DPKG_CONFIG_ARGN="))]
        cmake_args += remote.pkg_config_args(spec["cpu"])
    return cflags, ldflags, cmake_args


def build(spec, ports=PORTS):
    name, cpu = spec["name"], spec["cpu"]
    tmp = remote.LOCAL / name
    tmp.mkdir(parents=True, exist_ok=True)
    toolchain = tmp / "qnx.nto.toolchain.cmake"
    toolchain.write_text(scaffold.TOOLCHAIN, encoding="utf-8")
    remote.HOST.put(toolchain, f"{remote.HOST.work}\\qnx.nto.toolchain.cmake")
    commit = checkout(spec)
    saved = tmp / f"{name}.patch"
    if spec["patch"]:
        patch = ports / name / saved.name
        ok, out = remote.apply_patch(name, patch, f"replay_{name}")
        if not ok:
            raise RuntimeError(f"{name}: could not apply the published patch\n{out}")
        shutil.copyfile(patch, saved)
    else:
        saved.unlink(missing_ok=True)
    cflags, ldflags, cmake_args = build_options(spec)
    rec, logs = remote.attempt(name, spec["url"], spec["ref"], spec["subdir"], cpu,
                               cflags, ldflags, cmake_args, tmp, prepared=True)
    rec.update(cmake_args=cmake_args, errors=remote.count_errors(logs["build"]), matched_rules=[], fixes=spec["fixes"])
    if spec["patch"]:
        rec["patches"] = [f"replayed {saved.name}"]
    built = rec["configure_exit"] == rec["build_exit"] == "0"
    installed = remote.install_port(name, cpu) if built and spec["install"] else None
    report = {k: spec[k] for k in ("name", "url", "ref", "subdir", "cpu", "needs")}
    report.update(commit=commit, replay=True, rounds=[rec], result="built" if built else "needs-patch",
                  installed=installed)
    (tmp / f"report_{cpu}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    if not built or (spec["install"] and not installed):
        raise RuntimeError(f"{name}: replay {'install' if built else 'build'} failed; see runs/{name}/")
    print(f"[{name}] replay built at {commit} ({cpu})")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--cpu", choices=CPUS, default="x86_64")
    parser.add_argument("--plan", action="store_true", help="show the saved recipe and patch without a build host")
    args = parser.parse_args()
    try:
        steps = plan(args.name, args.cpu)
        if args.plan:
            print(json.dumps(steps, indent=2))
        else:
            for spec in steps:
                build(spec)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.exit(1, f"replay: {exc}\n")
