"""Domain registry: 10 quantitative aptitude domains.

Each domain defines its own word-problem template, exact rational answer,
three distinct solver computations (algebraic, exact-rational, constraint)
and a clean parameter space whose answers are exact terminating decimals.
"""

from __future__ import annotations

import re
from fractions import Fraction
from typing import Dict, List, Sequence, Tuple

MAX_DECIMALS = 4
SCALE = 10 ** MAX_DECIMALS


def is_clean(value: Fraction) -> bool:
    return (value * SCALE).denominator == 1


def format_exact(value: Fraction) -> str:
    """Format an exact terminating rational without floating-point noise."""
    scaled = value * SCALE
    if scaled.denominator != 1:
        raise ValueError(f"Value {value} is not a terminating decimal (<= {MAX_DECIMALS} dp)")
    from decimal import Decimal

    text = f"{Decimal(scaled.numerator) / Decimal(SCALE):.{MAX_DECIMALS}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


class Domain:
    """Base contract every question domain implements."""

    key: str
    label: str
    difficulty: str
    unit: str
    pattern: re.Pattern
    parse_keys: Tuple[str, ...]
    equation: str

    def _build_params(self) -> List[Tuple]:
        raise NotImplementedError

    def answer(self, v: Dict[str, int]) -> Fraction:
        raise NotImplementedError

    def text(self, v: Dict[str, int]) -> str:
        raise NotImplementedError

    def derivation(self, v: Dict[str, int], answer: Fraction) -> str:
        raise NotImplementedError

    def algebraic(self, v: Dict[str, int]) -> float:
        """Agent A: closed-form floating-point formula."""
        raise NotImplementedError

    def exact(self, v: Dict[str, int]) -> Tuple[Fraction, str]:
        """Agent B: exact rational computation with reasoning."""
        raise NotImplementedError

    def residual(self, v: Dict[str, int], candidate: Fraction) -> Fraction:
        """Agent C: zero residual iff candidate satisfies the problem."""
        raise NotImplementedError

    def _cached_params(self) -> List[Tuple]:
        cached = getattr(self, "_params", None)
        if cached is None:
            cached = [
                p for p in self._build_params()
                if is_clean(self.answer(self.values_from_params(p)))
                and self.answer(self.values_from_params(p)) > 0
            ]
            self._params = cached
        return cached

    @property
    def params(self) -> List[Tuple]:
        return self._cached_params()

    def values_from_params(self, params: Tuple) -> Dict[str, int]:
        return dict(zip(self.parse_keys, params))

    def meta(self, params: Tuple) -> Dict[str, int]:
        return dict(zip(self.parse_keys, params))


class TimeSpeedDistance(Domain):
    key = "tsd"
    label = "Time, Speed & Distance"
    difficulty = "Easy"
    unit = "hours"
    equation = "(v1 + v2) * t = d"
    parse_keys = ("d", "v1", "v2")
    pattern = re.compile(
        r"^Two trains are (\d+) km apart and move towards each other\. "
        r"Train A travels at (\d+) km/h, Train B at (\d+) km/h\. "
        r"How long until they meet\?$"
    )

    def _build_params(self):
        return [
            ((v1 + v2) * t, v1, v2)
            for v1 in (20, 30, 40, 50, 60, 70, 80)
            for v2 in (20, 30, 40, 50, 60, 70, 80)
            for t in (1, 2, 3, 4, 5, 6)
        ]

    def answer(self, v):
        return Fraction(v["d"], v["v1"] + v["v2"])

    def text(self, v):
        return (
            f"Two trains are {v['d']} km apart and move towards each other. "
            f"Train A travels at {v['v1']} km/h, Train B at {v['v2']} km/h. "
            "How long until they meet?"
        )

    def derivation(self, v, answer):
        return (
            f"Relative speed = {v['v1']} + {v['v2']} = {v['v1'] + v['v2']} km/h. "
            f"Time = {v['d']} / {v['v1'] + v['v2']} = {format_exact(answer)} hours."
        )

    def algebraic(self, v):
        return v["d"] / (v["v1"] + v["v2"])

    def exact(self, v):
        rate = Fraction(v["v1"] + v["v2"], 1)
        t = Fraction(v["d"], 1) / rate
        return t, f"Relative closing rate = {rate} km/h; exact time = {v['d']}/{rate} = {t} h"

    def residual(self, v, candidate):
        return (v["v1"] + v["v2"]) * candidate - v["d"]


