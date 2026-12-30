"""pump.fun launches for the pump-and-dump measurement in ``nordic_signals.pumpfun``. Nothing here trades.

Each run (every 5 minutes on Railway):

1. **Discover.** GeckoTerminal's list of the newest Solana pools,
   ``GET https://api.geckoterminal.com/api/v2/networks/solana/new_pools?page=N`` (documented, keyless), pages
   1 and 2, 15 seconds apart. Each page has the 20 newest pools, a minute or two old, and is cached for a
   minute. About three in four are pump.fun launches, some 25 a minute, so a page covers about half a minute of
   them: two pages give about 27 new launches a run, against up to 50 from the old list. The pools on pump.fun's
   bonding curve (dex ``pump-fun``) quoted in wrapped SOL are the launches, a rule the old list had no need of;
   only their token address is taken (the base token's id without ``solana_``). Each one not seen before is
   looked up on pump.fun, ``GET https://frontend-api-v3.pump.fun/coins-v3/{mint}`` (the unofficial API behind
   pump.fun, at most two a second, no Origin header), whose record is the one the old list gave: creator, launch
   time, market values, links, and now whether it is a Mayhem launch. Page 1's launches are looked up before
   page 2 is read. Every token is stored, so creators who launch token after token can be recognised; all new
   ones are scored (``sample`` can limit that to a random sample). A launch whose lookup fails is not stored.
   Each stored launch has ``discovered_via`` (``"geckoterminal"``, or ``"coingecko"`` with a key) and
   ``discovery_pages`` (the pages read that run) among its launch fields, and each run's counts are in its
   summary (``discovery``: launches listed, new, found, failed lookups by reason, skipped).

   With COINGECKO_API_KEY set (a free CoinGecko Demo key, as a variable on Railway), the same list comes from
   CoinGecko's API, ``GET https://api.coingecko.com/api/v3/onchain/networks/solana/new_pools?page=1``, with the
   key in the ``x-cg-demo-api-key`` header and never in the address, so no message, log or stored row holds
   it. One page a run keeps within the Demo plan's 10,000 calls a month, and from 20 January 2027 the Demo
   plan serves only page 1; it halves the launches seen, so the "serial" sign fires less often. A key that is
   not plain letters, digits, ``-`` and ``_`` is not sent, and a refused key (HTTP 401 or 403) fails discovery,
   naming the variable; there is no quiet fallback to the keyless list.
2. **Score** each sampled token once it is 10 minutes old:

   * price, trades and graduation from DexScreener,
     ``GET https://api.dexscreener.com/tokens/v1/solana/{mint,mint,...}`` (documented; up to 30 tokens per
     request and 300 requests a minute);
   * the creator wallet's last 200 transactions from Solana JSON-RPC ``getSignaturesForAddress``: how old
     the wallet is, or how busy;
   * holder concentration from ``getTokenLargestAccounts``, only when SOLANA_RPC_URL points at a private
     RPC node (Helius, QuickNode, ...), because the public node refuses that call with HTTP 429.
3. **Follow** the price of each measured token (tradable and fully checked, see ``pumpfun.tradable``;
   the rest are left as "scored") on DexScreener every run for the first 6 hours after scoring, then every 30
   minutes, recording it (and the peak so far) 1, 6 and 24 hours after scoring. At 24 hours the token is
   done and labelled. Every price seen for a token that passed also goes into ``pf_prices``, for the charts.
4. **Record** the fake-money portfolio's value (``pumpfun.snapshot``).

If discovery fails, the other steps still run, so the open positions and the accounts keep moving, and then the run
raises ``DiscoveryFailed``: it is logged as failed, with the reason, on the Data page and in ``/api/status``.
Discovery fails on an HTTP error, no answer, or an answer that is not JSON or has no list of pools on page 1; on a
page 1 without a single pump.fun launch quoted in SOL (pump.fun launches a token every few seconds, so that is never
a quiet moment: the API or its format has changed); on a key that is refused or not sent; when pump.fun's lookup
fails for the first 3 new launches in a row, with none answered (the rest are not tried, and the message names the
answer, such as HTTP 403); and on anything else that goes wrong in discovery, such as an answer of an unforeseen
shape. If those 3 lookups were all refused (HTTP 401 or 403), pump.fun has turned this client away, and it is asked
again only ``LOCK_PAUSE`` after the last try: the runs in between fail without a request, saying until when. Any
other failure (a timeout, a 5xx) is tried again at the next run. A 429 from GeckoTerminal on page 1 is not a failure
but a skipped run, with a warning: the keyless limit is about 5 calls a minute, shared by everyone on the same IP
address and varying with load, so it says nothing about whether the source works. A lasting problem shows anyway, as
pump.fun turns stale once its newest launch is 6 hours old (``pumpfun.STALE_AFTER``). Page 2 failing, a 429 from
pump.fun and 3 lookups failing in a row after one was answered, or 3 in all with no answer (all three stop the
lookups and the paging for the run), and lookups failing for some launches only (which are skipped) give a warning.
No discovery request is retried or redirected within a run, and each has a short timeout (20 seconds for a page, 10
for a lookup), so a slow source holds up the jobs that share the run's lane for well under a minute: the next run, 5
minutes later, is the next try (after a refusal, an hour later).

From 2 December 2026 pump.fun's own list of the newest coins
(``GET https://frontend-api-v3.pump.fun/coins?sort=created_timestamp&order=DESC&limit=50``, about a minute and
a half of launches) answered HTTP 404, "Cannot GET /coins": pump.fun had removed it, and no other public list
of its launches remained. For weeks every run was logged as a success with only a warning. No new launches were
discovered from 2 December 2026 until GeckoTerminal's list found its first; those launches have a
``discovered_via``, and the earliest of them marks the end of the gap (``pumpfun.NEW_POOLS_FROM`` splits the
funnel).

Between runs, ``PumpFunCollector.quote`` (every minute on Railway) fetches the open fake-money positions'
prices from DexScreener, so the page moves while it is open. Those quotes only feed the charts, the
positions' current value and the exit rules; the measurement keeps to the checks above, so its numbers do
not depend on how often anyone looks.

The exit rules need the first price seen beyond their line within 24 hours of scoring: at or above the
take-profit line for the main account (``profit_at``, ``profit_price``), and at or below half the scoring
price, the stup line, for the log (``cliff_at``, ``cliff_price``). The follow step records them for every
measured token and the quotes for the open positions. Tokens followed before a rule was recorded get it from
their price history (``_backfill_exits``). The trailing account's sale depends on the highest price so far,
so each run works it out from the price history of the tokens that passed (``_trail_exits``), checks and
quotes alike.

Hype at scoring: the social links the creator added at launch (pump.fun's own fields) and paid promotion on
DexScreener (a token profile, boosts). X and Telegram cannot be read without paid access or breaking their
terms, and pump.fun's comment threads are no longer served.

A token whose wallet (or, with a private node, holder) lookup failed is scored as incomplete and left out
of the results, so an outage cannot let tokens pass unchecked. A DexScreener request that fails counts
against no token; only a token DexScreener does not list is counted as missing.

Checked live on 2026-12-30. GeckoTerminal's new pools answered 24 of 24 calls at 15 seconds or more apart, with no
429, and listed 47 of the 48 launches on pump.fun's own list of Mayhem launches created in the minutes its pages
covered; a pool's creation time is the launch time and its address the bonding curve. The coins-v3 record has the
old list's fields except reply_count and real_sol_reserves. It answered 20 of 20 fresh launches at two a second at
about 01:25 UTC; from 04:27 UTC it answered every lookup with HTTP 403, "Client not allowed", most of them served
from Cloudflare's cache (refusals made for earlier requests to the same address, by whichever client), while
pump.fun's other lists still answered. Whether Railway is refused too is not known; discovery fails as long as it
is, asking once an hour. Nothing is done to get around the refusal. pump.fun's older per-token, trades and candle
endpoints are gone and its search does not match token addresses, so DexScreener is the only price source after
discovery.

GeckoTerminal's and CoinGecko's terms ask for attribution where their data is shown: the pump.fun page credits
them beside the launch figures. pump.fun allows automated access only as it expressly permits and has not
permitted this API, as it never had for the old list; the lookups are kept to the new launches of each run.

Unlike the other collectors, responses are not kept in the raw layer: at this frequency they would add
gigabytes a year, and ``pf_tokens`` holds everything the measurement uses.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import delete, func, or_, select, update

from .. import pumpfun
from ..http import FetchError
from ..store import UpsertResult, utcnow
from .base import Collector, RunSummary

log = logging.getLogger(__name__)

API = "https://frontend-api-v3.pump.fun"
# Discovery: GeckoTerminal's newest Solana pools without a key, or the same list from CoinGecko's API with a
# free Demo key in COINGECKO_API_KEY. Only the token address is taken from it.
NEW_POOLS = "https://api.geckoterminal.com/api/v2/networks/solana/new_pools"
NEW_POOLS_WITH_KEY = "https://api.coingecko.com/api/v3/onchain/networks/solana/new_pools"
KEY_VARIABLE = "COINGECKO_API_KEY"
KEY_HEADER = "x-cg-demo-api-key"
KEY_FORMAT = re.compile(r"[A-Za-z0-9_-]{8,128}")  # a CoinGecko key ("CG-" and letters and digits); nothing else is sent
GECKO_VERSION = "application/json;version=20230203"  # the API version GeckoTerminal's documentation says to pin
PAGES = 2  # keyless: page 1 holds about 14 pump.fun launches, two pages about 27; a third added about 1
PAGES_WITH_KEY = 1  # the Demo plan's 10,000 calls a month: one page a run is 8,928 calls in a 31-day month
PUMP_FUN_DEX = "pump-fun"  # GeckoTerminal's id for pump.fun's bonding curve; "pumpswap" is where tokens graduate
WRAPPED_SOL = "solana_So11111111111111111111111111111111111111112"
# A token address goes into the lookup's path. Solana's are 32-44 base58 characters; anything but letters and digits
# could change the path (a "/", "..", "?") or break the request (a control character).
MINT_FORMAT = re.compile(r"[A-Za-z0-9]{1,64}")
LOOKUP_FAILS = 3  # pump.fun lookups failing in a row: with none answered it has locked them, else the rest are skipped
# Once pump.fun has refused the first LOOKUP_FAILS lookups of a run, discovery asks again only this long after the
# last try, not every run: a client it has turned away should not keep knocking every 5 minutes. The runs in between
# fail, saying so. Other failures (a timeout, a 5xx) say nothing about this client, and the next run tries again.
LOCK_PAUSE = timedelta(hours=1)
REFUSALS = frozenset({"HTTP 401", "HTTP 403"})
PAGE_TIMEOUT = 20.0  # seconds; the shared client waits 60, and the pumpfun lane's other jobs wait behind this one
LOOKUP_TIMEOUT = 10.0  # a lookup is answered in about 0.15 s
DEXSCREENER = "https://api.dexscreener.com/tokens/v1/solana"
PUBLIC_RPC = "https://api.mainnet-beta.solana.com"
SUPPLY = 1e9  # every pump.fun token has a billion

SCORE_AGE = timedelta(minutes=10)
FAST_PHASE = timedelta(hours=6)
SLOW_INTERVAL = timedelta(minutes=29)  # every 30 minutes, with slack for run times
HORIZON = timedelta(hours=24)
CHECKPOINTS = (("price_1h", timedelta(hours=1)), ("price_6h", timedelta(hours=6)), ("price_24h", HORIZON))
PEAK_AT = {"price_1h": "peak_1h", "price_6h": "peak_6h"}  # at 24 hours the peak is peak_after
MISSING_BEFORE_SCORING = 3  # runs without a DexScreener pair before a new token is given up
MISSING_AFTER_SCORING = 12
SERIAL_WINDOW = timedelta(hours=24)
KEEP_SKIPPED = timedelta(days=7)
PRICE_HISTORY = timedelta(days=7)  # pf_prices; the checkpoint prices in pf_tokens are kept for good
DEX_BATCH = 30
EMPTY_IS_OUTAGE = 5  # tokens asked for in one run: empty answers for all of this many count against none
SIGNATURE_LIMIT = 200  # enough to see a new wallet's first transaction, or a busy wallet's pace
# pump.fun's own fields kept for each launch. Its records stopped carrying reply_count and real_sol_reserves when
# the old list closed; earlier launches still have them. mayhem (pump.fun's Mayhem mode, absent for other
# launches), quote_mint and protocol are kept from the switch to GeckoTerminal on; the old list's launches lack them.
LAUNCH_FIELDS = ("market_cap", "usd_market_cap", "ath_market_cap", "complete", "bonding_curve",
                 "associated_bonding_curve", "pool_address", "program", "nsfw", "is_banned",
                 "twitter", "telegram", "website", "mayhem", "quote_mint", "protocol")
# What a failed request is called in a warning, which the Data page shows.
NORWEGIAN = {"no answer": "ikke noe svar", "not JSON": "ikke JSON", "no usable record": "ingen brukbar oppføring",
             "no list of pools": "ingen liste over pooler"}


class DiscoveryFailed(Exception):
    """New launches could not be found. Raised at the end of the run, once the rest is done."""


@dataclass
class _Lookups:
    """One run's pump.fun lookups, across the pages of new pools."""

    listed: dict[str, None] = field(default_factory=dict)  # pump.fun launches on the pages read, in order
    new: int = 0  # of those, not stored before: the ones to look up
    coins: list[dict[str, Any]] = field(default_factory=list)  # pump.fun's records of the ones it answered
    failed: Counter[str] = field(default_factory=Counter)  # lookups that failed, by what went wrong
    in_a_row: int = 0  # lookups failed since the last one answered
    skipped: int = 0  # new launches not looked up: after a 429, too many failures in a row, or too many unanswered
    stopped: str | None = None  # why the lookups stopped for this run: "429", "in a row", "slow" or "locked"


