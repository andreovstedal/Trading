"""results.md for B5, from the results ``b5.main`` computed. Table cells carry no % sign (the headers say %)."""

from __future__ import annotations

HOLD = "Buy and hold"
A, B = "from 2018-07", "from 2020-11"
RULES = ("50-day average", "100-day average", "150-day average", "200-day average", "250-day average",
         "12-week momentum")
HALF = "200-day average, half-short"
SHORTNAME = {f"{n}-day average": f"{n}-day" for n in (50, 100, 150, 200, 250)} | {"12-week momentum": "Momentum"}
READINGS = ("refund/as paid", "carry/as paid", "refund/pay only", "carry/pay only")
WORDS = "none one two three four five six".split()


def num(x: float | None, digits: int = 1, sign: bool = False) -> str:
    if x is None:
        return "–"
    out = f"{x * 100:{'+' if sign else ''}.{digits}f}"
    if out.lstrip("+-").strip("0.") == "":  # rounds to zero: no sign
        out = out.lstrip("+-")
    return out.replace("-", "−")


def pct(x: float | None, digits: int = 1, sign: bool = False) -> str:
    return "–" if x is None else num(x, digits, sign) + " %"


def ls(rule: str) -> str:
    return f"{rule}, long/short"


def four(v: dict, digits: int = 1) -> str:
    """refund/carry with funding as paid · refund/carry pay only."""
    return (f"{num(v['refund/as paid'], digits)}/{num(v['carry/as paid'], digits)} · "
            f"{num(v['refund/pay only'], digits)}/{num(v['carry/pay only'], digits)}")


def two(v: dict, digits: int = 1) -> str:
    return f"{num(v['refund'], digits)}/{num(v['carry'], digits)}"


def bar_section(out: dict) -> list[str]:
    per, wmed, hol, dsr, bar = out["periods"], out["windows"]["median"], out["holdout"], out["dsr"], out["bar"]
    L = [
        "## The bar",
        "",
        "Net return a year after costs, funding and tax, %: losses *refunded*/*carried forward* with funding *as "
        "paid* · the same with funding *pay only*. The twins and buy and hold pay no funding, so they have two "
        "readings. A long/short rule must beat both its twin and buy and hold in every test and every reading, "
        "and have a DSR of at least 0.95.",
        "",
        "| Book | Jul 2018 | Nov 2020 | 3-yr median | BTC 2010–18 | DSR | Clears |",
        "|---|---|---|---|---|---|---|",
        f"| *{HOLD}* | *{two(per[A][HOLD]['net_cagr'])}* | *{two(per[B][HOLD]['net_cagr'])}* | "
        f"*{two(wmed[HOLD])}* | *{two(hol[HOLD]['net_cagr'], 0)}* | – | – |",
    ]
    for r in RULES:
        L.append(f"| {SHORTNAME[r]}, twin | {two(per[A][r]['net_cagr'])} | {two(per[B][r]['net_cagr'])} | "
                 f"{two(wmed[r])} | {two(hol[r]['net_cagr'], 0)} | {dsr[r]['dsr']:.3f} | – |")
        n = ls(r)
        L.append(f"| {SHORTNAME[r]}, long/short | {four(per[A][n]['net_cagr'])} | {four(per[B][n]['net_cagr'])} | "
                 f"{four(wmed[n])} | {four(hol[n]['net_cagr'], 0)} | {bar[n]['dsr']:.3f} | "
                 f"{'yes' if bar[n]['clears'] else '**no**'} |")
    # how many fail each test in each reading, against the twin and against holding
    counts = {}
    for reading in READINGS:
        c = {"t1_twin": 0, "t1_hold": 0, "t2_twin": 0, "t2_hold": 0, "t3_twin": 0, "t3_hold": 0, "any": 0}
        for r in RULES:
            b = bar[ls(r)][reading]
            c["t1_twin"] += all(x["twin"] for x in b["test1_periods"].values())
            c["t1_hold"] += all(x["hold"] for x in b["test1_periods"].values())
            c["t2_twin"] += b["test2_windows"]["twin"]
            c["t2_hold"] += b["test2_windows"]["hold"]
            c["t3_twin"] += b["test3_holdout"]["twin"]
            c["t3_hold"] += b["test3_holdout"]["hold"]
            c["any"] += b["test1"] or b["test2"] or b["test3"]
        counts[reading] = c
    zero = all(v == 0 for c in counts.values() for v in c.values())
    one_period = sorted({SHORTNAME[r] for r in RULES for reading in READINGS for p, x in
                         bar[ls(r)][reading]["test1_periods"].items() if x["twin"] or x["hold"]})
    srs = [dsr[ls(r)]["sr_annual"] for r in RULES]
    twin_srs = [dsr[r]["sr_annual"] for r in RULES]
    sr0 = dsr[ls(RULES[0])]["sr0_annual"]
    L += [
        "",
        ("No long/short rule beats its twin or buy and hold in any test, in any reading: 0 of 6 pass test 1, 0 of "
         "6 test 2, 0 of 6 test 3, four times over. " if zero else
         f"Tests passed in the refund/as-paid reading: {counts['refund/as paid']}. ")
        + (f"Beating either in a single period: {', '.join(one_period)}. " if one_period else "")
        + f"The DSR misses 0.95 for all 6 (highest {max(bar[ls(r)]['dsr'] for r in RULES):.3f}; the twins' DSRs "
        "are theirs as trials among the same 14): their Sharpe "
        f"ratios are {min(srs):.2f}–{max(srs):.2f} a year, their twins' {min(twin_srs):.2f}–{max(twin_srs):.2f}, "
        f"holding's {dsr[HOLD]['sr_annual']:.2f}, against {sr0:.2f} for the best of 14 skill-less trials. "
        "Going short cost every rule return in every period: from July 2018 the long/short books trail their "
        f"twins by {gap_range(per, A)} points a year after tax (refund, as paid), from November 2020 by "
        f"{gap_range(per, B)}, in the 3-year median by {gap_range_w(wmed)}, and on Bitcoin 2010–18 by "
        f"{gap_range_h(hol)}.",
    ]
    return L


