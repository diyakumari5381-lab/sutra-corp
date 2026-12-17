"""ExactVal (0-ULP rational + outward SOUND_IV) and uint8 SI8 1-cycle XOR unit barrier."""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Tuple


# Canonical uint8 IDs for physical & financial SI dimensions
# 8 dimensions packed into int8x8_t / uint64: (m, kg, s, A, K, mol, cd, usd)
SI_DIMENSIONS: dict[int, tuple[str, tuple[int, int, int, int, int, int, int, int]]] = {
    0:  ("DIMLESS",   (0, 0, 0, 0, 0, 0, 0, 0)),
    1:  ("M",         (1, 0, 0, 0, 0, 0, 0, 0)),
    2:  ("KG",        (0, 1, 0, 0, 0, 0, 0, 0)),
    3:  ("SEC",       (0, 0, 1, 0, 0, 0, 0, 0)),
    4:  ("AMP",       (0, 0, 0, 1, 0, 0, 0, 0)),
    5:  ("KELVIN",    (0, 0, 0, 0, 1, 0, 0, 0)),
    6:  ("MOL",       (0, 0, 0, 0, 0, 1, 0, 0)),
    7:  ("CD",        (0, 0, 0, 0, 0, 0, 1, 0)),
    8:  ("USD",       (0, 0, 0, 0, 0, 0, 0, 1)),
    9:  ("INR",       (0, 0, 0, 0, 0, 0, 0, 2)),   # distinct currency tag so INR + USD won't silently mix
    10: ("M_PER_S",   (1, 0, -1, 0, 0, 0, 0, 0)),
    11: ("M_PER_S2",  (1, 0, -2, 0, 0, 0, 0, 0)),
    12: ("NEWTON",    (1, 1, -2, 0, 0, 0, 0, 0)),
    13: ("JOULE",     (2, 1, -2, 0, 0, 0, 0, 0)),
    14: ("WATT",      (2, 1, -3, 0, 0, 0, 0, 0)),
    15: ("VOLT",      (2, 1, -3, -1, 0, 0, 0, 0)),
    16: ("OHM",       (2, 1, -3, -2, 0, 0, 0, 0)),
    17: ("HZ",        (0, 0, -1, 0, 0, 0, 0, 0)),
    18: ("M2",        (2, 0, 0, 0, 0, 0, 0, 0)),
    19: ("M3",        (3, 0, 0, 0, 0, 0, 0, 0)),
    20: ("PASCAL",    (-1, 1, -2, 0, 0, 0, 0, 0)),
    21: ("USD_PER_HR",(0, 0, -1, 0, 0, 0, 0, 1)),
    22: ("COUNT",     (0, 0, 0, 0, 0, 0, 0, 0)),
    23: ("CELSIUS",   (0, 0, 0, 0, 1, 0, 0, 0)),
}

NAME_TO_SI_ID: dict[str, int] = {meta[0]: uid for uid, meta in SI_DIMENSIONS.items()}
ALIASES: dict[str, str] = {
    "": "DIMLESS",
    "none": "DIMLESS",
    "unitless": "DIMLESS",
    "dimless": "DIMLESS",
    "m": "M",
    "meter": "M",
    "meters": "M",
    "metre": "M",
    "km": "M",
    "kg": "KG",
    "kilogram": "KG",
    "kilograms": "KG",
    "s": "SEC",
    "sec": "SEC",
    "secs": "SEC",
    "second": "SEC",
    "seconds": "SEC",
    "a": "AMP",
    "amp": "AMP",
    "ampere": "AMP",
    "k": "KELVIN",
    "kelvin": "KELVIN",
    "c": "CELSIUS",
    "degc": "CELSIUS",
    "celsius": "CELSIUS",
    "°c": "CELSIUS",
    "mol": "MOL",
    "cd": "CD",
    "$": "USD",
    "usd": "USD",
    "dollar": "USD",
    "dollars": "USD",
    "₹": "INR",
    "rs": "INR",
    "inr": "INR",
    "rupee": "INR",
    "rupees": "INR",
    "m/s": "M_PER_S",
    "mps": "M_PER_S",
    "m_per_s": "M_PER_S",
    "m/s2": "M_PER_S2",
    "m_per_s2": "M_PER_S2",
    "n": "NEWTON",
    "newton": "NEWTON",
    "j": "JOULE",
    "joule": "JOULE",
    "joules": "JOULE",
    "w": "WATT",
    "watt": "WATT",
    "watts": "WATT",
    "v": "VOLT",
    "volt": "VOLT",
    "volts": "VOLT",
    "ohm": "OHM",
    "ohms": "OHM",
    "hz": "HZ",
    "m2": "M2",
    "m^2": "M2",
    "m3": "M3",
    "m^3": "M3",
    "pa": "PASCAL",
    "pascal": "PASCAL",
    "usd/hr": "USD_PER_HR",
    "$/hr": "USD_PER_HR",
    "count": "COUNT",
}
EXP_TO_SI_ID: dict[tuple[int, ...], int] = {
    meta[1]: uid for uid, meta in SI_DIMENSIONS.items() if meta[0] != "CELSIUS"
}


def normalize_unit_name(raw: str) -> str:
    key = raw.strip().lower()
    if key in ALIASES:
        return ALIASES[key]
    upper = raw.strip().upper()
    if upper in NAME_TO_SI_ID:
        return upper
    return "DIMLESS"


