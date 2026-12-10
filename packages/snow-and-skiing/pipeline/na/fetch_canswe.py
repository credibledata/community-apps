"""CanSWE v8 (Vionnet et al.; Zenodo record 19075529): the NetCDF file and its readme."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import get, log, raw_dir  # noqa: E402

REC = "https://zenodo.org/api/records/19075529/files/{f}/content"
OUT = raw_dir("canswe")

if __name__ == "__main__":
    for f, local in (("CanSWE-CanEEN_1928-2025_v8.nc", "canswe_v8.nc"), ("ReadMe_CanSWE_v8.pdf", "ReadMe_CanSWE_v8.pdf")):
        r = get(REC.format(f=f), timeout=600)
        (OUT / local).write_bytes(r.content)
        log(local, len(r.content))
