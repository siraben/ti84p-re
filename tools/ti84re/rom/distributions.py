"""Page 3A ordinary real paths. Decimal operators approximate TI arithmetic."""

from decimal import Decimal as D, ROUND_HALF_UP, localcontext
from math import exp, floor, isfinite, log, log1p, pi, sqrt

from ti84re.rom.decimal_fp import integer_power


def coefficients(text):
    return tuple(map(D, text.split()))


# 554F and 4DB0..4E51, in actual Horner order (highest power first).
TAIL = coefficients(
    ".2316419 1.330274429 -1.821255978 1.781477937 -.356563782 .319381530"
)
CENTRAL = coefficients(
    "-.026836136039100 .52098973666810 -1.4413710820222 .36035655941250 -1.4783686462237 1.2533139982896"
)
OUTER = coefficients(
    "2.2207859087831 4.1446131562882 3.1515637312662 5.6089156175666 -3.3958722997592 -2.8789007100947"
)
EXTREME = coefficients(
    "1.5044003550005 3.4241059203001 2.1323775147377 4.7030720360407 -2.0589730924436 -2.7758935976494"
)


def horner(coeffs, x):
    y = D(0)
    for c in coeffs:
        y = y * x + c
    return y


# 4200..42BC. The leading -1 in the denominator is an instruction (4356).
GAMMA_P = coefficients(
    "6.7449507245925 50.108693752971 439.33044406003 2008.5274013073 8762.7102978521 20886.861789270 42353.689509744"
)
GAMMA_Q = coefficients(
    "23.081551524580 -189.49823415703 499.02852662144 1528.6072737795 -9940.3074150828 2980.3853309257 42353.689509744"
)
STIRLING = coefficients(
    "-.00083277135918289 .00036556774570981 -.00025850862018051 .00034467816024068 -.0012063735608424 .036191206825271 .39908993417906"
)


def log_gamma(x):
    """3A:42DB returns base-ten log gamma, not ln gamma."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        x = D(x)
        if not 0 < x <= 1000000:
            raise ValueError("outside log-gamma domain")
        if x >= 8:
            correction = horner(STIRLING[:-1], (1 / x) ** 2)
            main = (x - D(".5")) * x.log10() - D(".43429448190325") * x
            return (main + STIRLING[-1]) + correction / x
        scale = D(1)
        while x < 2:
            scale /= x
            x += 1
        while x > 3:
            x -= 1
            scale *= x
        u = x - 2
        return (scale * horner(GAMMA_P, u) / horner((D(-1), *GAMMA_Q), u)).log10()


def _ln_gamma(x):
    return float(log_gamma(str(x))) * log(10)


def gamma_tail(a, x, trace=None):
    """3A:4849 upper regularized gamma. Host double; trace series sums or deltas."""
    if not 0 < a <= 1e6 or not 0 <= x or not isfinite(x):
        raise ValueError("requires 0 < a <= 1e6 and finite x >= 0")
    if x == 0:
        return 1.0
    scale = exp(a * log(x) - x - _ln_gamma(a))
    if x < a:
        total = term = 1 / a
        i = 0
        while True:
            if trace is not None:
                trace(total)
            if total >= term * 1e8:
                return 1 - scale * total
            i += 1
            term *= x / (a + i)
            total += term
    b = x + 1 - a
    c = 1e99
    d = h = 1 / b
    for i in range(1, 101):
        term = i * (a - i)
        b += 2
        d = 1 / guard(b + term * d)
        c = guard(b + term / c)
        delta = d * c
        h *= delta
        if trace is not None:
            trace(delta)
        if abs(delta - 1) < 1e-8:
            break
    return scale * h


def guard(v):
    return 1e-99 if abs(v) < 1e-99 else v


def normal_tail(z, trace=None):
    """3A:5509; trace records OP1 at each of the five 5529 visits."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        z = D(z)
        t = 1 / (1 + abs(z) * TAIL[0])
        y = D(0)
        for c in TAIL[1:]:
            y = (y + c) * t
            if trace is not None:
                trace(y)
        density = (-(z * z) / 2).exp() / D("2.5066282746310")
        q = y * density
        return 1 - q if z < 0 else q


