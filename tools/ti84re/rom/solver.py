"""Zero-guess search and bracketed real paths of the page-39 root solver."""

from dataclasses import dataclass
from decimal import Decimal as D, ROUND_HALF_UP, localcontext

from ti84re.rom.decimal_fp import subtract


@dataclass(frozen=True)
class Step:
    b: D
    c: D
    trial: D
    method: str


def search(f, trace=None):
    """Default bounds, zero guess. Return a sign pair or a repeated exact root.

    f returns None for a recoverable undefined sample. Stop at unsupported
    restarts rather than simulating the unbracketed solver as bisection.
    """

    def sample(x):
        if trace:
            trace(x)
        return f(x)

    def midpoint(x, y):
        half = subtract(y, x) / 2
        if abs(half) <= (abs(x) * D("1e-13") if x else D("1e-99")):
            return None
        return subtract(x, -half)

    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        a, b = D(0), D("1e-7")
        fa = sample(a)
        if fa is None:
            a = -b
            fa = sample(a)
            if fa is None:
                if sample(D("-1e99")) is not None:
                    raise NotImplementedError("valid lower bound")
        fb = sample(b)
        if fb is None:
            if sample(D("1e99")) is not None:
                raise NotImplementedError("valid upper bound")
        if fa is None and fb is None:
            raise ValueError("no valid guess")
        if fa is None or fb is None:  # 4153: move the invalid side inward
            if fb is None:
                a, b, fa, fb = b, a, fb, fa
            while (x := midpoint(b, a)) is not None:
                a, fa = x, sample(x)
                if fa is not None:
                    break
            else:
                a = subtract(b, abs(b) * D("1e-13") if b else D("1e-13"))
                fa = sample(a)
                if fa is None:
                    raise ValueError("no valid guess")
        if not fa or not fb:
            root = a if not fa else b
            return root, root
        if fa == fb:  # 41E9: look for a change inside the flat interval
            start = a
            while (x := midpoint(a, b)) is not None:
                a, fa = x, sample(x)
                if fa != fb:
                    break
            else:
                a = start
                fa = sample(a)
                for _ in range(400):
                    b *= 2
                    fb = sample(b)
                    if fb != fa:
                        break
                else:
                    raise NotImplementedError("flat beyond search range")
        if fa is None or fb is None:
            raise NotImplementedError("interior domain hole")
        if abs(fa) < abs(fb):
            a, b, fa, fb = b, a, fb, fa
        anchor = a
        for _ in range(400):
            if fa * fb <= 0:
                return a, b
            x = subtract(anchor, -2 * subtract(b, anchor))  # 430B..4317
            if abs(x) > D("1e99"):
                break
            fx = sample(x)
            if fx is None or (fx * fb > 0 and abs(fx) > abs(fb)):
                break
            a, b, fa, fb = b, x, fb, fx
        raise NotImplementedError("search direction restart")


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