class WorkTime(Domain):
    key = "work"
    label = "Work & Time"
    difficulty = "Medium"
    unit = "hours"
    equation = "t/a + t/b = 1"
    parse_keys = ("a", "b")
    pattern = re.compile(
        r"^Worker A completes a job in (\d+) hours and worker B in (\d+) hours\. "
        r"How long to finish it together\?$"
    )

    def _build_params(self):
        return [
            (a, b)
            for a in (4, 6, 8, 10, 12, 15, 16, 18, 20, 24)
            for b in (6, 8, 10, 12, 15, 18, 20, 24, 30)
        ]

    def answer(self, v):
        return 1 / (Fraction(1, v["a"]) + Fraction(1, v["b"]))

    def text(self, v):
        return (
            f"Worker A completes a job in {v['a']} hours and worker B in {v['b']} hours. "
            "How long to finish it together?"
        )

    def derivation(self, v, answer):
        combined = Fraction(1, v["a"]) + Fraction(1, v["b"])
        return (
            f"A = 1/{v['a']}, B = 1/{v['b']}. Combined rate = {combined} job/h. "
            f"Time = 1 / combined rate = {format_exact(answer)} hours."
        )

    def algebraic(self, v):
        return 1.0 / (1.0 / v["a"] + 1.0 / v["b"])

    def exact(self, v):
        combined = Fraction(1, v["a"]) + Fraction(1, v["b"])
        return Fraction(1, 1) / combined, (
            f"Per-hour rates {Fraction(1, v['a'])} + {Fraction(1, v['b'])} "
            f"= {combined} job/h; exact time = {1 / combined} h"
        )

    def residual(self, v, candidate):
        return candidate / v["a"] + candidate / v["b"] - 1


class PipesCisterns(Domain):
    key = "pipes"
    label = "Pipes & Cisterns"
    difficulty = "Medium"
    unit = "hours"
    equation = "t/fa - t/eb = 1"
    parse_keys = ("fa", "eb")
    pattern = re.compile(
        r"^Pipe A fills a tank in (\d+) hours, Pipe B empties it in (\d+) hours\. "
        r"If both are opened together, how long to fill the tank\?$"
    )

    def _build_params(self):
        return [
            (fa, eb)
            for fa in (4, 6, 8, 10, 12, 15, 18, 20)
            for eb in (12, 15, 18, 20, 24, 30, 36, 40, 45, 60)
            if eb > fa
        ]

    def answer(self, v):
        return 1 / (Fraction(1, v["fa"]) - Fraction(1, v["eb"]))

    def text(self, v):
        return (
            f"Pipe A fills a tank in {v['fa']} hours, Pipe B empties it in {v['eb']} hours. "
            "If both are opened together, how long to fill the tank?"
        )

    def derivation(self, v, answer):
        net = Fraction(1, v["fa"]) - Fraction(1, v["eb"])
        return (
            f"A = 1/{v['fa']}, B = -1/{v['eb']}. Net rate = {net} tank/h. "
            f"Time = 1 / net rate = {format_exact(answer)} hours."
        )

    def algebraic(self, v):
        return 1.0 / (1.0 / v["fa"] - 1.0 / v["eb"])

    def exact(self, v):
        net = Fraction(1, v["fa"]) - Fraction(1, v["eb"])
        return Fraction(1, 1) / net, (
            f"Net per-hour rate {Fraction(1, v['fa'])} - {Fraction(1, v['eb'])} "
            f"= {net} tank/h; exact time = {1 / net} h"
        )

    def residual(self, v, candidate):
        return candidate / v["fa"] - candidate / v["eb"] - 1