def _gaps(table: dict) -> list[float]:
    return [table[ls(r)]["refund/as paid"] - table[r]["refund"] for r in RULES]


def gap_range(per: dict, key: str) -> str:
    g = _gaps({k: v["net_cagr"] for k, v in per[key].items()})
    return f"{num(-max(g))}–{num(-min(g))}"


def gap_range_w(wmed: dict) -> str:
    g = _gaps(wmed)
    return f"{num(-max(g))}–{num(-min(g))}"


def gap_range_h(hol: dict) -> str:
    g = _gaps({k: v["net_cagr"] for k, v in hol.items()})
    return f"{num(-max(g), 0)}–{num(-min(g), 0)}"


def pre_tax_section(out: dict) -> list[str]:
    per, legs = out["periods"][A], out["short_leg_by_year"]
    L = [
        "## Before tax, from July 2018",
        "",
        "Funding as paid; the twin's numbers in brackets; costs and funding as % of the average book a year. Short "
        "leg = long/short minus its twin, daily log returns, % a year ± one standard error.",
        "",
        "| Book | Return % | Worst fall % | Firi costs | Kraken costs | Transfers | Funding in/out | Liquidations "
        "| Short leg ±SE |",
        "|---|---|---|---|---|---|---|---|---|",
        f"| {HOLD} | {num(per[HOLD]['pre_tax_cagr'])} | {num(per[HOLD]['max_drawdown'], 0)} | "
        f"{num(per[HOLD]['firi_costs_per_year'])} | – | – | – | – | – |",
    ]
    for r in RULES + (HALF,):
        twin = per[HALF.split(",")[0]] if r == HALF else per[r]
        x = per[r if r == HALF else ls(r)]
        leg = legs[r if r == HALF else ls(r)]["all"]
        label = "200-day, half-short" if r == HALF else SHORTNAME[r]
        L.append(f"| {label} | {num(x['pre_tax_cagr']['as paid'])} ({num(twin['pre_tax_cagr'])}) | "
                 f"{num(x['max_drawdown'], 0)} ({num(twin['max_drawdown'], 0)}) | "
                 f"{num(x['firi_costs_per_year'])} ({num(twin['firi_costs_per_year'])}) | "
                 f"{num(x['kraken_costs_per_year'], 2)} | {num(x['transfers_per_year'])} | "
                 f"{num(x['funding_received_per_year'])}/{num(x['funding_paid_per_year'])} | "
                 f"{x['liquidations']} | {num(leg['per_year'], 0, True)}±{num(leg['se'], 0)} |")
    lost = {SHORTNAME[r]: per[ls(r)]["liquidations"] for r in RULES}
    events = sorted({(x["day"], x["coin"]) for r in RULES for x in per[ls(r)]["liquidation_list"]})
    pay_only = [per[ls(r)]["pay_only"]["funding_paid_per_year"] for r in RULES]
    L += [
        "",
        f"{whole(legs)} Funding is a small part: the shorts received "
        f"{rng([per[ls(r)]['funding_received_per_year'] for r in RULES])} and paid "
        f"{rng([per[ls(r)]['funding_paid_per_year'] for r in RULES])} % of the book a year (pay only: paid "
        f"{rng(pay_only)}, received nothing), against "
        f"{rng([per[ls(r)]['transfers_per_year'] for r in RULES])} for moving money and "
        f"{rng([per[ls(r)]['kraken_costs_per_year'] for r in RULES], 2)} for Kraken's fee and spread. The "
        f"long/short books fall further than their twins at worst ({span([per[ls(r)]['max_drawdown'] for r in RULES])}"
        f" %, the twins {span([per[r]['max_drawdown'] for r in RULES])} %): a short loses while the coins rise from a "
        "low. Liquidations: " + ", ".join(f"{k} {v}" for k, v in lost.items()) + "; they came on "
        + ", ".join(f"{c} {d}" for d, c in events) + ", each a rise of more than 95 % from the price the short was "
        "last sized at.",
    ]
    return L


def whole(legs: dict) -> str:
    ts = [legs[ls(r)]["all"]["t"] for r in RULES]
    if max(ts) < 0:
        n2 = sum(t <= -2 for t in ts)
        return (f"Every short leg loses over the whole span, {WORDS[n2]} of them by two standard errors or more "
                f"(t {min_t(legs)} to {max_t(legs)}).")
    return f"The short legs' t over the whole span: {min_t(legs)} to {max_t(legs)}."


def min_t(legs: dict) -> str:
    return f"{min(legs[ls(r)]['all']['t'] for r in RULES):.1f}".replace("-", "−")


def max_t(legs: dict) -> str:
    return f"{max(legs[ls(r)]['all']['t'] for r in RULES):.1f}".replace("-", "−")


def span(xs: list[float], digits: int = 0) -> str:
    """From the smallest magnitude to the largest: "−55 to −68"."""
    a, b = min(xs, key=abs), max(xs, key=abs)
    return f"{num(a, digits)} to {num(b, digits)}"


def rng(xs: list[float], digits: int = 1) -> str:
    lo, hi = min(xs), max(xs)
    return f"{num(lo, digits)}–{num(hi, digits)}" if num(lo, digits) != num(hi, digits) else num(lo, digits)


