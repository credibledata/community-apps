"""Range reads of Open-Meteo .om files over plain HTTPS (s3://openmeteo is public, keyless, CC BY 4.0).

omfiles' fsspec reader needs only `cat_file(path, start, end)` and `size(path)`. Through s3fs each small
range request took about 1.5 s here; a plain HTTPS GET with a Range header takes about 0.15 s. Requests are
served from an LRU cache of aligned blocks (default 64 KB) so the many small chunk reads of one cell, which sit
next to each other in the file, cost one request. Thread safe: one Session per thread. Nothing touches disk.
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict

import requests

BASE = "https://openmeteo.s3.us-west-2.amazonaws.com"
UA = "snowline-community-app/0.1 (data pipeline; polite, cached)"


class HttpOm:
    def __init__(self, block=64 * 1024, max_blocks=4096, readahead=1):
        self.block = block
        self.max_blocks = max_blocks
        self.readahead = readahead
        self._cache: OrderedDict = OrderedDict()
        self._lock = threading.RLock()
        self._sizes: dict = {}
        self._local = threading.local()
        self.requests = 0
        self.bytes = 0
        self.fetch_s = 0.0

    def _session(self):
        s = getattr(self._local, "s", None)
        if s is None:
            s = self._local.s = requests.Session()
            s.headers["User-Agent"] = UA
        return s

    @staticmethod
    def _url(path):
        p = path.split("openmeteo/", 1)[-1] if path.startswith("openmeteo/") else path
        return f"{BASE}/{p}"

    def size(self, path):
        if path not in self._sizes:
            for k in range(6):
                try:
                    r = self._session().head(self._url(path), timeout=60)
                    r.raise_for_status()
                    self._sizes[path] = int(r.headers["Content-Length"])
                    break
                except Exception:  # noqa: BLE001
                    if k == 5:
                        raise
                    time.sleep(2 ** k)
        return self._sizes[path]

    def _get(self, path, s, e):
        t0 = time.time()
        for k in range(7):
            try:
                r = self._session().get(self._url(path), headers={"Range": f"bytes={s}-{e - 1}"}, timeout=120)
                if r.status_code not in (200, 206):
                    raise RuntimeError(f"HTTP {r.status_code}")
                data = r.content
                if len(data) != e - s:
                    raise RuntimeError("short read")
                break
            except Exception:  # noqa: BLE001
                if k == 6:
                    raise
                time.sleep(min(60, 2 ** k))
        with self._lock:
            self.requests += 1
            self.bytes += len(data)
            self.fetch_s += time.time() - t0
        return data

    def _fetch(self, path, b0, b1):
        size = self.size(path)
        s, e = b0 * self.block, min(size, (b1 + 1) * self.block)
        data = self._get(path, s, e)
        with self._lock:
            for b in range(b0, b1 + 1):
                self._cache[(path, b)] = data[(b - b0) * self.block : (b - b0 + 1) * self.block]
            while len(self._cache) > self.max_blocks:
                self._cache.popitem(last=False)

    def cat_file(self, path, start=None, end=None, **kw):
        size = self.size(path)
        start = 0 if start is None else (start if start >= 0 else size + start)
        end = size if end is None else (end if end >= 0 else size + end)
        end = min(end, size)
        if end <= start:
            return b""
        B = self.block
        b0, b1 = start // B, (end - 1) // B
        with self._lock:
            missing = [b for b in range(b0, b1 + 1) if (path, b) not in self._cache]
        i = 0
        last_block = (size - 1) // B
        while i < len(missing):
            j = i
            while j + 1 < len(missing) and missing[j + 1] == missing[j] + 1:
                j += 1
            self._fetch(path, missing[i], min(last_block, missing[j] + self.readahead))
            i = j + 1
        parts = []
        for b in range(b0, b1 + 1):
            with self._lock:
                blk = self._cache.get((path, b))
                if blk is not None:
                    self._cache.move_to_end((path, b))
            if blk is None:
                self._fetch(path, b, b)
                with self._lock:
                    blk = self._cache[(path, b)]
            parts.append(blk)
        buf = b"".join(parts)
        off = start - b0 * B
        return buf[off : off + (end - start)]

    def drop(self, path):
        with self._lock:
            for k in [k for k in self._cache if k[0] == path]:
                del self._cache[k]
