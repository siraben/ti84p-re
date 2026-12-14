"""Finite real matrix and unweighted polynomial paths of OS 2.55MP."""

from decimal import Decimal as D, ROUND_HALF_UP, localcontext
from math import comb

from ti84re.rom.decimal_fp import integer_power, subtract


def _matrix(rows):
    a = [[+D(x) for x in row] for row in rows]
    if not a or not a[0] or any(len(row) != len(a[0]) for row in a):
        raise ValueError("nonempty rectangular matrix required")
    return a


def _dot(a, b, i, j, indices, s=D(0)):
    for k in indices:
        s = subtract(s, -(a[i][k] * b[k][j]))
    return s


def multiply(left, right, trace=None):
    """40BA: descend through output cells and through each dot product."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        a, b = _matrix(left), _matrix(right)
        if len(a[0]) != len(b):
            raise ValueError("dimension mismatch")
        result = [[D(0)] * len(b[0]) for _ in a]
        for i in reversed(range(len(a))):
            for j in reversed(range(len(b[0]))):
                for k in reversed(range(len(b))):
                    x, y = a[i][k], b[k][j]
                    result[i][j] = subtract(result[i][j], -(x * y))
                    if trace:
                        trace(x, y, result[i][j])
        return result


def inverse(rows, trace=None):
    """42A6, mode 0. Replay 405A work writes and the row-norm pivot guard."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        a = _matrix(rows)
        n = len(a)
        if len(a[0]) != n:
            raise ValueError("square matrix required")
        perm = list(range(n))

        def store(i, j, x):
            a[i][j] = x
            if trace:
                trace(i + 1, j + 1, x)

        if n == 1:
            if not a[0][0]:
                raise ZeroDivisionError("scalar reciprocal of zero")
            store(0, 0, 1 / a[0][0])
            return a
        norm = max(sum(map(abs, reversed(row))) for row in a)
        tolerance = norm * n * D("3e-13")
        # Crout form: L has the pivots, U has implicit unit diagonal.
        for p in range(n):
            for i in range(p, n):
                store(i, p, subtract(a[i][p], _dot(a, a, i, p, range(p))))
            for i in range(p + 1, n):
                if abs(a[i][p]) > abs(a[p][p]):
                    a[p], a[i] = a[i], a[p]
                    perm[p], perm[i] = perm[i], perm[p]
            if not a[p][p] or abs(a[p][p]) < tolerance:
                raise ValueError("singular matrix")
            for j in range(p + 1, n):
                store(p, j, subtract(a[p][j], _dot(a, a, p, j, range(p))) / a[p][p])
        # 4307/4311: invert L columnwise, then 4425: U in reverse order.
        for j in range(n):
            for i in range(j, n):
                rhs = D(1) if i == j else -_dot(a, a, i, j, range(j, i))
                store(i, j, rhs / a[i][i])
        for i in reversed(range(n - 1)):
            for j in reversed(range(i + 1, n)):
                store(i, j, -_dot(a, a, i, j, range(i + 1, j), a[i][j]))
        # 4458: U^-1 L^-1. The last row is already in place.
        for i in range(n - 1):
            for j in range(n):
                seed = a[i][j] if j <= i else D(0)
                store(i, j, _dot(a, a, i, j, range(max(i + 1, j), n), seed))
        return [[row[perm.index(j)] for j in range(n)] for row in a]


def polynomial(xs, ys, degree, trace=None):
    """Centered normal equations, full rank only. Return highest power first."""
    if degree not in range(1, 5) or len(xs) != len(ys) or len(xs) <= degree:
        raise ValueError("requires paired samples and degree 1..4")
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP

        def center(values):
            values = list(map(D, values))
            mean = sum(values) / len(values)
            return mean, [subtract(v, mean) for v in values]

        mx, x = center(xs)
        my, y = center(ys)

        def power(t, k):
            return integer_power(t, k) if k else D(1)

        size = degree + 1
        a = [[D(0)] * (size + 1) for _ in range(size)]
        for j in range(size):
            for i in range(j, size):
                a[i][j] = a[j][i] = sum(power(t, i + j) for t in x)
            a[j][-1] = sum(power(t, j) * v for t, v in zip(x, y, strict=True))
        if trace:
            trace([row[:] for row in a])
        if degree == 1:
            if not a[1][1]:
                raise ValueError("zero variance")
            a[1][-1] /= a[1][1]
            a[0][-1] = D(0)
        else:
            for j in range(size):
                p = max(range(j, size), key=lambda i: abs(a[i][j]))
                a[p], a[j] = a[j], a[p]
                pivot = a[j][j]
                if not pivot:
                    raise ValueError("rank deficient")
                for k in range(j, size + 1):
                    a[j][k] /= pivot
                for i in range(size):
                    if i != j:
                        for k in range(size, j - 1, -1):
                            a[i][k] = subtract(a[i][k], a[i][j] * a[j][k])
        # 6891 adds the mean of y, then 68E2 translates powers of x-mx.
        c = [row[-1] for row in a]
        c[0] += my
        for i in range(1, size):
            for j in range(i):
                weight = power(-mx, i - j) * comb(i, j)
                c[j] = subtract(c[j], -(weight * c[i]))
        return c[::-1]