def legs_section(out: dict) -> list[str]:
    legs, hol = out["short_leg_by_year"], out["holdout_short_leg_by_year"]
    years = [y for y in legs[ls(RULES[0])] if y != "all"]
    hyears = [y for y in hol[ls(RULES[0])] if y != "all"]

    def row(table: dict, key: str, ys: list[str]) -> str:
        return " | ".join("–" if table[key][y]["t"] is None and table[key][y]["per_year"] == 0
                          else f"{num(table[key][y]['per_year'], 0, True)}±{num(table[key][y]['se'], 0)}"
                          for y in ys)

    L = [
        "## The short leg by calendar year",
        "",
        "Long/short (funding as paid) minus its twin, before tax, daily log returns, % a year ± one standard error "
        "(2018 from July). – : the rule was never short that year.",
        "",
        "| Rule | " + " | ".join(years) + " |",
        "|---|" + "---|" * len(years),
    ]
    for r in RULES + (HALF,):
        key = r if r == HALF else ls(r)
        L.append(f"| {'200-day, half' if r == HALF else SHORTNAME[r]} | {row(legs, key, years)} |")
    L += [
        "",
        "Bitcoin alone, 2010–18 (2010 from 19 July, 2018 to June; the short pays 10 % a year):",
        "",
        "| Rule | " + " | ".join(hyears) + " |",
        "|---|" + "---|" * len(hyears),
    ]
    for r in RULES + (HALF,):
        key = r if r == HALF else ls(r)
        L.append(f"| {'200-day, half' if r == HALF else SHORTNAME[r]} | {row(hol, key, hyears)} |")
    cells = [(r, y, legs[ls(r)][y]) for r in RULES for y in years] + [(r, y, hol[ls(r)][y]) for r in RULES
                                                                      for y in hyears]
    up = [f"{SHORTNAME[r]} {y}" for r, y, d in cells if d["t"] is not None and d["t"] >= 2]
    down = [f"{SHORTNAME[r]} {y}" for r, y, d in cells[:len(RULES) * len(years)] if d["t"] is not None
            and d["t"] <= -2]
    hdown = [f"{SHORTNAME[r]} {y}" for r, y, d in cells[len(RULES) * len(years):] if d["t"] is not None
             and d["t"] <= -2]
    L += [
        "",
        f"From July 2018 the short leg {by_count(legs, years)}. {'No' if not up else len(up)} year's gain reaches "
        "two standard errors" + (f" ({', '.join(up)})" if up else "") + f"; {len(down) + len(hdown)} losses do: "
        f"{len(down)} from July 2018 ({', '.join(down) or 'none'}) and {len(hdown)} in the holdout "
        f"({', '.join(hdown) or 'none'}). Over the whole holdout every short leg loses "
        f"({span([hol[ls(r)]['all']['per_year'] for r in RULES])} % a year).",
    ]
    return L


def by_count(legs: dict, years: list[str]) -> str:
    """"won for all 6 rules in 2018, 2022; for 5 of 6 in 2026; ...; and lost for all 6 in 2020, ...", from the
    sign of each rule's short leg each year (a rule never short that year counts as neither)."""
    n = len(RULES)
    won = {y: sum(legs[ls(r)][y]["per_year"] > 0 for r in RULES) for y in years}
    lost = {y: sum(legs[ls(r)][y]["per_year"] < 0 for r in RULES) for y in years}
    parts = []
    for k in range(n, 0, -1):
        ys = [y for y in years if won[y] == k and lost[y] == n - k]
        if ys:
            parts.append(f"{'all 6 rules' if k == n else f'{k} of 6'} in {', '.join(ys)}")
    text = "won for " + "; for ".join(parts) if parts else "never won for every rule in a year"
    odd = [y for y in years if won[y] + lost[y] < n]
    if odd:
        text += "; " + "; ".join(f"won for {won[y]} and lost for {lost[y]} of 6 in {y}" for y in odd)
    none = [y for y in years if won[y] == 0 and lost[y] == n]
    return text + (f"; and lost for all 6 in {', '.join(none)}" if none else "")


def kraken_section(out: dict) -> list[str]:
    k = out["kraken_vs_binance"]
    L = [
        "## Kraken's funding beside Binance's",
        "",
        f"What a 1x short received, % a year, from Kraken's first whole day ({k['first']}) to the end of Binance's "
        f"archive ({k['binance_last']}), {k['days']['binance']} days: Binance's USDⓈ-M rates (every 8 hours) and "
        "Kraken's PF_ perpetuals (hourly), on all days and on the days after a close below the 200-day average.",
        "",
        "| Coin | Binance | Kraken | Binance, below 200-day | Kraken, below 200-day | Days below |",
        "|---|---|---|---|---|---|",
    ]
    for c, v in k["coins"].items():
        b = v["binance"]
        L.append(f"| {c} | {num(b['venue'], 1, True)} | {num(b['kraken'], 1, True)} | "
                 f"{num(b['venue_below_200'], 1, True)} | {num(b['kraken_below_200'], 1, True)} | "
                 f"{b['days_below_200']} |")
    diffs = [v["final_difference"] for v in k["books"].values()]
    gaps = {c: abs(v["binance"]["venue"] - v["binance"]["kraken"]) for c, v in k["coins"].items()}
    close = [c for c, g in gaps.items() if g <= 0.015]
    dec = "; ".join(f"{c} {num(v['okx']['venue'], 1, True)} / {num(v['okx']['kraken'], 1, True)}"
                    for c, v in k["coins"].items())
    L += [
        "",
        f"Binance and Kraken agree within 1.5 points a year for {', '.join(close)}"
        + (f"; not for {', '.join(c for c in gaps if c not in close)}" if len(close) < len(gaps) else "")
        + f". For 1–23 December ({k['days']['okx']} days) B5 used OKX: OKX / Kraken {dec}. With Kraken's rates in "
        "place of B5's from 1 January 2026 (exploratory), each long/short book from July 2018 ends "
        f"{rng([-d for d in diffs], 1)} % lower before tax.",
        "",
        "The same months one by one, as the pre-registration asks: B5's rates (Binance's; OKX's in December 2026) / "
        "Kraken's, % a year, all days.",
        "",
        "| Month | Days | " + " | ".join(k["months"]) + " |",
        "|---|---|" + "---|" * len(k["months"]),
    ]
    coins = list(k["months"])
    for m in k["months"][coins[0]]:
        cells = [f"{num(k['months'][c][m]['b5'], 1, True)} / {num(k['months'][c][m]['kraken'], 1, True)}"
                 for c in coins]
        L.append(f"| {m}{' (OKX)' if m == k['last'][:7] else ''} | {k['months'][coins[0]][m]['days']} | "
                 + " | ".join(cells) + " |")
    return L