class PercentageDiscount(Domain):
    key = "percentage"
    label = "Percentage & Discount"
    difficulty = "Easy"
    unit = "₹"
    equation = "marked price - discount = selling price"
    parse_keys = ("m", "d")
    pattern = re.compile(
        r"^An item is marked at ₹(\d+) and sold with a discount of (\d+)%\. "
        r"What is the selling price \(in ₹\)\?$"
    )

    def _build_params(self):
        return [
            (m, d)
            for m in (200, 300, 400, 500, 600, 800, 1000, 1200, 1500, 2000, 2500)
            for d in (5, 10, 15, 20, 25, 30, 40, 50)
        ]

    def answer(self, v):
        return Fraction(v["m"] * (100 - v["d"]), 100)

    def text(self, v):
        return (
            f"An item is marked at ₹{v['m']} and sold with a discount of {v['d']}%. "
            "What is the selling price (in ₹)?"
        )

    def derivation(self, v, answer):
        discount = Fraction(v["m"] * v["d"], 100)
        return (
            f"Discount = {v['d']}% of ₹{v['m']} = ₹{format_exact(discount)}. "
            f"Selling price = {v['m']} - {format_exact(discount)} = ₹{format_exact(answer)}."
        )

    def algebraic(self, v):
        return v["m"] * (100 - v["d"]) / 100.0

    def exact(self, v):
        discount = Fraction(v["m"] * v["d"], 100)
        selling = Fraction(v["m"], 1) - discount
        return selling, f"Discount = {discount}; exact selling price = {v['m']} - {discount} = {selling}"

    def residual(self, v, candidate):
        discount = Fraction(v["m"] * v["d"], 100)
        return candidate - (Fraction(v["m"], 1) - discount)


class ProfitLoss(Domain):
    key = "profit_loss"
    label = "Profit & Loss"
    difficulty = "Easy"
    unit = "₹"
    equation = "(SP - CP) / CP * 100 = profit %"
    parse_keys = ("cp", "p")
    pattern = re.compile(
        r"^A trader buys an article for ₹(\d+) and sells it at a profit of (\d+)%\. "
        r"What is the selling price \(in ₹\)\?$"
    )

    def _build_params(self):
        return [
            (cp, p)
            for cp in (120, 150, 200, 250, 300, 400, 500, 600, 800, 1000)
            for p in (5, 10, 12, 15, 20, 25, 30, 40)
        ]

    def answer(self, v):
        return Fraction(v["cp"] * (100 + v["p"]), 100)

    def text(self, v):
        return (
            f"A trader buys an article for ₹{v['cp']} and sells it at a profit of {v['p']}%. "
            "What is the selling price (in ₹)?"
        )

    def derivation(self, v, answer):
        profit = Fraction(v["cp"] * v["p"], 100)
        return (
            f"Profit = {v['p']}% of ₹{v['cp']} = ₹{format_exact(profit)}. "
            f"Selling price = {v['cp']} + {format_exact(profit)} = ₹{format_exact(answer)}."
        )

    def algebraic(self, v):
        return v["cp"] * (100 + v["p"]) / 100.0

    def exact(self, v):
        profit = Fraction(v["cp"] * v["p"], 100)
        return Fraction(v["cp"], 1) + profit, (
            f"Profit = {profit}; exact selling price = {v['cp']} + {profit} = {v['cp'] + profit}"
        )

    def residual(self, v, candidate):
        return (candidate - v["cp"]) * 100 - v["cp"] * v["p"]


class SimpleInterest(Domain):
    key = "simple_interest"
    label = "Simple Interest"
    difficulty = "Easy"
    unit = "₹"
    equation = "interest * 100 = P * R * T"
    parse_keys = ("p", "r", "t")
    pattern = re.compile(
        r"^A sum of ₹(\d+) is invested at (\d+)% simple interest per annum for (\d+) years\. "
        r"How much interest \(in ₹\) is earned\?$"
    )

    def _build_params(self):
        return [
            (p, r, t)
            for p in (500, 1000, 1500, 2000, 2500, 3000, 4000, 5000)
            for r in (4, 5, 6, 8, 10, 12, 15)
            for t in (1, 2, 3, 4, 5)
        ]

    def answer(self, v):
        return Fraction(v["p"] * v["r"] * v["t"], 100)

    def text(self, v):
        return (
            f"A sum of ₹{v['p']} is invested at {v['r']}% simple interest per annum "
            f"for {v['t']} years. How much interest (in ₹) is earned?"
        )

    def derivation(self, v, answer):
        yearly = Fraction(v["p"] * v["r"], 100)
        return (
            f"Yearly interest = {v['r']}% of ₹{v['p']} = ₹{format_exact(yearly)}. "
            f"Over {v['t']} years: {format_exact(yearly)} × {v['t']} = ₹{format_exact(answer)}."
        )

    def algebraic(self, v):
        return v["p"] * v["r"] * v["t"] / 100.0

    def exact(self, v):
        yearly = Fraction(v["p"] * v["r"], 100)
        total = yearly * v["t"]
        return total, f"Yearly exact interest = {yearly}; over {v['t']} years = {total}"

    def residual(self, v, candidate):
        return candidate * 100 - v["p"] * v["r"] * v["t"]


