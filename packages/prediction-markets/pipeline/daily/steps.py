"""Run one daily step (a module in pipeline/daily with run(ctx)) and write the tables it returns.

  steps.py MODULE BUILT

The step gets ctx: work (its scratch folder, data-local/work/daily/<module>), today (the run's day, a UTC datetime at
00:00), readback(name, givens=None) (the rows run.py read back for that named query, as a list of dicts), and log.
Writes BUILT/<table>.parquet for each table it returns and BUILT/<module>.json (table, file, rows). A step that
returns a table another step also returns, or nothing, fails.
"""
from __future__ import annotations

import importlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
PKG = HERE.parents[1]
DAILY = PKG / "data-local" / "work" / "daily"
READ = DAILY / "readback"


def readback(name: str, givens: dict | None = None) -> list[dict]:
    if givens:
        raise ValueError(f"{name}: run.py reads every query back once, without givens")
    f = READ / f"{name}.parquet"
    if not f.exists():
        raise KeyError(f"{name} was not read back: add it to the step's READBACK")
    return pq.read_table(f).to_pylist()


def main(module: str, built: Path) -> None:
    sys.path[:0] = [str(HERE), str(PKG / "pipeline")]
    mod = importlib.import_module(module)
    work = DAILY / module
    work.mkdir(parents=True, exist_ok=True)
    ctx = SimpleNamespace(work=work, today=datetime.fromisoformat(os.environ["PM_TODAY"]), readback=readback,
                          log=lambda *a: print(*a, flush=True))
    tables = mod.run(ctx)
    if not tables:
        raise SystemExit(f"{module}: returned no tables")
    built.mkdir(parents=True, exist_ok=True)
    out = []
    for name, t in tables.items():
        if not isinstance(t, pa.Table):
            raise SystemExit(f"{module}: {name} is not an Arrow table")
        f = built / f"{name}.parquet"
        if f.exists():
            raise SystemExit(f"{module}: {name} is built by another step too")
        pq.write_table(t, f)
        out.append({"table": name, "file": f.name, "rows": t.num_rows})
        print(f"{name}: {t.num_rows} rows", flush=True)
    (built / f"{module}.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