def half_section(out: dict) -> list[str]:
    per, wmed, hol, dsr = out["periods"], out["windows"]["median"], out["holdout"], out["dsr"]
    h = dsr[HALF]
    return [
        "## The half-short 200-day line (reported, not a trial)",
        "",
        "Half of a short coin's money is collateral for a 1x short, half stays on Firi as cash. Net % a year after "
        f"tax, as in the bar: from July 2018 {four(per[A][HALF]['net_cagr'])}, from November 2020 "
        f"{four(per[B][HALF]['net_cagr'])}, 3-year median {four(wmed[HALF])}, Bitcoin 2010–18 "
        f"{four(hol[HALF]['net_cagr'], 0)}; Sharpe ratio {h['sr_annual']:.2f} a year, PSR against the 14 trials' "
        f"SR0 {h['dsr']:.3f}. As expected it lies between its twin (the 200-day row above) and the full short, "
        "below the twin in every test.",
    ]


def hindsight_section(out: dict) -> list[str]:
    hs = out["hindsight"]
    labels = list(hs)
    L = [
        "## Bear markets picked with hindsight",
        "",
        "Total return before tax, %, twin → long/short (funding as paid). These windows were chosen after seeing "
        "the prices; they show where shorting pays, not whether it does.",
        "",
        "| Book | " + " | ".join(labels) + " |",
        "|---|" + "---|" * len(labels),
        f"| {HOLD} | " + " | ".join(num(hs[lab]["books"][HOLD]["pre_tax"], 0) for lab in labels) + " |",
    ]
    for r in RULES:
        L.append(f"| {SHORTNAME[r]} | " + " | ".join(
            f"{num(hs[lab]['books'][r]['pre_tax'], 0)} → {num(hs[lab]['books'][ls(r)]['pre_tax'], 0)}"
            for lab in labels) + " |")
    L.append("| 200-day, half-short | " + " | ".join(
        f"{num(hs[lab]['books']['200-day average']['pre_tax'], 0)} → {num(hs[lab]['books'][HALF]['pre_tax'], 0)}"
        for lab in labels) + " |")
    better = {lab: sum(hs[lab]["books"][ls(r)]["pre_tax"] > hs[lab]["books"][r]["pre_tax"] for r in RULES)
              for lab in labels}
    first = hs[labels[0]]["books"]
    lo = min(RULES, key=lambda r: first[ls(r)]["pre_tax"])
    hi = max(RULES, key=lambda r: first[ls(r)]["pre_tax"])
    L += [
        "",
        "Long/short beat its twin in " + ", ".join(f"{better[lab]} of 6 ({lab})" for lab in labels)
        + f". Even here the result swings with the rule: in {labels[0]} the {SHORTNAME[lo]} long/short book made "
        f"{pct(first[ls(lo)]['pre_tax'], 0)} ({first[ls(lo)]['liquidations']} liquidations), the "
        f"{SHORTNAME[hi]} one {pct(first[ls(hi)]['pre_tax'], 0, True)}.",
    ]
    return L


def reproduction_section(out: dict) -> list[str]:
    rep, tc = out.get("reproduction"), out["twin_check"]
    if rep:
        r11, r13 = rep["runs"]["python 3.11 sum"], rep["runs"]["this python's sum"]
        big = r13["largest_relative_above_1e-9"]
        first = (f"B3's own code (`research/b3_crypto/b3.py --offline`, unchanged) on a new cache filled with B3's "
                 f"own requests on 26 December 2026 reproduces its results.json and results.md "
                 f"{'byte for byte' if r11['json_identical'] and r11['md_identical'] else 'NOT byte for byte'} "
                 "when floats are summed as Python 3.11 sums them (and, run once by hand, under Python 3.11.18 "
                 f"itself). Under this repository's Python {rep['python']}, results.md is "
                 f"{'identical' if r13['md_identical'] else 'different'} and {r13['numbers_differing']:,} numbers "
                 f"in results.json differ in their last digits (largest relative difference "
                 f"{big['relative']:.0e}, a near-zero window return), because Python 3.12 made `sum` of floats "
                 "compensated; no verdict changes. So nothing B3 used has been revised since October in a way that "
                 "moves a digit of its results. ")
    else:
        first = "B3's re-run was skipped in this run (`--no-reproduce`). "
    same = all(tc["same_closes_as_b3_request"].values())
    ex, here = tc["python_3_11_sum"], tc["this_python"]
    parts = ", ".join(f"{NAMES.get(k, k)} {v['identical']:,} of {v['compared']:,}" for k, v in ex["by_part"].items())
    return [
        "## Reproduction first",
        "",
        first + f"B5's own download (to 23 December, also made on 26 December) has "
        f"{'the same' if same else 'DIFFERENT'} closes to 7 October as B3's request, and on it the twins give B3's "
        f"results {'exactly' if tc['holds'] else 'NOT exactly'} when summed as Python 3.11 sums: "
        f"{ex['identical']:,} of {ex['compared']:,} numbers identical ({parts}). Summed as Python "
        f"{out['python']} sums, {here['identical']:,} are identical and the rest differ in the last digits "
        f"({worst_words(here['largest_relative_difference'])}). `b5.py` stops "
        "before any short is added unless B3's re-run is byte for byte, every close is the same and every one of "
        "these numbers is identical. " + researchers(tc),
    ]