class PumpFunCollector(Collector):
    source = "pumpfun"

    def run(self, *, sample: int = 50, now: datetime | None = None,
            rng: random.Random | None = None) -> RunSummary:
        now = now or utcnow()
        self.rpc_url = os.environ.get("SOLANA_RPC_URL") or PUBLIC_RPC
        self.private_rpc = self.rpc_url != PUBLIC_RPC
        self._warned: set[str] = set()
        self._key = ""
        self.discovery_failed: str | None = None
        try:
            self._discover(now, sample, rng or random.Random())
        except Exception as exc:  # an answer of a shape nobody foresaw: the open positions are still followed
            log.debug("pumpfun discovery failed", exc_info=True)
            self.discovery_failed = f"no new launches: {type(exc).__name__}: {exc}"
        self._score(now)
        self._follow(now)
        self._backfill_exits(now)
        self._trail_exits(now)
        self._prune(now)
        pumpfun.snapshot(self.store, now)  # the fake-money portfolio's value, for the chart
        if self.discovery_failed:  # last, so everything above has been done; jobs.run_source logs the run as failed
            raise DiscoveryFailed(self._hide_key(self.discovery_failed))
        return self.summary

    # 1. Discover

    def _discover(self, now: datetime, sample: int, rng: random.Random) -> None:
        t = self._table()
        fresh = self._new_launches(now)
        chosen = set(rng.sample(sorted(c["mint"] for c in fresh), min(sample, len(fresh))))
        rows = []
        for c in fresh:
            created = datetime.fromtimestamp(c["created_timestamp"] / 1000, timezone.utc)
            rows.append({
                "mint": c["mint"], "name": c.get("name"), "symbol": c.get("symbol"), "creator": c.get("creator"),
                "created_at": created,
                # The run's start, or the launch time if later: a page read later in the run can list a launch
                # created after the run began.
                "discovered_at": max(now, created),
                "sampled": c["mint"] in chosen, "status": "new" if c["mint"] in chosen else "skipped",
                "launch": {**{k: c[k] for k in LAUNCH_FIELDS if c.get(k) is not None},
                           "discovered_via": self._via, "discovery_pages": self._pages},
                "peak_before": _ath_price(c), "misses": 0,
            })
        if rows:
            with self.store.engine.begin() as conn:
                conn.execute(self.store._insert(t).on_conflict_do_nothing(index_elements=["mint"]), rows)
        self.summary.add("pf_tokens", UpsertResult(inserted=len(rows)))

    def _new_launches(self, now: datetime) -> list[dict[str, Any]]:
        """pump.fun's record of each new launch not stored before, from GeckoTerminal's newest Solana pools: page 1
        and its new launches looked up, then the next page, while each answers and the lookups go on.

        A 429 on page 1 is a skipped run with a warning, not a failure: the keyless limit (about 5 calls a minute)
        is shared by everyone on the same IP address, Railway's included, and varies with load, so it says nothing
        about whether the source works. The next run tries again, and a lasting problem still shows, as pump.fun
        turns stale once its newest launch is ``pumpfun.STALE_AFTER`` old. Anything else wrong with page 1 fails
        discovery, and so does a page 1 without a single pump.fun launch quoted in SOL: about three in four new
        Solana pools are pump.fun launches, so the API or its format has changed. A later page that cannot be read
        ends the paging, with a warning, and so do lookups that have stopped (``_look_up``): reading on would only
        cost calls."""
        key = os.environ.get(KEY_VARIABLE, "").strip()
        self._key, self._via, self._pages = key, "coingecko" if key else "geckoterminal", 0
        lookups = _Lookups()
        # The run's counts, in runs.summary: pump.fun launches listed on the pages read, those not stored before,
        # those pump.fun's lookup answered (stored), failed lookups by what went wrong, and those not looked up.
        report: dict[str, Any] = {"via": self._via, "pages": 0, "listed": 0, "new": 0, "found": 0, "failed": {},
                                  "skipped": 0}
        self.summary.details["discovery"] = report
        # Carried on until a lookup is answered, so the next run knows since when and when it was last tried; a run
        # that cannot tell (GeckoTerminal failing, say) keeps it, and the next one asks pump.fun again.
        if locked := self._locked_before():
            report["locked"] = locked
            if now < (probed := datetime.fromisoformat(locked["probed"])) + LOCK_PAUSE:
                self.discovery_failed = (
                    f"no new launches: pump.fun's lookup has refused this client since {_shown(locked['since'])} "
                    f"({locked['reason']} at the last try, {_shown(locked['probed'])}), so discovery is paused until "
                    f"{_shown(probed + LOCK_PAUSE)}")
                return []
        if key and not KEY_FORMAT.fullmatch(key):  # a header cannot carry everything, and an error would quote it
            self.discovery_failed = (f"no new launches: {KEY_VARIABLE} does not hold a plain CoinGecko key (only "
                                     "letters, digits, - and _), so it was not sent; check the variable")
            return []
        if key:  # sent only in the header, never in the address, which the messages and logs show
            name, url, pages, headers = "CoinGecko", NEW_POOLS_WITH_KEY, PAGES_WITH_KEY, {KEY_HEADER: key}
        else:
            name, url, pages, headers = "GeckoTerminal", NEW_POOLS, PAGES, {"Accept": GECKO_VERSION}
        t = self._table()
        for page in range(1, pages + 1):
            status, body, error = self._get_once(url, params={"page": page}, headers=headers, timeout=PAGE_TIMEOUT)
            pools = body.get("data") if isinstance(body, dict) else None
            if status == 429:
                self._warn_once("new_pools 429", (
                    f"{name} svarte HTTP 429 (for mange forespørsler), så ingen nye lanseringer ble hentet denne "
                    "gangen. Neste kjøring prøver igjen." if page == 1 else
                    f"{name} svarte HTTP 429 (for mange forespørsler) på side {page} av de nye poolene, så denne "
                    f"kjøringen bruker bare {_first_pages(page)}."))
                break
            if key and status in (401, 403):
                self.discovery_failed = (f"no new launches: CoinGecko refused the key in {KEY_VARIABLE} "
                                         f"(GET {url}?page={page} -> HTTP {status}); check the variable")
                return []
            if error or not isinstance(pools, list):
                if page == 1:
                    error = error or f"GET {url}?page=1 answered without a list of pools"
                    self.discovery_failed = f"no new launches: {error}"
                    return []
                why = _failure(status) if error else "no list of pools"
                self._warn_once("new_pools", f"{name}s side {page} av de nye poolene kunne ikke leses "
                                             f"({NORWEGIAN.get(why, why)}), så denne kjøringen bruker bare "
                                             f"{_first_pages(page)}.")
                break
            self._pages = report["pages"] = page
            listed = [m for m in dict.fromkeys(_pump_fun_launches(pools)) if m not in lookups.listed]
            if page == 1 and not listed:
                self.discovery_failed = (f"no new launches: GET {url}?page=1 listed no pump.fun launch quoted in SOL "
                                         f"among {len(pools)} new pools")
                return []
            lookups.listed.update(dict.fromkeys(listed))
            known = {r["mint"] for r in self.store.query(select(t.c.mint).where(t.c.mint.in_(listed)))} if listed \
                else set()
            new = [m for m in listed if m not in known]
            lookups.new += len(new)
            self._look_up(new, lookups)
            report.update(listed=len(lookups.listed), new=lookups.new, found=len(lookups.coins),
                          failed=dict(lookups.failed), skipped=lookups.skipped)
            if lookups.stopped:
                break
        if lookups.coins:  # pump.fun answers again
            report.pop("locked", None)
        if lookups.stopped == "locked" and set(lookups.failed) <= REFUSALS:  # turned away: ask again after LOCK_PAUSE
            report["locked"] = {"since": (locked or {}).get("since") or now.isoformat(), "probed": now.isoformat(),
                                "reason": _counted(lookups.failed)}
            self.discovery_failed += f"; the next try is after {_shown(now + LOCK_PAUSE)}"
        if lookups.stopped == "locked":
            return []
        if lookups.stopped == "429":
            self._warn_once("coins-v3 429", f"pump.fun svarte HTTP 429 (for mange forespørsler), så "
                                            f"{lookups.skipped} av {lookups.new} nye lanseringer ble hoppet over "
                                            "denne gangen.")
        if lookups.stopped == "slow":
            self._warn_once("coins-v3 slow", f"pump.fun svarte ikke på {LOOKUP_FAILS} oppslag, så "
                                             f"{lookups.skipped} av {lookups.new} nye lanseringer ble hoppet over "
                                             "denne gangen.")
        if lookups.stopped == "in a row":
            self._warn_once("coins-v3 in a row", f"pump.fun-oppslaget feilet {LOOKUP_FAILS} ganger på rad, så "
                                                 f"{lookups.skipped} av {lookups.new} nye lanseringer ble hoppet "
                                                 "over denne gangen.")
        if lookups.failed:
            self._warn_once("coins-v3", f"{sum(lookups.failed.values())} av {lookups.new} nye lanseringer ble "
                                        "hoppet over fordi pump.fun-oppslaget feilet "
                                        f"({_counted(lookups.failed, NORWEGIAN)}).")
        return lookups.coins

    def _look_up(self, mints: list[str], lookups: _Lookups) -> None:
        """pump.fun's record of each new launch (``GET {API}/coins-v3/{mint}``): the same fields its old list of the
        newest coins gave. A lookup that fails skips that launch, with one warning for the run.

        The lookups stop for the run (``lookups.stopped``) on a 429; when the first ``LOOKUP_FAILS`` all fail, which
        means pump.fun has locked the lookup (if they were refusals) or is down, and discovery fails, naming the
        answer; and, once one has been answered, after ``LOOKUP_FAILS`` failures in a row or ``LOOKUP_FAILS``
        unanswered in all, so a pump.fun that answers some and hangs on the rest holds up the run (and the lane's
        other jobs) for about half a minute of timeouts, not half an hour."""
        for i, mint in enumerate(mints):
            status, coin, error = self._get_once(f"{API}/coins-v3/{mint}", timeout=LOOKUP_TIMEOUT)
            if status == 429:
                lookups.stopped, lookups.skipped = "429", lookups.skipped + len(mints) - i
                return
            if error or not _usable(coin, mint):
                lookups.failed[_failure(status) if error else "no usable record"] += 1
                lookups.in_a_row += 1
            else:
                lookups.coins.append(coin)
                lookups.in_a_row = 0
            rest = len(mints) - i - 1
            if not lookups.coins and sum(lookups.failed.values()) >= LOOKUP_FAILS:
                more = lookups.new > LOOKUP_FAILS
                lookups.stopped, lookups.skipped = "locked", lookups.new - LOOKUP_FAILS
                self.discovery_failed = (
                    f"no new launches: GET {API}/coins-v3/{{mint}} failed for "
                    f"{f'the first {LOOKUP_FAILS} of {lookups.new}' if more else f'all {LOOKUP_FAILS}'} new "
                    f"launches ({_counted(lookups.failed)}), so pump.fun "
                    f"{'may have locked the lookup' if set(lookups.failed) <= REFUSALS else 'may be down'}"
                    + ("; the rest were not tried" if more else ""))
                return
            if lookups.in_a_row >= LOOKUP_FAILS and rest:
                lookups.stopped, lookups.skipped = "in a row", lookups.skipped + rest
                return
            if lookups.failed["no answer"] >= LOOKUP_FAILS and rest:  # each waited LOOKUP_TIMEOUT
                lookups.stopped, lookups.skipped = "slow", lookups.skipped + rest
                return

    def _locked_before(self) -> dict[str, str] | None:
        """The last finished run's record of a refused lookup (``discovery.locked``: since when, the last try, and
        its answers), or None: it ends as soon as a try finds pump.fun answering again."""
        runs = self.store.table("runs")
        summary = self.store.scalar(select(runs.c.summary).where(runs.c.source == "pumpfun",
                                                                 runs.c.finished_at.is_not(None))
                                    .order_by(runs.c.id.desc()).limit(1))
        locked = ((summary or {}).get("discovery") or {}).get("locked") if isinstance(summary, dict) else None
        try:
            if (isinstance(locked, dict) and isinstance(locked.get("reason"), str)
                    and all(datetime.fromisoformat(locked[k]).tzinfo for k in ("since", "probed"))):
                return locked
        except (KeyError, TypeError, ValueError):  # not a record this code wrote: ask pump.fun as usual
            pass
        return None

    def _get_once(self, url: str, *, timeout: float, **kwargs: Any) -> tuple[int | None, Any, str | None]:
        """One GET, never repeated: the HTTP status (None for no answer), the JSON body (None if there is none),
        and what went wrong (None if nothing did).

        The shared client repeats a 429 or 5xx up to three times, after the host's Retry-After or its own interval,
        and GeckoTerminal sends Retry-After: 0, so that would be three more calls within a minute to a host that
        has just said no; the run handles each answer itself, and the next run is the next try. Redirects are not
        followed either: they would skip the host's interval, and take the CoinGecko key to wherever they point."""
        try:
            resp = self.client.request("GET", url, allow_status=range(400, 600), retries=0, timeout=timeout,
                                       follow_redirects=False, **kwargs)
        except FetchError as exc:  # no answer: the message names the error
            return None, None, str(exc)
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:  # a corrupt body, an address httpx refuses
            return None, None, f"GET {url}: {type(exc).__name__}: {exc}"
        finally:
            self.summary.fetches += 1
        if resp.status >= 300:
            return resp.status, None, f"GET {resp.url} -> HTTP {resp.status}"
        try:
            return resp.status, json.loads(resp.body), None
        except ValueError:
            return resp.status, None, f"GET {resp.url} answered something that is not JSON"

    def _hide_key(self, text: str) -> str:
        """The text without the CoinGecko key, should an error ever quote it."""
        return text.replace(self._key, "***") if len(self._key) >= 8 else text  # shorter is no key, just a typo

    # 2. Score

    def _score(self, now: datetime) -> None:
        t = self._table()
        due = [dict(r) for r in self.store.query(
            select(t).where(t.c.status == "new", t.c.created_at <= now - SCORE_AGE))]
        pairs, unchecked = self._pairs([r["mint"] for r in due])
        prices = []
        for r in due:
            pair = pairs.get(r["mint"])
            if pair is None:
                if r["mint"] not in unchecked:
                    misses = r["misses"] + 1
                    status = "missing" if misses >= MISSING_BEFORE_SCORING else "new"
                    self._update(r["mint"], misses=misses, status=status)
                continue
            features = self._features(r, pair, now)
            signs = pumpfun.warning_signs(features)
            active = pumpfun.tradable(features)
            price = features["price"]
            passed = active and features["complete"] and not signs
            measured = active and features["complete"]  # only these are followed: nothing else is measured
            self._update(r["mint"], status="tracking" if measured else "scored", scored_at=now, misses=0,
                         screen_version=pumpfun.SCREEN_VERSION,
                         features=features, warnings=signs, active=active, complete=features["complete"],
                         passed=passed, price_t=price, peak_after=price, low_after=price, last_price=price,
                         last_checked_at=now, graduated=features["graduated"])
            if passed:
                prices.append({"mint": r["mint"], "at": now, "price": price})
        self._record_prices(prices)
        self.summary.add("pf_tokens", UpsertResult(updated=len(due)))

    def _features(self, r: dict[str, Any], pair: dict[str, Any], now: datetime) -> dict[str, Any]:
        created, launch = _utc(r["created_at"]), r["launch"] or {}
        txns = pair.get("txns") or {}
        m5, h1 = txns.get("m5") or {}, txns.get("h1") or {}
        f: dict[str, Any] = {
            "age_min": round((now - created).total_seconds() / 60, 1),
            "price": pair["price"],
            "launch_multiple": round(pair["price"] / pumpfun.LAUNCH_PRICE, 3),
            "peak_before": max(p for p in (r["peak_before"], pair["price"]) if p),
            "market_cap_usd": pair.get("marketCap"),
            "trades_5m": (m5.get("buys") or 0) + (m5.get("sells") or 0),
            "buys_1h": h1.get("buys"),
            "sells_1h": h1.get("sells"),
            "volume_1h_usd": (pair.get("volume") or {}).get("h1"),
            "dex": pair.get("dexId"),
            "graduated": pair.get("dexId") == "pumpswap" or bool(launch.get("complete")),
            "links": pumpfun._links(launch),
            "dex_profile": bool(pair.get("info")),  # a paid token profile on DexScreener
            "boosts": int((pair.get("boosts") or {}).get("active") or 0),  # paid DexScreener boosts
            "serial": self._serial(r, now),
            **self._creator(r["creator"], created),
        }
        needs_holders = self.private_rpc and not f["graduated"]
        if needs_holders:
            f["top10_share"] = self._top10_share(r["mint"], launch.get("associated_bonding_curve"))
        f["complete"] = "creator_tx" in f and (not needs_holders or f["top10_share"] is not None)
        return f

    def _serial(self, r: dict[str, Any], now: datetime) -> int:
        """Other launches by the same creator seen from 24 hours before this one until now."""
        if not r["creator"]:
            return 0
        t = self._table()
        return self.store.scalar(select(func.count()).select_from(t).where(
            t.c.creator == r["creator"], t.c.mint != r["mint"],
            t.c.created_at >= _utc(r["created_at"]) - SERIAL_WINDOW, t.c.created_at <= now))

    def _creator(self, creator: str | None, created: datetime) -> dict[str, Any]:
        """The creator wallet's age before the launch, or how busy it is, from its latest transactions."""
        signatures = self._rpc("getSignaturesForAddress", [creator, {"limit": SIGNATURE_LIMIT}]) if creator else None
        times = [s["blockTime"] for s in signatures or [] if s.get("blockTime")]
        if not times:
            return {}
        oldest, newest = (datetime.fromtimestamp(x, timezone.utc) for x in (min(times), max(times)))
        span_h = max((newest - oldest).total_seconds() / 3600, 1 / 60)
        return {
            "creator_tx": len(signatures),
            "creator_history_complete": len(signatures) < SIGNATURE_LIMIT,  # then the oldest is the wallet's first
            "creator_age_h": round((created - oldest).total_seconds() / 3600, 2),
            "creator_tx_per_h": round(len(signatures) / span_h, 1),
        }

    def _top10_share(self, mint: str, curve_account: str | None) -> float | None:
        accounts = self._rpc("getTokenLargestAccounts", [mint])
        if not accounts:
            return None
        amounts = [float(a.get("uiAmountString") or a.get("uiAmount") or 0)
                   for a in accounts if a.get("address") != curve_account]
        return round(sum(sorted(amounts, reverse=True)[:10]) / SUPPLY, 4)

    # 3. Follow

    def _follow(self, now: datetime) -> None:
        t = self._table()
        rows = [dict(r) for r in self.store.query(select(t).where(t.c.status.in_(("new", "tracking"))))]
        due = [r for r in rows if _due(r, now)]
        pairs, unchecked = self._pairs([r["mint"] for r in due])
        prices = []
        for r in due:
            pair = pairs.get(r["mint"])
            if r["status"] == "new":  # not scored yet: only keep the peak, for the "already collapsed" sign
                if pair:
                    self._update(r["mint"], peak_before=max(p for p in (r["peak_before"], pair["price"]) if p))
                continue
            if pair is None and r["mint"] in unchecked:
                continue  # the request failed; try again next run
            if pair is None:
                misses = r["misses"] + 1
                self._update(r["mint"], misses=misses, last_checked_at=now,
                             status="missing" if misses >= MISSING_AFTER_SCORING else "tracking")
                continue
            price = pair["price"]
            if r["passed"]:
                prices.append({"mint": r["mint"], "at": now, "price": price})
            changes: dict[str, Any] = {
                "last_price": price, "last_checked_at": now, "misses": 0,  # misses in a row, not in a lifetime
                "peak_after": max(r["peak_after"] or price, price), "low_after": min(r["low_after"] or price, price),
                "graduated": bool(r["graduated"]) or pair.get("dexId") == "pumpswap",
            }
            elapsed = now - _utc(r["scored_at"])
            changes.update(_exits(r, price, elapsed, now))
            for column, after in CHECKPOINTS:
                if r[column] is None and elapsed >= after:
                    changes[column] = price
                    if column in PEAK_AT:
                        changes[PEAK_AT[column]] = changes["peak_after"]
            if elapsed >= HORIZON:
                final = changes.get("price_24h", r["price_24h"])
                changes.update(status="done", collapsed=final <= pumpfun.COLLAPSE_LEVEL * changes["peak_after"])
            self._update(r["mint"], **changes)
        self._record_prices(prices)
        self.summary.add("pf_tokens", UpsertResult(updated=len(due)))

    def _prune(self, now: datetime) -> None:
        """Launches outside the sample are only needed to spot serial creators; price history only for a week."""
        t, p = self._table(), self.store.table("pf_prices")
        with self.store.engine.begin() as conn:
            conn.execute(delete(t).where(t.c.status == "skipped", t.c.created_at < now - KEEP_SKIPPED))
            conn.execute(delete(p).where(p.c.at < now - PRICE_HISTORY))

    # Live quotes

    def quote(self, now: datetime | None = None) -> int:
        """The open positions' prices, of every fake account, stored when they changed; returns how many."""
        now = now or utcnow()
        self._warned = set()
        positions = {p["mint"]: p for account in pumpfun.accounts(self.store).values() for p in account["open"]}
        pairs, _ = self._pairs(list(positions))
        latest = pumpfun.latest_prices(self.store, list(pairs))
        changed = [{"mint": mint, "at": now, "price": pair["price"]} for mint, pair in pairs.items()
                   if mint not in latest or latest[mint][1] != pair["price"]]
        self._record_prices(changed)
        for mint, pair in pairs.items():
            position = positions[mint]
            if changes := _exits(position, pair["price"], now - position["opened_at"], now):
                self._update(mint, **changes)
        return len(changed)

    def _backfill_exits(self, now: datetime) -> None:
        """Tokens followed before an exit rule's price was recorded: find it in their price history.

        Only tokens that passed have a history, and only for a week. The quotes are in it too, so this finds
        the price the follow step or the quotes would have recorded."""
        t, p = self._table(), self.store.table("pf_prices")
        for name, beyond in (("cliff", p.c.price <= pumpfun.CLIFF * t.c.price_t),
                             ("profit", p.c.price >= pumpfun.PROFIT_LINE * t.c.price_t)):
            rows = self.store.query(
                select(t.c.mint, t.c.scored_at, p.c.at, p.c.price).join(p, p.c.mint == t.c.mint)
                .where(t.c.passed.is_(True), t.c[f"{name}_at"].is_(None), t.c.scored_at >= now - PRICE_HISTORY,
                       p.c.at > t.c.scored_at, beyond)
                .order_by(t.c.mint, p.c.at))
            first: dict[str, Any] = {}
            for r in rows:
                if r["mint"] not in first and _utc(r["at"]) <= _utc(r["scored_at"]) + HORIZON:
                    first[r["mint"]] = r
            for mint, r in first.items():
                self._update(mint, **{f"{name}_at": r["at"], f"{name}_price": r["price"]})

    def _trail_exits(self, now: datetime) -> None:
        """The trailing account's sales: once the price has reached the take-profit line, the first price at
        least ``pumpfun.TRAIL`` below the highest since scoring, within 24 hours.

        From the price history, so the quotes between runs count. Tokens still in their 24 hours (and an hour
        more, for the last prices) are worked out again each run; older ones once, when first seen here."""
        t, p = self._table(), self.store.table("pf_prices")
        rows = self.store.query(select(t.c.mint, t.c.scored_at, t.c.price_t, t.c.trail_peak).where(
            t.c.passed.is_(True), t.c.trail_at.is_(None), t.c.scored_at >= now - PRICE_HISTORY,
            or_(t.c.trail_peak.is_(None), t.c.scored_at >= now - HORIZON - timedelta(hours=1))))
        if not rows:
            return
        paths: dict[str, list[tuple[datetime, float]]] = {}
        for r in self.store.query(select(p.c.mint, p.c.at, p.c.price)
                                  .where(p.c.mint.in_([r["mint"] for r in rows])).order_by(p.c.mint, p.c.at)):
            paths.setdefault(r["mint"], []).append((_utc(r["at"]), r["price"]))
        for r in rows:
            scored, peak, sold = _utc(r["scored_at"]), r["price_t"], None
            for at, price in paths.get(r["mint"], []):
                if not scored < at <= scored + HORIZON:
                    continue
                peak = max(peak, price)
                if peak >= pumpfun.PROFIT_LINE * r["price_t"] and price <= (1 - pumpfun.TRAIL) * peak:
                    sold = (at, price)
                    break
            changes: dict[str, Any] = {"trail_peak": peak} if peak != r["trail_peak"] else {}
            if sold:
                changes.update(trail_at=sold[0], trail_price=sold[1])
            if changes:
                self._update(r["mint"], **changes)

    def _record_prices(self, rows: list[dict[str, Any]]) -> None:
        if rows:
            p = self.store.table("pf_prices")
            with self.store.engine.begin() as conn:
                conn.execute(self.store._insert(p).on_conflict_do_nothing(index_elements=["mint", "at"]), rows)

    # Sources

    def _pairs(self, mints: list[str]) -> tuple[dict[str, dict[str, Any]], set[str]]:
        """Each token's SOL pair on DexScreener with its price in SOL, preferring PumpSwap once it has graduated,
        and the tokens whose request failed."""
        found: dict[str, dict[str, Any]] = {}
        unchecked: set[str] = set()
        answers = []
        for i in range(0, len(mints), DEX_BATCH):
            chunk = mints[i:i + DEX_BATCH]
            data = self._request("GET", f"{DEXSCREENER}/{','.join(chunk)}")
            if isinstance(data, list):
                answers.append((chunk, data))
            else:
                unchecked.update(chunk)
        # Empty answers for every one of several tokens asked at once are an outage, not all of them vanishing.
        if not any(data for _, data in answers) and sum(len(chunk) for chunk, _ in answers) >= EMPTY_IS_OUTAGE:
            unchecked.update(m for chunk, _ in answers for m in chunk)
            return found, unchecked
        for chunk, data in answers:
            for p in data:
                mint = (p.get("baseToken") or {}).get("address")
                if mint not in chunk or (p.get("quoteToken") or {}).get("symbol") not in ("SOL", "WSOL"):
                    continue
                try:
                    price = float(p.get("priceNative") or 0)
                except ValueError:
                    continue
                if price > 0 and (mint not in found or _rank(p) > _rank(found[mint])):
                    found[mint] = {**p, "price": price}
        return found, unchecked

    def _rpc(self, method: str, params: list[Any]) -> Any:
        payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        body = self._request("POST", self.rpc_url, content=payload, headers={"Content-Type": "application/json"},
                             allow_status=(429,))
        if not isinstance(body, dict) or "error" in body:
            reason = body.get("error") if isinstance(body, dict) else "HTTP 429 or no response"
            self._warn_once(method, f"{method} gave no result: {reason}")
            return None
        result = body.get("result")
        return result["value"] if isinstance(result, dict) and "value" in result else result

    def _request(self, method: str, url: str, **kwargs: Any) -> Any:
        """A JSON request that, unlike ``Collector.fetch``, is not kept in the raw layer."""
        try:
            resp = self.client.request(method, url, **kwargs)
        except FetchError as exc:
            self._warn_once(url.split("?")[0][:60], str(exc))
            return None
        finally:
            self.summary.fetches += 1
        return json.loads(resp.body) if resp.status < 400 else None

    def _warn_once(self, key: str, message: str) -> None:
        if key not in self._warned:
            self._warned.add(key)
            self.warn(message)

    def _update(self, mint: str, **values: Any) -> None:
        t = self._table()
        with self.store.engine.begin() as conn:
            conn.execute(update(t).where(t.c.mint == mint).values(**values))

    def _table(self):
        return self.store.table("pf_tokens")


