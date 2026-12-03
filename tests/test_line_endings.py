"""The QNX guest runs the boot hook and example scripts, and `git apply` reads the port patches against upstream
sources checked out with LF. A checkout with CRLF line endings breaks both, so line-ending conversion is off."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_gitattributes_turns_off_line_ending_conversion():
    rules = [line.strip() for line in (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()]
    assert "* -text" in rules


def test_guest_scripts_and_patches_use_lf():
    files = [*ROOT.glob("ports/*/*.patch"), *ROOT.glob("vm/*.custom"), *ROOT.glob("examples/*/*.sh"),
             *ROOT.glob("examples/*/*.build")]
    assert len(files) >= 10
    assert [str(p.relative_to(ROOT)) for p in files if b"\r" in p.read_bytes()] == []