def worst_words(w: dict) -> str:
    kind = {"windows": "a window's net return", "periods": "a period's", "holdout": "the holdout's",
            "dsr": "a DSR number"}[w["what"].split("/")[0]]
    return f"largest relative difference {w['relative']:.0e}, on {kind} of {num(w['b3'], 4)} %"


NAMES = {"periods": "the two periods", "windows": "the 64 windows", "holdout": "the holdout",
         "dsr": "the DSR of B3's 8 rules"}


def researchers(tc: dict) -> str:
    r = tc.get("researchers_download")
    if not isinstance(r, dict):
        return "The researchers' download of 24 December was not available to compare."
    bad = {c: v for c, v in r["coins"].items() if v["differing"] or v["missing"]}
    days = sum(v["days"] for v in r["coins"].values())
    if not bad:
        return (f"The researchers' download of 24 December matches the new one on every open, high, low and close "
                f"to 23 December ({days:,} coin-days).")
    return f"The researchers' download of 24 December differs from the new one: {bad}."


def nok_section(out: dict) -> list[str]:
    nok = out["nok_run"]
    per, wmed = nok["periods"], nok["windows_median"]
    npass = {rd: sum(v[rd]["test1"] and v[rd]["test2"] for v in nok["tests_1_and_2"].values()) for rd in READINGS}
    L = [
        "## The NOK run (reported beside the bar, not part of it)",
        "",
        "As pre-registered, the same run in NOK: the coins' closes × USD/NOK, the shorts' collateral in USD valued at "
        "the day's rate, the tax in NOK. Tests 1 and 2 only, as in B3's NOK run: no holdout and no DSR. Net % a year "
        "after tax, readings as in the bar.",
        "",
        "| Book | Jul 2018 | Nov 2020 | 3-yr median |",
        "|---|---|---|---|",
        f"| *{HOLD}* | *{two(per[A][HOLD])}* | *{two(per[B][HOLD])}* | *{two(wmed[HOLD])}* |",
    ]
    for r in RULES:
        L.append(f"| {SHORTNAME[r]}, twin | {two(per[A][r])} | {two(per[B][r])} | {two(wmed[r])} |")
        L.append(f"| {SHORTNAME[r]}, long/short | {four(per[A][ls(r)])} | {four(per[B][ls(r)])} | "
                 f"{four(wmed[ls(r)])} |")
    L += [
        "",
        "Tests 1–2 pass for " + ("none of the 6 rules in any reading" if not any(npass.values())
                                 else f"{', '.join(str(v) for v in npass.values())} of 6 rules in the four readings")
        + ".",
    ]
    return L


def exploratory_section(out: dict) -> list[str]:
    pc = out["exploratory_per_coin_collateral"]
    passed = sum(len(v) for v in pc["readings_passed"].values())
    return [
        "## Exploratory (not pre-registered)",
        "",
        f"- **Each short's collateral banded on its own**, like a coin, instead of all collateral as one part: "
        f"{sum(pc['clears'].values())} of 6 clear, and {passed} of the 24 rule-readings pass tests 1–3; DSR "
        f"{min(v for k, v in pc['dsr'].items() if 'long/short' in k):.3f}–"
        f"{max(v for k, v in pc['dsr'].items() if 'long/short' in k):.3f}.",
        "- **Kraken's funding in place of Binance's** for 2026: see above.",
        no_transfer_line(out),
        *choices_lines(out),
    ]


ALTERNATIVES = {"tax from the collateral first": "**A tax bill larger than Firi's cash paid from the short parts "
                "first**, as B3 pays it from cash first, instead of pro rata from the coins and the short parts",
                "Monday purchase capped at target": "**A coin turning long on a Monday buying at most its target**, "
                "as B3's twin caps a purchase at its cash, instead of with all of its money"}


def choices_lines(out: dict) -> list[str]:
    """Two of the analyst's choices against their alternatives: how far each moves the long/short books (test 1)."""
    alt, per = out["exploratory_choices"], out["periods"]
    gap = min(per[k][r]["net_cagr"]["refund"] - per[k][ls(r)]["net_cagr"]["refund/as paid"] for r in RULES
              for k in (A, B))
    lines = []
    for key, words in ALTERNATIVES.items():
        d = {(r, k): alt[r][k][key] - alt[r][k]["B5"] for r in RULES for k in (A, B)}
        x = alt["200-day average"]
        lines.append(
            f"- {words} (refund, as paid): the long/short books' net return a year moves by "
            f"{num(min(d.values()), 1, True)} to {num(max(d.values()), 1, True)} points from July 2018 and November "
            f"2020; the 200-day's from {num(x[A]['B5'], 1)} to {num(x[A][key], 1)} % (July 2018) and from "
            f"{num(x[B]['B5'], 1)} to {num(x[B][key], 1)} % (November 2020). The smallest gap between a long/short "
            f"book and its twin in test 1 is {num(gap, 1)} points.")
    return lines