class Averages(Domain):
    key = "average"
    label = "Averages"
    difficulty = "Medium"
    unit = ""
    equation = "new average * n = old total - replaced + new"
    parse_keys = ("n", "avg", "old", "new")
    pattern = re.compile(
        r"^The average of (\d+) observations is (\d+)\. "
        r"If one observation (\d+) is replaced by (\d+), what is the new average\?$"
    )

    def _build_params(self):
        params = []
        for n in (4, 5, 8, 10):
            for avg in (20, 25, 30, 40, 50, 60):
                for old in (avg - 10, avg - 5, avg, avg + 5):
                    for k in (-3, -2, -1, 1, 2, 3):
                        new = old + k * n
                        if new > 0:
                            params.append((n, avg, old, new))
        return params

    def answer(self, v):
        return Fraction(v["avg"] * v["n"] - v["old"] + v["new"], v["n"])

    def text(self, v):
        return (
            f"The average of {v['n']} observations is {v['avg']}. "
            f"If one observation {v['old']} is replaced by {v['new']}, "
            "what is the new average?"
        )

    def derivation(self, v, answer):
        total = v["avg"] * v["n"]
        adjusted = total - v["old"] + v["new"]
        return (
            f"Original total = {v['avg']} × {v['n']} = {total}. "
            f"New total = {total} - {v['old']} + {v['new']} = {adjusted}. "
            f"New average = {adjusted} / {v['n']} = {format_exact(answer)}."
        )

    def algebraic(self, v):
        return (v["avg"] * v["n"] - v["old"] + v["new"]) / v["n"]

    def exact(self, v):
        total = v["avg"] * v["n"]
        adjusted = total - v["old"] + v["new"]
        return Fraction(adjusted, v["n"]), (
            f"Exact total after replacement = {total} - {v['old']} + {v['new']} = {adjusted}; "
            f"new average = {adjusted}/{v['n']} = {Fraction(adjusted, v['n'])}"
        )

    def residual(self, v, candidate):
        return candidate * v["n"] - (v["avg"] * v["n"] - v["old"] + v["new"])


class RatioProportion(Domain):
    key = "ratio"
    label = "Ratio & Proportion"
    difficulty = "Easy"
    unit = "years"
    equation = "A / p = total / (p + q)"
    parse_keys = ("p", "q", "s")
    pattern = re.compile(
        r"^The ages of A and B are in the ratio (\d+):(\d+) and their total age is (\d+) years\. "
        r"What is A's age \(in years\)\?$"
    )

    def _build_params(self):
        return [
            (p, q, s)
            for p in range(1, 7)
            for q in range(1, 7)
            for s in (24, 30, 36, 40, 48, 50, 60, 72, 80, 90, 100, 120)
        ]

    def answer(self, v):
        return Fraction(v["s"] * v["p"], v["p"] + v["q"])

    def text(self, v):
        return (
            f"The ages of A and B are in the ratio {v['p']}:{v['q']} "
            f"and their total age is {v['s']} years. What is A's age (in years)?"
        )

    def derivation(self, v, answer):
        parts = v["p"] + v["q"]
        per_part = Fraction(v["s"], parts)
        return (
            f"Total parts = {v['p']} + {v['q']} = {parts}. "
            f"Value per part = {v['s']}/{parts} = {format_exact(per_part)}. "
            f"A's age = {v['p']} × {format_exact(per_part)} = {format_exact(answer)} years."
        )

    def algebraic(self, v):
        return v["s"] * v["p"] / (v["p"] + v["q"])

    def exact(self, v):
        parts = v["p"] + v["q"]
        per_part = Fraction(v["s"], parts)
        return per_part * v["p"], (
            f"Total parts = {parts}; exact value per part = {v['s']}/{parts} = {per_part}; "
            f"A = {v['p']} × {per_part} = {per_part * v['p']}"
        )

    def residual(self, v, candidate):
        return candidate * (v["p"] + v["q"]) - v["s"] * v["p"]