def unit_to_id(raw: str | int) -> int:
    if isinstance(raw, int):
        return raw if raw in SI_DIMENSIONS else 0
    return NAME_TO_SI_ID.get(normalize_unit_name(raw), 0)


def id_to_unit_name(uid: int) -> str:
    return SI_DIMENSIONS.get(int(uid), ("DIMLESS", (0,) * 8))[0]


def pack_si8_exponents(uid: int) -> int:
    """Packs 8 signed int8 dimension exponents into one uint64 word for 1-cycle XOR checks."""
    exps = SI_DIMENSIONS.get(int(uid), ("DIMLESS", (0,) * 8))[1]
    word = 0
    for idx, e in enumerate(exps):
        byte = e & 0xFF
        word |= byte << (idx * 8)
    return word


def unpack_si8_exponents(word: int) -> tuple[int, ...]:
    out = []
    for idx in range(8):
        b = (word >> (idx * 8)) & 0xFF
        out.append(b - 256 if b >= 128 else b)
    return tuple(out)


def xor_unit_check(uid_a: int, uid_b: int) -> tuple[bool, int]:
    """Hardware-faithful 1-cycle uint64 XOR equality check across all 8 SI dimensions."""
    wa = pack_si8_exponents(uid_a)
    wb = pack_si8_exponents(uid_b)
    xor_val = wa ^ wb
    return (xor_val == 0), xor_val


def multiply_units(uid_a: int, uid_b: int) -> tuple[bool, int | None, str]:
    ea = SI_DIMENSIONS[int(uid_a)][1]
    eb = SI_DIMENSIONS[int(uid_b)][1]
    # Prevent multiplying two distinct currencies (USD * INR)
    if ea[7] != 0 and eb[7] != 0:
        return False, None, "CURRENCY_PRODUCT_FORBIDDEN"
    comb = tuple(ea[i] + eb[i] for i in range(8))
    if comb in EXP_TO_SI_ID:
        uid = EXP_TO_SI_ID[comb]
        return True, uid, id_to_unit_name(uid)
    return False, None, f"DERIVED_DIM_{comb}"


def divide_units(uid_a: int, uid_b: int) -> tuple[bool, int | None, str]:
    ea = SI_DIMENSIONS[int(uid_a)][1]
    eb = SI_DIMENSIONS[int(uid_b)][1]
    comb = tuple(ea[i] - eb[i] for i in range(8))
    if comb in EXP_TO_SI_ID:
        uid = EXP_TO_SI_ID[comb]
        return True, uid, id_to_unit_name(uid)
    return False, None, f"DERIVED_DIM_{comb}"


@dataclass(frozen=True)
class ExactVal:
    """Lossless exact decimal/rational arithmetic (0-ULP guarantee on Channel A)."""
    q: Fraction

    @classmethod
    def from_str(cls, text: str) -> "ExactVal":
        return cls(Fraction(text.strip()))

    @classmethod
    def from_num(cls, val: int | float | str) -> "ExactVal":
        if isinstance(val, int):
            return cls(Fraction(val, 1))
        if isinstance(val, str):
            return cls(Fraction(val.strip()))
        return cls(Fraction(str(val)))

    def __add__(self, other: "ExactVal") -> "ExactVal":
        return ExactVal(self.q + other.q)

    def __sub__(self, other: "ExactVal") -> "ExactVal":
        return ExactVal(self.q - other.q)

    def __mul__(self, other: "ExactVal") -> "ExactVal":
        return ExactVal(self.q * other.q)

    def __truediv__(self, other: "ExactVal") -> "ExactVal":
        if other.q == 0:
            raise ZeroDivisionError("ExactVal division by zero")
        return ExactVal(self.q / other.q)

    def to_fp64(self) -> float:
        return float(self.q)

    def format_exact(self) -> str:
        """Prints terminating decimals cleanly (e.g. 0.3000 -> 0.3) and irreducible fractions otherwise."""
        d = self.q.denominator
        tmp = d
        p2 = p5 = 0
        while tmp % 2 == 0:
            tmp //= 2
            p2 += 1
        while tmp % 5 == 0:
            tmp //= 5
            p5 += 1
        if tmp == 1:
            scale = max(p2, p5)
            if scale == 0:
                return str(self.q.numerator)
            scaled = self.q.numerator * (2 ** (scale - p2)) * (5 ** (scale - p5))
            sign = "-" if scaled < 0 else ""
            s = str(abs(scaled)).rjust(scale + 1, "0")
            whole, frac = s[:-scale], s[-scale:].rstrip("0")
            return f"{sign}{whole}.{frac}" if frac else f"{sign}{whole}"
        return f"{self.q.numerator}/{self.q.denominator}"


@dataclass(frozen=True)
class SoundInterval:
    """Directed outward IEEE-754 interval [lo, hi] for sqrt/exp/non-rational operations."""
    lo: float
    hi: float

    @classmethod
    def sqrt_exact(cls, x: float) -> "SoundInterval":
        if x < 0:
            raise ValueError("sqrt of negative value")
        r = math.sqrt(x)
        return cls(math.nextafter(r, -math.inf), math.nextafter(r, math.inf))

    @classmethod
    def exp_exact(cls, x: float) -> "SoundInterval":
        r = math.exp(x)
        return cls(math.nextafter(r, -math.inf), math.nextafter(r, math.inf))