def no_transfer_line(out: dict) -> str:
    nt = out.get("exploratory_no_transfer_cost")
    if not nt:
        return ""
    beats = {t: sum(v["beats_twin"][t] for v in nt.values()) for t in ("test1", "test2", "test3")}
    ex = nt[ls("200-day average")]
    return (f"- **No cost for moving money** (0 instead of 0.5 % each way; refund, as paid): the long/short books "
            f"beat their twins in test 1 for {beats['test1']}, test 2 for {beats['test2']} and test 3 for "
            f"{beats['test3']} of 6; the 200-day from July 2018 {num(ex['periods'][A])} %, 3-year median "
            f"{num(ex['windows_median'])} %." + (" The 0.5 % decides nothing." if not any(beats.values()) else ""))


def money(x: float) -> str:
    return f"{x / 1000:,.0f}k" if x >= 10_000 else f"{x:,.0f}"


def round_trips(out: dict, side: str = "short") -> float:
    """What the rebalance on the first of the month took straight back from a coin that had just turned (``checks``),
    summed over the six rules from July 2018, funding as paid."""
    books = out["checks"]["from 2018-07"]["books"]
    return sum(t["round_trips"][side] for k, t in books.items() if k.endswith("/as paid"))


def checks_words(out: dict) -> str:
    c, h = out["checks"]["from 2018-07"]["summary"], out["checks"]["holdout"]["summary"]
    ok = c["ok"] and h["ok"]
    return (
        "`checks.py`, in every run, traces the six long/short books from July 2018 in both funding readings: the "
        f"funding booked on each of their {c['funding_days']:,} short coin-days equals the raw events recomputed "
        f"(largest difference {c['funding_max_error_of_size']:.0e} of the short's size); all {c['liquidations']} "
        "liquidations are at 1.95 times the close at which the short was last sized, on a day whose high reached "
        f"it, and {c['missed_liquidations']} days had a high at that level without one; after the "
        f"{c['month_shorts']:,} month decisions with a short, {c['outside_band']} were more than 20 % from their "
        f"collateral; {c['side_errors']} coins were long and short at once; the transfer cost is 0.5 % of all "
        f"money moved (to {c['transfer_max_relative_error']:.0e}); and each coin's first close bought it to at "
        f"least {c['first_close_held_vs_target_min'] * 100:.0f} % of its target (after its costs). The holdout's "
        f"books pass the same checks, its 10 % carry included ({h['funding_days']:,} short days)."
        + ("" if ok else " **A CHECK FAILED; see results.json, checks.**"))