def _exits(r: dict[str, Any], price: float, elapsed: timedelta, now: datetime) -> dict[str, Any]:
    """The lines this price crosses for the first time within 24 hours of scoring: at or above the take-profit
    line, where the main account sells, and at or below half the scoring price, the stup line, kept for the
    log."""
    if not r["price_t"] or not timedelta(0) < elapsed <= HORIZON:
        return {}
    changes: dict[str, Any] = {}
    if r["cliff_at"] is None and price <= pumpfun.CLIFF * r["price_t"]:
        changes.update(cliff_at=now, cliff_price=price)
    if r["profit_at"] is None and price >= pumpfun.PROFIT_LINE * r["price_t"]:
        changes.update(profit_at=now, profit_price=price)
    return changes


def _due(r: dict[str, Any], now: datetime) -> bool:
    if r["status"] == "new":
        return _utc(r["discovered_at"]) < now  # seen in an earlier run and not scored yet
    elapsed = now - _utc(r["scored_at"])
    if elapsed <= timedelta(0):
        return False  # scored in this run
    if elapsed <= FAST_PHASE or any(r[c] is None and elapsed >= after for c, after in CHECKPOINTS):
        return True
    return r["last_checked_at"] is None or now - _utc(r["last_checked_at"]) >= SLOW_INTERVAL


