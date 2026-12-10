"""List every Manifold market through GET /v0/markets (newest first, `before` cursor).

Writes data-local/raw/open/manifold/markets/page-NNNNN.jsonl.gz, one market per line, minus avatar URLs.
Resumable: the checkpoint holds the next cursor and page number.
"""
import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import RAW, RateLimiter, ckpt_load, ckpt_save, get

API = "https://api.manifold.markets/v0"
OUT = RAW / "manifold" / "markets"
OUT.mkdir(parents=True, exist_ok=True)
lim = RateLimiter(400)


def main():
    st = ckpt_load("manifold_list", {"before": None, "page": 0, "done": False, "n": 0})
    while not st["done"]:
        params = {"limit": 1000}
        if st["before"]:
            params["before"] = st["before"]
        rows = get(f"{API}/markets", params, limiter=lim)
        if not rows:
            st["done"] = True
            ckpt_save("manifold_list", st)
            break
        with gzip.open(OUT / f"page-{st['page']:05d}.jsonl.gz", "wt") as f:
            for r in rows:
                r.pop("creatorAvatarUrl", None)
                f.write(json.dumps(r) + "\n")
        st["page"] += 1
        st["n"] += len(rows)
        st["before"] = rows[-1]["id"]
        if len(rows) < 1000:
            st["done"] = True
        ckpt_save("manifold_list", st)
        if st["page"] % 20 == 0:
            print(st["page"], st["n"], rows[-1]["createdTime"], flush=True)
    print("done", st)


if __name__ == "__main__":
    main()
