import unittest
from decimal import Decimal as D

from tests.rom.test_numerics import TraceCase, number_keys, real
from ti84re.rom.linear import multiply, inverse, polynomial


def matrix(rows):
    # 2nd multiply/subtract insert square brackets. 2nd parentheses are braces.
    return (
        "36 c "
        + " ".join(
            "36 c " + " 25 ".join(map(number_keys, row)) + " 36 b" for row in rows
        )
        + " 36 b"
    )


def regression(x, y, degree):
    stores = " ".join(
        "36 1d " + " 25 ".join(map(number_keys, values)) + " 36 15 2a 36 " + key + " 9"
        for values, key in [(x, "22"), (y, "1a")]
    )
    return stores + " 20 3 " + number_keys(degree + 3) + " 9 9 9 9"


class Linear(unittest.TestCase):
    def test_matrix(self):
        a = [[0, 1], [2, 3]]
        self.assertEqual(multiply(a, inverse(a)), [[1, 0], [0, 1]])
        with self.assertRaises(ValueError):
            inverse([[1, 2], [2, 4]])
        with self.assertRaises(ValueError):
            multiply([[1, 2]], [[1]])
        with self.assertRaises(ValueError):
            inverse([[1, 0], [0, "5e-13"]])
        self.assertEqual(inverse([[1, 0], [0, "6e-13"]])[0][0], 1)

    def test_translation(self):
        x = [1, 2, 3, 4, 5]
        self.assertEqual(polynomial(x, [6, 11, 18, 27, 38], 2), [1, 2, 3])
        with self.assertRaises(ValueError):
            polynomial([2, 2, 2], x[:3], 1)


class Live(TraceCase):
    def test_product(self):
        for a, b in [
            ([[1, 2], [3, 4]], [[5, 6], [7, 8]]),
            ([[1, 2, 3], [4, 5, 6]], [[1, 2], [3, 4], [5, 6]]),
        ]:
            ev = self.run_keys(
                "2", "5b39,40d0,40d9,40f2", matrix(a) + " c " + matrix(b)
            )
            self.assertEqual(len(ev["5b39"]), 1)
            path = []
            result = multiply(a, b, lambda *step: path.append(step))
            self.assertEqual(
                path,
                [
                    (real(x[0]), real(x[1]), real(y[0]))
                    for x, y in zip(ev["40d0"], ev["40d9"], strict=True)
                ],
            )
            self.assertEqual(
                [real(x[0]) for x in ev["40f2"]], list(reversed(sum(result, [])))
            )

    def test_inverse(self):
        for a in [
            [[1, 2], [3, 4]],
            [[2, 1, 1], [4, 5, 3], [8, 2, 6]],
            [[1, 2, 3], [4, 5, 6], [7, 8, 10]],
            [[4, 1, 2, 1], [1, 5, 3, 1], [2, 1, 6, 3], [2, 3, 1, 7]],
        ]:
            with self.subTest(matrix=a):
                eye = [[int(i == j) for i in range(len(a))] for j in range(len(a))]
                ev = self.run_keys(
                    "2",
                    "405a,40f2,5f83,43b9,475e,4771",
                    matrix(a) + " 2e c " + matrix(eye),
                )
                self.assertEqual(len(ev["5f83"]), 1)
                norm = max(sum(map(abs, row)) for row in a)
                self.assertEqual(real(ev["475e"][0][0]), norm)
                self.assertEqual(real(ev["4771"][0][0]), norm * len(a) * D("3e-13"))
                path = []
                result = inverse(a, lambda *step: path.append(step))
                self.assertEqual(
                    path,
                    [
                        (int(v[5][2:4], 16), int(v[5][:2], 16), real(v[0]))
                        for v in ev["405a"]
                    ],
                )
                self.assertEqual(
                    [real(x[0]) for x in ev["40f2"]], list(reversed(sum(result, [])))
                )

    def test_singularity(self):
        for a, reject in [
            ([[1, 2], [2, 4]], True),
            ([[1, 0], [0, ".0000000000005"]], True),
            ([[1, 0], [0, ".0000000000006"]], False),
            ([[1, 0], [0, ".0000000000007"]], False),
        ]:
            ev = self.run_keys("2", "43a1,5f83", matrix(a) + " 2e")
            self.assertEqual(bool(ev["43a1"]), reject)
            self.assertEqual(bool(ev["5f83"]), not reject)

    def test_regression(self):
        x = [1, 2, 3, 4, 5]
        for degree, y in [
            (1, [6, 11, 18, 27, 38]),
            (2, [6, 11, 18, 27, 38]),
            (3, [v**3 for v in x]),
            (4, [v**4 for v in x]),
        ]:
            keys = regression(x, y, degree)
            ev = self.run_keys("3a", "6663,66a5,670f,672e,6804,6824,6978", keys)
            data = []
            result = polynomial(x, y, degree, data.append)
            a = data[0]
            size = len(a)
            self.assertEqual(len(ev["6663"]), len(x) * size * (size + 1) // 2)
            self.assertEqual(len(ev["66a5"]), len(x) * size)
            self.assertEqual(
                [real(r[0]) for r in ev["670f"]],
                [a[i][j] for j in range(size) for i in range(j, size)],
            )
            self.assertEqual([real(r[0]) for r in ev["672e"]], [row[-1] for row in a])
            self.assertEqual(bool(ev["6804"]), degree == 1)
            self.assertEqual(bool(ev["6824"]), degree > 1)
            self.assertEqual([real(r[0]) for r in ev["6978"]], result)
            if degree == 2:
                core = self.run_keys("2", "464d,4663,46dc,46ea", keys)
                self.assertEqual(len(core["464d"]), 1)
                self.assertFalse(core["4663"])
                self.assertEqual([real(r[0]) for r in core["46dc"]], [10, 10, -7])
                self.assertEqual(len(core["46ea"]), 3)