def _rank(pair: dict[str, Any]) -> tuple[bool, float]:
    return pair.get("dexId") == "pumpswap", float((pair.get("volume") or {}).get("h24") or 0)


def _pump_fun_launches(pools: list[Any]) -> list[str]:
    """The token address of each pool on pump.fun's bonding curve quoted in SOL, in the list's order. Other DEXes'
    pools are left out, PumpSwap's among them (a token's pool there opens when it graduates, not at launch), and so
    are launches quoted in another token, whose market values pump.fun gives in that token, and addresses that are
    not plain letters and digits."""
    mints = []
    for pool in pools:
        base = _related(pool, "base_token")
        if (_related(pool, "dex") == PUMP_FUN_DEX and _related(pool, "quote_token") == WRAPPED_SOL
                and base.startswith("solana_") and MINT_FORMAT.fullmatch(base.removeprefix("solana_"))):
            mints.append(base.removeprefix("solana_"))
    return mints


def _usable(coin: Any, mint: str) -> bool:
    """pump.fun's record of this launch on Solana, with its launch time in milliseconds since 1970 (before 2096)."""
    created = coin.get("created_timestamp") if isinstance(coin, dict) else None
    return (isinstance(coin, dict) and coin.get("mint") == mint
            and isinstance(created, (int, float)) and not isinstance(created, bool) and 0 < created < 4e12
            and str(coin.get("chain_id", "solana")).startswith("solana"))