def after_check_section(out: dict) -> list[str]:
    """What the check of 26 December 2026 changed (``checks.effects``: the book as first run, each fix alone, both)."""
    eff = out["after_the_check"]
    tc = out["twin_check"]["python_3_11_sum"]
    long_before = sum(eff[r][A]["before the check"]["round_trips"]["long"] for r in RULES)
    rows = []
    rd = "refund/as paid"
    for r in RULES:
        e = eff[r]
        a, b = e[A], e[B]
        rows.append(f"| {SHORTNAME[r]} | {num(a['before the check']['net_cagr'][rd], 2)} → "
                    f"{num(a['after the check']['net_cagr'][rd], 2)} | "
                    f"{num(a['first close fixed only']['net_cagr'][rd] - a['before the check']['net_cagr'][rd], 2, True)}"
                    f" | {num(a['month fixed only']['net_cagr'][rd] - a['before the check']['net_cagr'][rd], 2, True)} | "
                    f"{num(b['before the check']['net_cagr'][rd], 2)} → {num(b['after the check']['net_cagr'][rd], 2)} |")
    changes = [abs(eff[r][k]["after the check"]["net_cagr"][x] - eff[r][k]["before the check"]["net_cagr"][x])
               for r in RULES for k in (A, B) for x in READINGS]
    wins = out["after_the_check_windows_median"]
    wchanges = [abs(v["after the check"][x] - v["before the check"][x]) for v in wins.values() for x in READINGS]
    hchanges = [abs(v["after the check"][x] / v["before the check"][x] - 1)
                for v in out["after_the_check_holdout"].values() for x in READINGS]
    nk = out["after_the_check_nok"]
    nchanges = [abs(v["after the check"][x] - v["before the check"][x]) for t in nk["periods"].values()
                for v in t.values() for x in READINGS]
    nwin = [abs(v["after the check"][x] - v["before the check"][x]) for v in nk["windows_median"].values()
            for x in READINGS]
    nworst = max(nk["windows_median"], key=lambda n: abs(nk["windows_median"][n]["after the check"]["refund/as paid"]
                                                          - nk["windows_median"][n]["before the check"]["refund/as paid"]))
    nw = nk["windows_median"][nworst]
    return [
        "## After the check",
        "",
        "Two independent checks of the first run (a re-implementation of the 200-day rule from the pre-registration, "
        "and an audit of the code against it) reported problems on 26 December 2026. Each was verified before "
        "anything changed. What changed:",
        "",
        "- **A coin's first close was not held.** The pre-registration says a coin without enough history is held, "
        "but the long/short books bought SOL at its first decision (13 April 2020) from Firi's cash alone, which a "
        "long/short book does not have: all six held no SOL until 1 May while their twins held it. It is now bought "
        "to its target from the short parts (*Formulas and choices*).",
        "- **On the first of the month a coin turning long was bought with all of its money, and the rebalance sold "
        f"what was above its target straight back**: {money(long_before)} USD of coins bought and sold again in the "
        "same decision over the six rules from July 2018 (as paid), each paying Firi's fee and spread twice. It is "
        "now bought to its target by the rebalance, as in B3's twin. The same happens on Kraken to a short opened "
        f"on the first of the month ({money(round_trips(out))} USD, about 1.1 % of it lost to costs); that is left "
        "as it was and disclosed.",
        "- **The reproduction is now a gate.** The run stops before any short is added unless B3's re-run is byte "
        "for byte, every close is the same and every number compared is identical as Python 3.11 sums; the "
        f"comparison now covers {tc['compared']:,} numbers (the periods, all 64 windows, the holdout and the DSR) "
        f"instead of 86, and {tc['identical']:,} are identical.",
        "- **The NOK run** was labelled exploratory; the pre-registration lists it beside the bar. It has its own "
        "section, with tests 1–2 only, as in B3.",
        "- **Wording:** the short leg split 3–3 in 2019 (it said lost); the README sentence had not been written yet "
        "(it said written; it has been since); the evidence that Yahoo had revised nothing is B3's byte-for-byte re-run, not two "
        "downloads made the same day; Binance's SOL rates came every 2 or 4 hours in November 2022, not always "
        "every 8; the first hindsight window runs from December 2017; the 12 losses at two standard errors are 8 "
        "from July 2018 and 4 in the holdout.",
        "- **Added:** Kraken's funding beside B5's month by month, as the pre-registration asks; the hand checks of "
        "funding, resets and liquidations are now `checks.py`, run every time over every day.",
        "",
        "Net return a year after tax (refund, funding as paid), %: the book as first run → now, and what each fix "
        "moved on its own.",
        "",
        "| Rule | Jul 2018 | first-close fix alone | first-of-month fix alone | Nov 2020 |",
        "|---|---|---|---|---|",
        *rows,
        "",
        f"In the four readings the six rules' numbers moved by at most {num(max(changes), 2)} points a year in the "
        f"two periods and {num(max(wchanges), 2)} in the 3-year medians; in the holdout "
        + ("not at all" if max(hchanges) == 0 else f"by at most {max(hchanges):.0e} of themselves")
        + f". The NOK run moved more: its periods by at most {num(max(nchanges), 2)} points, its 3-year medians by "
        f"up to {num(max(nwin), 2)} ({SHORTNAME[nworst.split(',')[0]]}, refund/as paid: "
        f"{num(nw['before the check']['refund/as paid'], 2)} → {num(nw['after the check']['refund/as paid'], 2)} %). "
        "In NOK the rules decide on NOK closes, so the coins turn on other days than in USD. In the 200-day book "
        "from June 2020 the fixes had left the two books 0.05 % apart by late November 2021, enough to decide "
        "whether ETH was more than 20 % from its target on 1 December 2021; the books then held different "
        "collateral through 2022 (traced by hand). The 20 % band makes every book path-dependent, so its last "
        "digits mean less than they seem. The verdict is the same: "
        "every rule fails every test in every reading, and its DSR is below 0.95. Not changed, because they are "
        "choices and not errors, disclosed under *Formulas and choices*: a coin turning long on a Monday buys with "
        "all of its money, and a tax bill larger than Firi's cash is paid pro rata from the coins and the short "
        "parts. The re-implementation made the other choice for both; how far each moves the books is now under "
        "*Exploratory*, and neither comes near a verdict.",
    ]


def funding_words(out: dict) -> str:
    """Binance's archive to 30 November 2026, every 8 hours, with the coins whose events came closer together."""
    quick = []
    for key, v in out["data"].items():
        q = v.get("binance_events_within_8_hours") if key.startswith("funding ") and isinstance(v, dict) else None
        if q and q["events"]:
            hours = " or ".join(f"{h:g}" for h in q["hours"])
            quick.append(f"{key.split()[1]}'s every {hours} hours {span_words(q['first'], q['last'])}, "
                         f"{q['events']} events, the lowest "
                         f"{num(v['binance_lowest_rate'], 0)} % each")
    return ("Binance's archive to 30 November 2026, every 8 hours" + (f" ({'; '.join(quick)})" if quick else ""))


def span_words(first: str, last: str) -> str:
    """"from 9 to 18 November 2022", or with both months or years where they differ."""
    a, b = day_words(first), day_words(last)
    if first[:7] == last[:7]:
        return f"from {a.split()[0]} to {b}"
    if first[:4] == last[:4]:
        return f"from {a.rsplit(' ', 1)[0]} to {b}"
    return f"from {a} to {b}"


def day_words(iso: str) -> str:
    y, m, d = iso[:10].split("-")
    months = "January February March April May June July August September October November December".split()
    return f"{int(d)} {months[int(m) - 1]} {y}"


