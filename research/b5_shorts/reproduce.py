"""Step 1 of B5: B3 re-run with its own code on data fetched again, compared with its committed results.

Run:  .venv/bin/python research/b5_shorts/reproduce.py [--cache DIR] [--offline]

B3's download cache from October no longer exists. ``inputs.Fetcher`` (B3's ``data.Downloader`` with a browser
User-Agent and 3 s between requests) fills a new one with B3's own requests (Yahoo to 8 October 2026 00:00 UTC, Coin
Metrics' btc.csv); then ``research/b3_crypto/b3.py --offline`` runs on it, unchanged, twice in subprocesses:

* as Python 3.11 adds floats (``--py311-sum``: ``sum`` as a plain left fold). B3 ran under a Python before 3.12,
  whose ``sum`` of floats was that fold; 3.12 made it compensated (Neumaier), which moves B3's last digits;
* with this interpreter's own ``sum``.

Each run's results.json and results.md are compared with ``research/b3_crypto/``: byte for byte, and number by number
(the largest relative difference and where it is).
"""

from __future__ import annotations

import argparse
import builtins
import json
import logging
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
B3DIR = HERE.parent / "b3_crypto"
sys.path.insert(0, str(HERE))

import inputs  # noqa: E402

log = logging.getLogger("b5.reproduce")

SYMBOLS = ("BTC-USD", "ETH-USD", "XRP-USD", "ADA-USD", "SOL-USD", "NOK=X")  # b3.YAHOO and b3.FX


def fill(cache: Path, offline: bool) -> int:
    """B3's inputs in ``cache`` (fetched if missing); the number of requests made."""
    f = inputs.Fetcher(cache, offline=offline)
    try:
        for symbol in SYMBOLS:
            f.yahoo(symbol)
        f.coinmetrics_btc()
        return f.network_requests
    finally:
        f.close()


def numbers(a: object, b: object, path: str = "") -> tuple[list[tuple[float, str, float, float]], list[str]]:
    """Numeric differences (relative size, path, a, b) and other differences between two JSON trees."""
    num: list[tuple[float, str, float, float]] = []
    other: list[str] = []
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            other.append(f"{path}: keys {sorted(set(a) ^ set(b))}")
        for k in a:
            if k in b:
                n, o = numbers(a[k], b[k], f"{path}/{k}")
                num += n
                other += o
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            other.append(f"{path}: length {len(a)} vs {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            n, o = numbers(x, y, f"{path}[{i}]")
            num += n
            other += o
    elif isinstance(a, float) or isinstance(b, float):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            if a != b:
                num.append((abs(a - b) / max(abs(a), abs(b)), path, a, b))
        else:
            other.append(f"{path}: {a!r} vs {b!r}")
    elif a != b:
        other.append(f"{path}: {a!r} vs {b!r}")
    return num, other


def compare(committed: Path, fresh: Path) -> dict:
    a = json.loads((committed / "results.json").read_text())
    b = json.loads((fresh / "results.json").read_text())
    num, other = numbers(a, b)
    worst = max(num, default=None)
    # the largest difference in a number that is not itself a rounding residue (|x| > 1e-9)
    worst_real = max((n for n in num if max(abs(n[2]), abs(n[3])) > 1e-9), default=None)
    return {"json_identical": (committed / "results.json").read_bytes() == (fresh / "results.json").read_bytes(),
            "md_identical": (committed / "results.md").read_bytes() == (fresh / "results.md").read_bytes(),
            "numbers_differing": len(num), "other_differences": other[:20],
            "largest_relative": worst and {"relative": worst[0], "path": worst[1], "b3": worst[2], "now": worst[3]},
            "largest_relative_above_1e-9": worst_real and {"relative": worst_real[0], "path": worst_real[1],
                                                           "b3": worst_real[2], "now": worst_real[3]},
            "decision": b["decision"], "decision_same": a["decision"] == b["decision"],
            "verdicts_same": all(a["bar"][r]["clears"] == b["bar"][r]["clears"] for r in a["bar"])}


def reproduce(cache: Path, offline: bool, work: Path) -> dict:
    requests = fill(cache, offline)
    out: dict = {"cache": str(cache).replace(str(Path.home()), "~", 1), "network_requests": requests, "python": sys.version.split()[0], "runs": {}}
    for label, extra in (("python 3.11 sum", ["--py311-sum"]), ("this python's sum", [])):
        dest = work / label.replace(" ", "_").replace("'", "")
        dest.mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, str(Path(__file__)), "--run-b3", *extra, "--cache", str(cache), "--out", str(dest)]
        log.info("B3 on the new cache, %s", label)
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        out["runs"][label] = compare(B3DIR, dest)
    out["holds"] = out["runs"]["python 3.11 sum"]["json_identical"] and out["runs"]["python 3.11 sum"]["md_identical"]
    return out


def left_fold(iterable, /, start=0):
    """``sum`` as Python 3.11 and earlier add floats: a plain left fold."""
    total = start
    for x in iterable:
        total = total + x
    return total


@contextmanager
def python311_sum():
    """Inside the block, ``sum`` adds as Python 3.11 did (B3 ran on one), so B3's results can be compared exactly."""
    saved = builtins.sum
    builtins.sum = left_fold
    try:
        yield
    finally:
        builtins.sum = saved


def run_b3(argv: list[str], py311_sum: bool) -> int:
    if py311_sum:
        builtins.sum = left_fold
    sys.path.insert(0, str(B3DIR))
    import b3
    return b3.main(argv)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "nordic-signals" / "b5" / "b3")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--run-b3", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--py311-sum", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.run_b3:
        return run_b3(["--offline", "--cache", str(args.cache), "--out", str(args.out)], args.py311_sum)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    work = args.out or args.cache.parent / "reproduction"
    print(json.dumps(reproduce(args.cache, args.offline, work), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
