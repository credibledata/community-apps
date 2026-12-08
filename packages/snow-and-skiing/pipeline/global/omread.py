"""Read Open-Meteo .om files from the public AWS bucket (s3://openmeteo, keyless, CC BY 4.0).

The omfiles reader asks for many small byte ranges (one per 6-cell x 504-hour chunk). Each request
to S3 costs a round trip, so a block cache sits under it: a request for bytes [s, e) fetches the
aligned 64 KB blocks around it once, and neighbouring chunks (stored next to each other) come from
memory. Nothing is written to disk.
"""
from __future__ import annotations

import threading
from collections import OrderedDict

import s3fs
from omfiles import OmFileReader

BUCKET = "openmeteo/data"
BLOCK = 4 * 1024 * 1024
MAX_BLOCKS = 48  # 192 MB per filesystem object at most


class BlockCachedS3(s3fs.S3FileSystem):
    """S3 filesystem whose cat_file serves ranges from an LRU cache of aligned blocks."""

    def __init__(self, *a, **kw):
        super().__init__(*a, anon=True, **kw)
        self._cache: OrderedDict = OrderedDict()
        self._lock = threading.RLock()
        self.fetch_s = 0.0
        self._sizes: dict = {}
        self.requests = 0
        self.bytes = 0

    def size(self, path):
        if path not in self._sizes:
            self._sizes[path] = super().size(path)
        return self._sizes[path]

    def _fetch(self, path, b0, b1):
        """Fetch blocks b0..b1 inclusive in one request."""
        size = self.size(path)
        s, e = b0 * BLOCK, min(size, (b1 + 1) * BLOCK)
        import time as _t

        t0 = _t.time()
        for k in range(6):
            try:
                data = super().cat_file(path, start=s, end=e)
                break
            except Exception:  # noqa: BLE001
                if k == 5:
                    raise
                import time

                time.sleep(2 ** k)
        self.requests += 1
        self.bytes += len(data)
        self.fetch_s += _t.time() - t0
        with self._lock:
            for b in range(b0, b1 + 1):
                self._cache[(path, b)] = data[(b - b0) * BLOCK : (b - b0 + 1) * BLOCK]
            while len(self._cache) > MAX_BLOCKS:
                self._cache.popitem(last=False)

    def cat_file(self, path, start=None, end=None, **kw):
        size = self.size(path)
        start = 0 if start is None else (start if start >= 0 else size + start)
        end = size if end is None else (end if end >= 0 else size + end)
        end = min(end, size)
        if end <= start:
            return b""
        b0, b1 = start // BLOCK, (end - 1) // BLOCK
        missing = [b for b in range(b0, b1 + 1) if (path, b) not in self._cache]
        # fetch missing runs, extending each by a few blocks of read-ahead
        i = 0
        while i < len(missing):
            j = i
            while j + 1 < len(missing) and missing[j + 1] == missing[j] + 1:
                j += 1
            last_block = (size - 1) // BLOCK
            self._fetch(path, missing[i], min(last_block, missing[j] + 1))
            i = j + 1
        with self._lock:
            parts = []
            for b in range(b0, b1 + 1):
                blk = self._cache.get((path, b))
                if blk is None:  # evicted meanwhile
                    self._fetch(path, b, b)
                    blk = self._cache[(path, b)]
                else:
                    self._cache.move_to_end((path, b))
                parts.append(blk)
        buf = b"".join(parts)
        off = start - b0 * BLOCK
        return buf[off : off + (end - start)]

    def drop(self, path):
        with self._lock:
            for k in [k for k in self._cache if k[0] == path]:
                del self._cache[k]


def open_om(fs, rel):
    return OmFileReader.from_fsspec(fs, f"{BUCKET}/{rel}")
