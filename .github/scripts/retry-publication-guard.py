#!/usr/bin/env python3
"""Retry temporary transport failures without relaxing the immutable release guard."""
import json
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "source/.github/scripts"))
from publication_guard import publication_guard

TRANSIENT_HTTP = {429, 500, 502, 503, 504}


def verify(tag, sha, *, guard=publication_guard, sleep=time.sleep):
    for attempt in range(4):
        try:
            return guard(tag, sha)
        except HTTPError as exc:
            if exc.code not in TRANSIENT_HTTP or attempt == 3:
                raise
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 3:
                raise
        sleep(2 ** (attempt + 1))


if __name__ == "__main__":
    try:
        print(json.dumps(verify(*sys.argv[1:])))
    except Exception as exc:
        print(f"PUBLICATION_BLOCKED: {exc}", file=sys.stderr)
        sys.exit(1)
