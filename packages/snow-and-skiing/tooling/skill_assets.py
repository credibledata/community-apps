"""The daily-refresh workflow's skill carries its own copy of the pipeline files the daily job runs, under
skill_sets/refresh/snow-refresh/assets/pkg/ (the agent computer runs the job from the package mount, where pipeline/
is not published). This copies them there and checks the copy has not drifted.

  python3 -I tooling/skill_assets.py           # copy
  python3 -I tooling/skill_assets.py --check   # exit 1 when a copy is missing, stale or extra

The files are every Python module pipeline/daily/run.py reaches (its imports, the steps it starts and the station
modules stations.py loads by name, found by reading the code), the SQL step build.py runs, and the data files it reads.
A .csv or .json ships as <name>.src, because Publisher reads a .csv or .json anywhere in a package as a data file of
its DuckDB connection; the job renames it back. tooling/daily_check.py runs the check before it compares anything.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
PIPE = PKG / "pipeline"
DEST = PKG / "skill_sets" / "refresh" / "snow-refresh" / "assets" / "pkg"
# the scripts run.py starts, and the station sources stations.py imports by name (stations_<source>)
ROOTS = ["daily/run.py", "daily/steps.py", "daily/build.py", "daily/readback.py", "global/stations.py", "global/ims.py",
         "global/rutgers.py"] + [f"global/stations_{s}.py" for s in ("meteoswiss", "slf", "meteofrance", "geosphere", "jma", "snowgrid")]
# what build.py runs and reads besides Python: the IMS step of pipeline/app/build.sh and the credits list; and what the
# job installs
OTHER = ["app/build.sh", "app/ims.sql", "app/credits.csv", "daily/requirements.txt"]
SEARCH = [PIPE / d for d in ("daily", "global", "na", "mountain", "shared")] + [PIPE]


def _resolve(mod: str, own: Path) -> Path | None:
    """The pipeline file an import names, searched as the modules' own sys.path inserts put it: the importing file's
    folder first, then the pipeline's folders."""
    parts = mod.split(".")
    for d in [own] + SEARCH:
        f = d.joinpath(*parts).with_suffix(".py")
        if f.is_file():
            return f
    return None


def sources() -> list[str]:
    """Pipeline-relative paths of every file the daily job needs."""
    seen: set[Path] = set()
    todo = [PIPE / r for r in ROOTS]
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        for n in ast.walk(ast.parse(f.read_text(), str(f))):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                [n.module] + [f"{n.module}.{a.name}" for a in n.names] if isinstance(n, ast.ImportFrom) and n.module else []
            todo += [r for r in (_resolve(m, f.parent) for m in mods) if r]
    return sorted({str(f.relative_to(PIPE)) for f in seen} | set(OTHER))


def target(rel: str) -> Path:
    t = DEST / "pipeline" / rel
    return t.with_name(t.name + ".src") if t.suffix in (".csv", ".json", ".jsonl", ".parquet") else t


def faults() -> list[str]:
    want = {target(r): PIPE / r for r in sources()}
    out = []
    for t, s in sorted(want.items()):
        if not t.is_file():
            out.append(f"missing {t.relative_to(PKG)}")
        elif t.read_bytes() != s.read_bytes():
            out.append(f"stale {t.relative_to(PKG)}")
    for t in sorted(DEST.rglob("*")) if DEST.exists() else []:
        if t.is_file() and t not in want and "__pycache__" not in t.parts:
            out.append(f"extra {t.relative_to(PKG)}")
    return out


def copy() -> int:
    want = {target(r): PIPE / r for r in sources()}
    for t in [p for p in DEST.rglob("*") if p.is_file()] if DEST.exists() else []:
        if t not in want:
            t.unlink()
    for t, s in want.items():
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_bytes(s.read_bytes())
    for d in sorted((p for p in DEST.rglob("*") if p.is_dir()), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    return len(want)


if __name__ == "__main__":
    if "--check" in sys.argv:
        bad = faults()
        if bad:
            print("\n".join(bad[:20]) + "\nthe skill's pipeline copy differs from pipeline/: run python3 -I tooling/skill_assets.py")
            sys.exit(1)
        print(f"skill assets match their {len(sources())} sources")
    else:
        print(f"copied {copy()} files to {DEST.relative_to(PKG)}")
