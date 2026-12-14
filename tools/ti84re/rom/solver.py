"""Bracketed, real, defined-function path of the 39:4413 root loop."""

from dataclasses import dataclass
from decimal import Decimal as D, ROUND_HALF_UP, localcontext

from ti84re.rom.decimal_fp import subtract


@dataclass(frozen=True)
class Step:
    b: D
    c: D
    trial: D
    method: str


def bracketed(f, b, c, trace=None):
    """Start after bracket search. Excludes TI's invalid-value recovery path."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        b, c = D(b), D(c)
        fb, fc = +f(b), +f(c)
        if fb and fc and (fb < 0) == (fc < 0):
            raise ValueError("sign change required")
        a, fa = c, fc
        initial = max(abs(fb), abs(fc))
        reference = abs(subtract(c, b))
        age = 0
        for count in range(501):
            if abs(fc) < abs(fb):  # 4798, including the fall-through to 47AE
                a, fa = b, fb
                b, fb, c, fc = c, fc, a, fa
            half = subtract(c, b) / 2
            tol = abs(b) * D("1e-13") if b else D("1e-99")
            if not fb:
                return b
            if abs(half) <= tol:
                if abs(fb) > initial:
                    raise ArithmeticError("singularity")
                return b
            if count > 499:
                raise ArithmeticError("iteration limit")
            p, q = subtract(b, a) * fb, subtract(fa, fb)
            if p < 0:
                p, q = -p, -q
            a, fa = b, fb
            age += 1
            if age >= 4 and 8 * abs(half) >= reference:
                method = "slow"
            else:
                if age >= 4:
                    age, reference = 0, abs(half)
                if p <= abs(q * tol):
                    method = "minimum"
                elif p >= half * q:
                    method = "outside"
                else:
                    method = "secant"
            if method == "secant":
                b += p / q
            elif method == "minimum":
                b += tol.copy_sign(half)
            else:
                b = (b + c) / 2
            if trace is not None:
                trace(Step(a, c, b, method))
            fb = +f(b)
            if (fb < 0) == (fc < 0):
                c, fc = a, fa
    raise AssertionError("unreachable")