def inv_normal(p, trace=None):
    """3A:5041 for mean 0, sigma 1; hook sees argument and denominator."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        p = D(p)
        if not 0 < p < 1:
            raise ValueError("interior probabilities only")
        r = 1 - 2 * (1 - p)
        if not r:
            return D(0)
        if abs(r) <= D(".70"):
            x = r * r
            denominator = horner((*CENTRAL[:3], D(1)), x)
            numerator = r * horner(CENTRAL[3:], x)
        else:
            x = (-((1 - abs(r)) / 2).ln()).sqrt()
            row = OUTER if abs(r) <= D(".98") else EXTREME
            denominator = horner((*row[:2], D(1)), x)
            numerator = horner(row[2:], x).copy_sign(r)
        if trace is not None:
            trace(x, denominator)
        return numerator / denominator


def beta_fraction(a, b, x, trace=None):
    """3A:4CA3 modified Lentz recurrence, evaluated in host double precision."""
    c = 1.0
    d = 1 / guard(1 - (a + b) * x / (a + 1))
    h = d
    for m in range(1, 101):
        s = a + 2 * m
        for term in (
            m * (b - m) * x / ((s - 1) * s),
            -(a + m) * (a + b + m) * x / (s * (s + 1)),
        ):
            d = 1 / guard(1 + term * d)
            c = guard(1 + term / c)
            delta = c * d
            h *= delta
        if trace is not None:
            trace(delta)
        if abs(delta - 1) < 3e-7:
            break
    return h


def beta(a, b, x, trace=None):
    """Regularized lower beta, 3A:4BDD. Fraction arithmetic uses host doubles."""
    if not (a > 0 and b > 0 and 0 <= x <= 1):
        raise ValueError("invalid beta arguments")
    if x in (0, 1):
        return float(x)
    scale = exp(
        _ln_gamma(a + b) - _ln_gamma(a) - _ln_gamma(b) + a * log(x) + b * log1p(-x)
    )
    if x < (a + 1) / (a + b + 2):
        return scale * beta_fraction(a, b, x, trace) / a
    return 1 - scale * beta_fraction(b, a, 1 - x, trace) / b


def _index(x, cumulative):
    k = floor(x)
    if not cumulative and x != k:
        raise ValueError("integer required for mass")
    return k


def binomial(n, p, x, *, cumulative=False):
    """Scalar paths 3A:4480 and 45F0, excluding list generation."""
    if n <= 0 or n != floor(n) or not 0 <= p <= 1:
        raise ValueError("invalid binomial parameters")
    k = _index(x, cumulative)
    if k < 0 or k > n:
        return float(cumulative and k > n)
    if cumulative:
        return 1.0 if k == n else beta(n - k, k + 1, 1 - float(p))
    if p in (0, 1):
        return float(k == p * n)
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        p = D(str(p))
        q = 1 - p
        total = log_gamma(n + 1) + n * q.log10()
        total -= log_gamma(k + 1)
        total -= log_gamma(n - k + 1)
        return float(D(10) ** (total + k * (p / q).log10()))


def poisson(rate, x, *, cumulative=False):
    """3A:43C6 (log mass) or 480F (upper gamma)."""
    if rate <= 0:
        raise ValueError("positive rate required")
    k = _index(x, cumulative)
    if k < 0:
        return 0.0
    if cumulative:
        return gamma_tail(k + 1, float(rate))
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        rate = D(str(rate))
        exponent = k * rate.log10() - log_gamma(k + 1) - rate * D(".43429448190325")
        return float(D(10) ** exponent)


def geometric(p, x, *, cumulative=False):
    """3A:46CC and 445E count trials starting at one."""
    if not 0 <= p <= 1:
        raise ValueError("invalid probability")
    k = _index(x, cumulative)
    if k < 1:
        return 0.0
    if p == 1:
        return float(cumulative or k == 1)
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        p = D(str(p))
        exponent = k if cumulative else k - 1
        power = (
            integer_power(1 - p, exponent)
            if 1 <= exponent <= 99
            else (1 - p) ** exponent
        )
        return float(1 - power if cumulative else p * power)


def student_tail(t, df, trace=None):
    """3A:47D2, reducing to the shared beta kernel."""
    if df <= 0:
        raise ValueError("positive degrees of freedom required")
    if not t:
        return 0.5
    a, b = df / 2, 0.5
    x = df / (df + t * t)
    if x == 1:
        return 0.5
    if not x:
        return float(t < 0)
    prob = beta(a, b, x, trace)
    return 1 - prob / 2 if t < 0 else prob / 2


def inv_student(p, df, trace=None):
    """3A:50EE. Restrict the approximation to finite, interior test cases."""
    p = D(p)
    if df <= 0:
        raise ValueError("positive degrees of freedom required")
    t = float(inv_normal(p))
    target = float(1 - p)
    norm = exp(_ln_gamma((df + 1) / 2) - _ln_gamma(df / 2)) / sqrt(df * pi)
    for _ in range(25):
        density = norm * (1 + t * t / df) ** (-(df + 1) / 2)
        step = (student_tail(t, df) - target) / density
        if trace is not None:
            trace(t, step)
        if abs(step) < 1e-8:
            break
        t += step
    return t