def _related(pool: Any, name: str) -> str:
    """The id of a pool's related object in GeckoTerminal's answer ("solana_<address>" for tokens), or ""."""
    try:
        return str(pool["relationships"][name]["data"]["id"])
    except (KeyError, TypeError):
        return ""


def _failure(status: int | None) -> str:
    return "no answer" if status is None else f"HTTP {status}" if status >= 300 else "not JSON"


def _counted(failures: Counter[str], words: dict[str, str] | None = None) -> str:
    return ", ".join(f"{n} × {(words or {}).get(why, why)}" for why, n in failures.most_common())


def _shown(at: datetime | str) -> str:
    """A time as the messages give it: 2026-12-30 05:15 UTC."""
    at = datetime.fromisoformat(at) if isinstance(at, str) else at
    return f"{at.astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC"


def _first_pages(page: int) -> str:
    return "side 1" if page == 2 else f"side 1–{page - 1}"


def _ath_price(c: dict[str, Any]) -> float | None:
    """pump.fun gives the all-time-high market cap in USD and the current one in both SOL and USD."""
    sol, usd, ath = c.get("market_cap"), c.get("usd_market_cap"), c.get("ath_market_cap")
    if sol and usd and ath:
        return ath * (sol / usd) / SUPPLY
    return sol / SUPPLY if sol else None


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