class TrainPole(Domain):
    key = "train_pole"
    label = "Trains & Speed Conversion"
    difficulty = "Medium"
    unit = "km/h"
    equation = "(speed * 5/18) * seconds = length"
    parse_keys = ("l", "sec")
    pattern = re.compile(
        r"^A train (\d+) metres long passes a pole in (\d+) seconds\. "
        r"What is its speed in km/h\?$"
    )

    def _build_params(self):
        return [
            (l, sec)
            for l in (100, 120, 150, 180, 200, 240, 250, 300, 360, 400, 450, 500)
            for sec in (3, 4, 5, 6, 8, 9, 10, 12, 15)
        ]

    def answer(self, v):
        return Fraction(v["l"], v["sec"]) * Fraction(18, 5)

    def text(self, v):
        return (
            f"A train {v['l']} metres long passes a pole in {v['sec']} seconds. "
            "What is its speed in km/h?"
        )

    def derivation(self, v, answer):
        mps = Fraction(v["l"], v["sec"])
        return (
            f"Speed = {v['l']}/{v['sec']} = {mps} m/s. "
            f"Convert to km/h: {mps} × 18/5 = {format_exact(answer)} km/h."
        )

    def algebraic(self, v):
        return (v["l"] / v["sec"]) * 18.0 / 5.0

    def exact(self, v):
        mps = Fraction(v["l"], v["sec"])
        kmph = mps * Fraction(18, 5)
        return kmph, f"Exact speed = {v['l']}/{v['sec']} = {mps} m/s; × 18/5 = {kmph} km/h"

    def residual(self, v, candidate):
        return candidate * Fraction(5, 18) * v["sec"] - v["l"]


class MixtureAlligation(Domain):
    key = "mixture"
    label = "Mixture & Alligation"
    difficulty = "Hard"
    unit = "litres"
    equation = "q% of (a + water) = p% of a"
    parse_keys = ("a", "p", "q")
    pattern = re.compile(
        r"^A vessel holds (\d+) litres of a (\d+)% acid solution\. "
        r"How many litres of water must be added to dilute it to (\d+)% acid\?$"
    )

    def _build_params(self):
        return [
            (a, p, q)
            for a in (20, 25, 30, 40, 50, 60, 75, 80, 100, 120)
            for p in (20, 25, 30, 40, 50, 60)
            for q in (5, 10, 15, 20, 25)
            if q < p
        ]

    def answer(self, v):
        return Fraction(v["a"] * (v["p"] - v["q"]), v["q"])

    def text(self, v):
        return (
            f"A vessel holds {v['a']} litres of a {v['p']}% acid solution. "
            f"How many litres of water must be added to dilute it to {v['q']}% acid?"
        )

    def derivation(self, v, answer):
        acid = Fraction(v["a"] * v["p"], 100)
        final = acid * 100 / v["q"]
        return (
            f"Acid = {v['p']}% of {v['a']} = {format_exact(acid)} L. "
            f"Final volume = {format_exact(acid)} / ({v['q']}/100) = {format_exact(final)} L. "
            f"Water added = {format_exact(final)} - {v['a']} = {format_exact(answer)} L."
        )

    def algebraic(self, v):
        return v["a"] * (v["p"] - v["q"]) / v["q"]

    def exact(self, v):
        acid = Fraction(v["a"] * v["p"], 100)
        final = acid * 100 / v["q"]
        return final - v["a"], (
            f"Exact acid content = {acid} L; final volume = {final} L; "
            f"water added = {final} - {v['a']} = {final - v['a']}"
        )

    def residual(self, v, candidate):
        return Fraction(v["q"] * (v["a"] + candidate), 100) - Fraction(v["a"] * v["p"], 100)


DOMAIN_SPECS: Dict[str, Domain] = {
    d.key: d
    for d in (
        TimeSpeedDistance(),
        WorkTime(),
        PipesCisterns(),
        PercentageDiscount(),
        ProfitLoss(),
        SimpleInterest(),
        Averages(),
        RatioProportion(),
        TrainPole(),
        MixtureAlligation(),
    )
}

DOMAIN_KEYS: Sequence[str] = tuple(DOMAIN_SPECS)