def markdown(out: dict) -> str:
    dec = out["decision"]
    if dec["cleared"]:
        verdict = (f"**{', '.join(dec['cleared'])} clear{'s' if len(dec['cleared']) == 1 else ''} the bar; "
                   f"{dec['paper_short_book']} has the highest median 3-year net return and becomes a paper short "
                   "book on the Krypto page, as pre-registered.**")
    else:
        verdict = ("**No rule clears the bar. As pre-registered, the trend book stays long/cash, no other short "
                   "rule is tried on data up to 23 December 2026, and the hold book is unchanged; the README's Krypto "
                   "section says so in one sentence.** The pre-registration expected this (about 75 % sure). These results "
                   "were revised after an independent check on 26 December; see *After the check*.")
    L = [
        "# B5: shorts in crypto bear markets",
        "",
        "As pre-registered (`research/PREREGISTRATION.md`, B5, committed in c12578d on 26 December 2026), run by "
        "`b5.py` on B3's `data.py`, `engine.py` and `stats.py`: B3's book (31.25 % BTC and ETH, 12.5 % XRP, ADA "
        "and SOL), Monday checks, monthly rebalancing with the 20 % band. Where B3's rule holds cash, its long/short "
        "version sells on Firi (B3's costs), moves the money to USD collateral on Kraken (0.5 %) and opens a 1x "
        "short perpetual at the same close (0.05 % fee + 0.02 % half-spread each way); a short more than 20 % from "
        "its collateral is reset on the first of the month; a day's high at 1.95 times the sizing price liquidates "
        "it, collateral lost. Funding as each event was stamped: " + funding_words(out) + ", OKX's every 8 hours "
        "for 1–23 December, 0 before a coin's first rate. 22 % tax on each year's net realised gain, everything "
        "closed at the end. Yahoo daily USD closes and highs to 23 December 2026; Bitcoin 2010–18 from Coin "
        "Metrics, closes only, the short paying 10 % a year.",
        "",
        verdict,
        "",
        *reproduction_section(out),
        "",
        *bar_section(out),
        "",
        *pre_tax_section(out),
        "",
        *legs_section(out),
        "",
        *half_section(out),
        "",
        *kraken_section(out),
        "",
        *nok_section(out),
        "",
        *hindsight_section(out),
        "",
        "## Formulas and choices",
        "",
        "- Net return a year = (V_end/100000)^(365.25/days)−1, V_end after closing everything and the last tax. "
        f"Test 2: the {out['windows']['count']} windows starting each month from July 2018 to December 2023, "
        f"median against median (about {out['windows']['independent']:.1f} independent spans).",
        "- DSR as in B3 with N = 14: B3's 8 rules re-run to 23 December and the 6 long/short rules, daily returns "
        f"from July 2018 after costs and funding as paid, before tax (T = {out['dsr'][ls(RULES[0])]['T']}).",
        "- Chosen by the analyst, not in the pre-registration:",
        "  - on a Monday a coin's money moves with it when it turns (B3's twin buys a returning coin to its target "
        "from the cash pool; the alternative is under Exploratory); on the first of the month a coin turning long is bought to its target by the "
        "rebalance, as in the twin, while a coin turning short sends all its money to Kraken and the band may bring "
        f"part of it straight back ({money(round_trips(out))} USD over the six rules from July 2018, as paid, about "
        "1.1 % of it lost to costs); the short's size after its costs equals its collateral, sized at the close;",
        "  - a coin's first close (SOL's, at the decision of 13 April 2020) is bought to its target from Firi's cash "
        "and, for what that lacks, from the short parts pro rata, paying their costs and the transfer: the twin buys "
        "it from the cash of the coins it does not hold, which here is the shorts' collateral;",
        "  - the collateral is one part in the monthly rebalance, as the twin's cash is; money into or out of it is "
        "shared among the shorts by how far each is from its weight, and a short grows or shrinks with its "
        "collateral; a liquidated short stays closed until money comes in or the coin turns long "
        "(the alternative is under Exploratory);",
        "  - funding by UTC day on the size at the close before (a short opened at a close is paid that night's "
        "00:00 rate); none on the day of a liquidation;",
        "  - the collateral's tax cost is what left Firi, the transfer cost included, so the 0.5 % is realised when "
        "the money comes back or is lost; Kraken's fees are realised when paid; a tax bill larger than Firi's cash "
        "is paid pro rata from the coins and the short parts (the alternative is under Exploratory);",
        "  - the windows' dates: 1 December 2017 to 31 December 2018, 1 November 2021 to 30 November 2022, 1 "
        "October 2025 and 6 October 2026 to 23 December 2026.",
        "- Checks: buy and hold run through the long/short engine is B3's engine to the bit; in every long/short "
        "run the realised gains add up to the change in value (largest gap "
        f"{out['engine_checks']['gains_vs_value_change_max_relative']:.0e} of the book), so nothing escapes the "
        "tax. " + checks_words(out),
        "",
        "## Limits",
        "",
        "- None of the data is unseen (the pre-registration says so); the holdout was looked at while B5 was "
        "written. Only a paper book after 23 December 2026 could test anything new.",
        "- Survivorship cuts the other way here: the five coins are 2026's survivors, and a coin that died would "
        "have paid a short. The size of that is unknown.",
        "- Funding is Binance's for a Kraken route; there is none before 2020 (0 then), so the 2018–19 shorts "
        "neither paid nor received any. Daily data: a liquidation inside a day is caught by the day's high, but "
        "funding uses the close before; no market impact; spreads fixed; the bar is in USD (the NOK run is beside "
        "it).",
        "",
        *exploratory_section(out),
        "",
        *after_check_section(out),
        "",
        "## How to re-run",
        "",
        "From `/home/user/Trading`: `.venv/bin/python research/b5_shorts/b5.py --offline` (about 2 minutes, a "
        "minute of it re-running B3; `--no-reproduce` skips that), or `research/b5_shorts/reproduce.py --offline` "
        "for step 1 alone. The cache defaults to `~/.cache/nordic-signals/b5/` (`--cache DIR`): `b3/` holds B3's "
        "own requests, `b5/` the download to 23 December, `funding/` the funding files, unpacked from `data/` (the "
        "researchers' download of 24 December 2026, see `data/README.md`). Without `--offline`, missing price "
        "files are fetched (13 Yahoo requests 3 s apart and Coin Metrics' btc.csv); Yahoo may have revised "
        "history since, which the reproduction step would catch for B3's part.",
    ]
    return "\n".join(L) + "\n"
