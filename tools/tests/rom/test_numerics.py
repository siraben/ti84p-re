"""Offline checks and optional, physical-PC TilEm differentials for OS 2.55MP."""

import math
import os
import subprocess
import unittest
from decimal import Decimal as D

from ti84re.file_hashes import file_sha256
from ti84re.paths import DEFAULT_ROM
from ti84re.rom import distributions as dist
from ti84re.rom.decimal_fp import integer_power, subtract
from ti84re.rom.solver import bracketed, search
from ti84re.rom.gauss_kronrod import G, K, X, integrate
from ti84re.rom.image import RomImage
from ti84re.rom.rotations import reduce_radians, rotate, sincos, tables
from ti84re.rom.signatures import TI84_PLUS_OS_255MP_SHA256

TRACE = os.environ.get("TI84_NUMERIC_TRACE")


class Numerics(unittest.TestCase):
    def test_search(self):
        self.assertEqual(search(lambda x: x), (0, 0))
        self.assertEqual(search(lambda x: x + 2), (D("-1.6777215"), D("-3.3554431")))
        with self.assertRaises(ValueError):
            search(lambda x: None)

    def test_bracketed_solver(self):
        self.assertEqual(subtract(D("2.0000000000009"), D(2)), 0)
        self.assertEqual(subtract(D("2.0000000000010"), D(2)), D("1e-12"))
        path = []
        result = bracketed(
            lambda x: subtract(x**10, D(2)), ".8388608", "1.6777216", path.append
        )
        self.assertEqual(result, D("1.0717734625363"))
        self.assertEqual(
            [s.method for s in path[:5]],
            ["secant", "outside", "secant", "slow", "secant"],
        )
        with self.assertRaises(ValueError):
            bracketed(lambda x: x * x + 1, -1, 1)

    def test_discrete(self):
        for f, args in [
            (dist.binomial, (10, 0.3)),
            (dist.geometric, (0.25,)),
            (dist.poisson, (2,)),
        ]:
            with self.assertRaises(ValueError):
                f(*args, 1.5)
            for k in range(11):
                cdf = f(*args, k + 0.5, cumulative=True)
                self.assertAlmostEqual(
                    cdf, sum(f(*args, j) for j in range(k + 1)), delta=2e-9
                )
        with self.assertRaises(ValueError):
            dist.poisson(0, 0)

    def test_special_functions(self):
        for x in (".5", "1", "2.5", "5", "7.99", "8", "10", "10.5", "100"):
            self.assertAlmostEqual(
                float(dist.log_gamma(x)),
                math.lgamma(float(x)) / math.log(10),
                places=10,
            )
        for p in (".01", ".149", ".25", ".5", ".9", ".999"):
            z = dist.inv_normal(p)
            self.assertLess(abs(float(dist.normal_tail(z)) - (1 - float(p))), 2e-7)
        self.assertAlmostEqual(dist.inv_student(".75", 10), 0.69981206131250, places=11)
        self.assertAlmostEqual(dist.gamma_tail(5, 4), 0.62883693552627, places=12)

    def test_moments(self):
        for weights, nodes, first_miss in ((G, X[1::2], 14), (K, X, 24)):
            for power in range(0, first_miss + 1, 2):
                moment = 2 * sum(w * x**power for w, x in zip(weights[1:], nodes))
                if not power:
                    moment += weights[0]
                error = abs(moment - D(2) / (power + 1))
                self.assertEqual(error < D("3e-14"), power < first_miss)

    def test_order_and_refinement(self):
        points, panels = [], []

        def power(x):
            points.append(x)
            return integer_power(x, 32)

        result = integrate(power, -1, 1, trace=panels.append)
        self.assertEqual(result, D(".060606060606062"))
        self.assertEqual(len(points), 105)
        self.assertEqual(points[::15], [0, -0.5, 0.5, -0.75, -0.25, 0.25, 0.75])
        self.assertEqual(points[1:15], [v for x in X for v in (x, -x)])
        self.assertEqual(panels[0].error, D("-.011888420770012"))
        self.assertEqual(integrate(lambda x: x * x, 1, -1), D("-.66666666666667"))
        self.assertEqual(integrate(lambda x: x * x, 1, 1), 0)

    def test_rotations(self):
        r = rotate(5707963267949000)
        self.assertEqual(r.digits, (6, 3, 8, 8, 2, 4, 3, 6))
        self.assertEqual((r.residual, r.gain), (25572594, 9704891777365256))
        self.assertEqual(r.states[-1], (5403023058681427, 8414709848078946))
        self.assertEqual(rotate(5000000000000000).digits, (6, 10, 2, 1, 2, 5, 8, 5))

    @unittest.skipUnless(DEFAULT_ROM.exists(), "local ROM required")
    def test_tables(self):
        self.assertEqual(file_sha256(DEFAULT_ROM), TI84_PLUS_OS_255MP_SHA256)
        rom = RomImage.from_path(DEFAULT_ROM)
        for address, values in ((0x667C, K), (0x66C4, X), (0x6703, G)):
            for i, x in enumerate(values):
                row = rom.bytes_at(7, address + 9 * i, 9)
                self.assertEqual(
                    row, bytes([0, 128 + x.adjusted()]) + bytes.fromhex(str(x)[-14:])
                )
        for i in range(16):
            logarithm = (1 + D(10) ** -i).log10()
            row = rom.bytes_at(2, 0x7181 + 8 * i, 8)
            self.assertEqual(int(row.hex()), round(logarithm * 10**16))
        for start, row in (
            (0x4200, dist.GAMMA_P + dist.GAMMA_Q + dist.STIRLING),
            (0x4DB0, dist.CENTRAL + dist.OUTER + dist.EXTREME),
            (0x554F, dist.TAIL),
        ):
            for i, value in enumerate(row):
                self.assertEqual(
                    real(rom.bytes_at(0x3A, start + 9 * i, 9).hex()), value
                )
        differences = {}
        for variant in (0, 1):
            rounded = tables(variant, double_round=True)
            for base, values, reference in zip(
                (0x7201, 0x7281), tables(variant), rounded
            ):
                for i, x in enumerate(values):
                    address = base + 16 * i + 8 * variant
                    actual = int(rom.bytes_at(2, address, 8).hex())
                    self.assertEqual(actual, reference[i])
                    if x != actual:
                        differences[address] = actual - x
        self.assertEqual(differences, {0x7299: 1})


def real(op):
    sign = -1 if int(op[:2], 16) & 128 else 1
    return sign * D(op[4:18]).scaleb(int(op[2:4], 16) - 128 - 13)


@unittest.skipUnless(TRACE, "set TI84_NUMERIC_TRACE to the host executable")
class Live(unittest.TestCase):
    def run_keys(self, page, pcs, keys):
        self.assertEqual(file_sha256(DEFAULT_ROM), TI84_PLUS_OS_255MP_SHA256)
        command = [TRACE, DEFAULT_ROM, page, pcs, "29", "9", "f", *keys.split(), "9"]
        output = subprocess.check_output(command, text=True, timeout=30)
        events = {pc: [] for pc in pcs.split(",")}
        for line in output.splitlines():
            location, *ops = line.split()
            self.assertEqual(location[:2], page.zfill(2))
            events[location[3:]].append(ops)
        return events

    def test_search_recovery(self):
        cases = [
            ("28 a 1a", lambda x: x + 2, 27, 0),
            ("2b 28 15", lambda x: x.ln() if x > 0 else None, 31, 4),
            (
                "36 2d 11 28 15 b 22",
                lambda x: (-x).sqrt() - 1 if x <= 0 else None,
                353,
                307,
            ),
        ]
        for eq, f, count, errors in cases:
            with self.subTest(eq=eq):
                ev = self.run_keys(
                    "39", "4692,46c7,43a3,432c", "2f 4 9 " + eq + " 9 30"
                )
                points = []
                search(f, points.append)
                self.assertEqual(len(points), count)
                self.assertEqual(len(ev["46c7"]), errors)
                self.assertEqual(len(ev["43a3"]), 1)
                self.assertEqual(points, [real(x[0]) for x in ev["4692"][:count]])
                self.assertEqual(points[-1], real(ev["432c"][-1][0]))
        pole = self.run_keys("39", "4692,46c7,45b1,45a2", "2f 4 9 22 d 28 b 1a 9 30")
        self.assertEqual(
            [real(r[0]) for r in pole["4692"][:3]], [0, D("-1e-7"), D("1e-7")]
        )
        self.assertEqual(len(pole["45b1"]), 110)
        self.assertEqual(pole["45a2"][0][6][:2], "99")

    def test_solver(self):
        for n, power in [(2, "2d"), (3, "e 12 3"), (8, "e 1c 3"), (10, "e 22 21 3")]:
            with self.subTest(exponent=n):
                ev = self.run_keys(
                    "39",
                    "43ec,4413,443c,4479,4547,455f,4569,4581,45dd,461b,4692",
                    f"2f 4 9 28 {power} b 1a 9 30",
                )

                def residual(x):
                    return subtract(integer_power(x, n), D(2))

                points, path = [], []
                pair = search(residual, points.append)
                self.assertEqual(points, [real(x[0]) for x in ev["4692"][:67]])
                root = bracketed(residual, *pair, path.append)
                self.assertEqual(len(ev["43ec"]), 1)
                if n == 2:
                    self.assertEqual(len(ev["4692"]), 73)
                    self.assertEqual(
                        [real(r[0]) for r in ev["4692"][65:67]],
                        [D(".8388608"), D("1.6777216")],
                    )
                self.assertEqual(len(ev["4413"]), len(path) + 1)
                self.assertEqual(
                    [int(r[8], 16) for r in ev["4479"]], list(range(len(path)))
                )
                self.assertEqual(
                    [(real(r[0]), real(r[1])) for r in ev["443c"][:-1]],
                    [(s.b, s.c) for s in path],
                )
                for pc in ("4569", "4581"):
                    self.assertEqual(
                        [real(r[0]) for r in ev[pc]], [s.trial for s in path]
                    )
                self.assertEqual(
                    len(ev["455f"]), sum(s.method == "secant" for s in path)
                )
                self.assertEqual(
                    len(ev["4547"]), sum(s.method in ("outside", "slow") for s in path)
                )
                self.assertEqual(real(ev["45dd"][-1][0]), 0)
                self.assertEqual(real(ev["443c"][-1][0]), root)
                self.assertEqual(len(ev["461b"]), 1)

    def test_normal(self):
        events = self.run_keys(
            "3a", "5eef,4979,54fd,5529,5545,4993", "36 17 1a 21 9 22 9 9 9 9"
        )
        self.assertEqual(len(events["5eef"]), 1)
        self.assertEqual(len(events["4979"]), 1)
        self.assertEqual([real(row[0]) for row in events["54fd"]], [1, 0])
        products = []
        for z, row in zip((1, 0), events["5545"], strict=True):
            q = dist.normal_tail(z, products.append)
            self.assertLessEqual(abs(real(row[0]) - q), D("1e-14"))
        self.assertEqual([real(row[0]) for row in events["5529"]], products)
        self.assertEqual(real(events["4993"][0][0]), D(".34134473991206"))

    def test_inv_normal(self):
        for digits, p in (
            ("1b", ".5"),
            ("24 1b", ".75"),
            ("22 1b", ".15"),
            ("22 23 14", ".149"),
            ("21 22", ".01"),
            ("21 21 1b", ".005"),
            ("14 14 14", ".999"),
        ):
            ev = self.run_keys(
                "3a", "5041,4f88,5017,5024,5054", f"36 17 12 19 {digits} 9 9 9 9"
            )
            self.assertEqual(real(ev["4f88"][0][0]), 1 - D(p))
            intermediate = []
            result = dist.inv_normal(p, lambda x, den: intermediate.append((x, den)))
            self.assertEqual(
                [
                    (real(x[0]), real(den[0]))
                    for x, den in zip(ev["5017"], ev["5024"], strict=True)
                ],
                intermediate,
            )
            self.assertEqual(real(ev["5054"][0][0]), result)

    def test_inv_student(self):
        ev = self.run_keys(
            "3a", "62cd,50f6,4d1d,5117,512e", "36 17 23 19 24 1b 9 22 21 9 9 9"
        )
        self.assertEqual(len(ev["62cd"]), 1)
        iterations, factors = [], []
        t = dist.inv_student(".75", 10, lambda x, step: iterations.append((x, step)))
        self.assertEqual(len(iterations), 4)
        for (x, step), start, end in zip(
            iterations, ev["50f6"], ev["5117"], strict=True
        ):
            dist.student_tail(x, 10, factors.append)
            self.assertAlmostEqual(float(real(start[0])), x, places=11)
            self.assertAlmostEqual(float(real(end[0])), step, places=11)
        for row, factor in zip(ev["4d1d"], factors, strict=True):
            self.assertAlmostEqual(float(real(row[0])), factor, places=11)
        self.assertAlmostEqual(float(real(ev["512e"][0][0])), t, places=11)

    def test_gamma_branches(self):
        for upper, x, pc in [("1c", 4, "4869"), ("22 21", 5, "4907")]:
            ev = self.run_keys(
                "3a",
                "473e,4849,4869,4907,494c,4754",
                f"36 17 1c 21 9 {upper} 9 22 21 9 9",
            )
            self.assertEqual(
                [(real(a), real(b)) for a, b, *_ in ev["4849"]], [(5, 0), (5, x)]
            )
            terms = []
            q = dist.gamma_tail(5, x, terms.append)
            for row, term in zip(ev[pc], terms, strict=True):
                self.assertAlmostEqual(float(real(row[0])), term, places=12)
            self.assertEqual(real(ev["494c"][0][0]), dist.log_gamma(5))
            self.assertAlmostEqual(float(real(ev["4754"][0][0])), q, places=12)
        ev = self.run_keys("3a", "4766,4376,43c5", "36 17 1b 22 9 1a 21 9 9")
        self.assertEqual([real(row[0]) for row in ev["4376"]], [D("10.5"), D(10)])
        self.assertEqual(
            [real(row[0]) for row in ev["43c5"]],
            [dist.log_gamma("10.5"), dist.log_gamma(10)],
        )

    def test_discrete(self):
        def menu(index, args):
            scan = dict(
                zip("0123456789.-", "21 22 1a 12 23 1b 13 24 1c 14 19 11".split())
            )
            fields = [" ".join(scan[c] for c in str(x)) for x in args]
            return "36 17 " + "1 " * index + "9 " + " 9 ".join(fields) + " 9 9"

        for index, f, params in [
            (10, dist.binomial, (10, 0.5)),
            (12, dist.poisson, (2,)),
            (14, dist.geometric, (0.5,)),
        ]:
            for cdf, k in [(False, 3), (True, 3.5), (True, -1), (False, 1.5)]:
                with self.subTest(index=index, cdf=cdf, k=k):
                    keys = menu(index + cdf, (*params, k))
                    ev = self.run_keys("2", "6a12,6a15", keys)
                    self.assertTrue(ev["6a12"])
                    if k == 1.5:
                        self.assertFalse(ev["6a15"])
                        continue
                    actual = float(real(ev["6a15"][0][0]))
                    self.assertAlmostEqual(
                        actual, f(*params, k, cumulative=cdf), delta=3e-13
                    )
            if index == 10:
                ev = self.run_keys("3a", "42db,4529", menu(index, (*params, 3)))
                self.assertEqual([real(r[0]) for r in ev["42db"]], [11, 4, 8])
                self.assertEqual(real(ev["4529"][0][0]), D("-.9311187105926"))
            if index == 12:
                ev = self.run_keys("3a", "4849", menu(13, (2, 3.5)))
                self.assertEqual([real(op) for op in ev["4849"][0][:2]], [4, 2])
        for index, args, expected in [
            (10, (10, 0, 0), 1),
            (11, (10, 0, 3), 1),
            (12, (0, 0), None),
            (13, (0, 0), None),
            (14, (0, 3), 0),
            (14, (1, 1), 1),
            (15, (0, 3), 0),
        ]:
            ev = self.run_keys("2", "6a12,6a15", menu(index, args))
            self.assertTrue(ev["6a12"])
            self.assertEqual(
                [real(r[0]) for r in ev["6a15"]], [] if expected is None else [expected]
            )

    def test_distribution_dispatch(self):
        # Select menu items 1 through G by position, avoiding alpha lock.
        cases = [
            ("0c", "441a", "22 9 9"),
            ("1a", "4979", "21 9 22 9 9"),
            ("20", "5041", "19 24 1b 9 9"),
            ("2a", "62cd", "19 24 1b 9 22 21"),
            ("08", "4766", "22 9 22 21"),
            ("18", "47bb", "21 9 22 9 22 21"),
            ("0a", "4999", "22 9 22 21"),
            ("16", "473e", "21 9 22 9 22 21"),
            ("1c", "4b30", "22 9 22 21 9 1b"),
            ("14", "4714", "21 9 22 9 22 21 9 1b"),
            ("0e", "4480", "22 21 9 19 1b 9 12"),
            ("10", "45f0", "22 21 9 19 1b 9 12"),
            ("02", "43c6", "1a 9 12"),
            ("00", "480f", "1a 9 12"),
            ("04", "46cc", "19 1b 9 12"),
            ("06", "445e", "19 1b 9 12"),
        ]
        for down, (selector, pc, args) in enumerate(cases):
            with self.subTest(position=down + 1):
                keys = "36 17 " + "1 " * down + "9 " + args + " 9 9"
                ev = self.run_keys("3a", "5eef,5ef9," + pc, keys)
                self.assertEqual([r[6][:2] for r in ev["5eef"]], [selector])
                self.assertEqual([r[9] for r in ev["5ef9"]], [pc])
                self.assertTrue(ev[pc])

    def test_sparse_table(self):
        # Y1=X², leave Y2 blank, Y3=X+1, then 2nd GRAPH (TABLE).
        keys = "35 f 28 2d 1 1 28 a 22 36 31"
        values = list(range(7))
        outputs = [x * x for x in values] + [x + 1 for x in values]
        names = ["035e10"] * 7 + ["035e12"] * 7
        build = self.run_keys("4", "62e5,63b5,63be", keys)
        self.assertTrue(build["62e5"] and build["63b5"])
        self.assertEqual([row[0][:6] for row in build["63be"][-2:]], names[::7])
        table = self.run_keys("5", "5f70,5f80,6205,6274,6277,62ba", keys)
        for pc in ("5f70", "5f80"):
            self.assertEqual([real(row[0]) for row in table[pc]], values)
        self.assertEqual([row[0][:6] for row in table["6205"]], names)
        self.assertEqual([real(row[0]) for row in table["6274"]], values * 2)
        self.assertEqual([real(row[0]) for row in table["6277"]], outputs)
        self.assertFalse(table["62ba"])
        call = self.run_keys("35", "7c7c,7db2,7db5,7e01", keys)
        self.assertEqual([real(row[0]) for row in call["7c7c"]], values * 2)
        self.assertEqual([row[0][:6] for row in call["7db2"]], names)
        self.assertEqual([real(row[0]) for row in call["7db5"]], outputs)
        self.assertFalse(call["7e01"])
        parser = self.run_keys("38", "5987,5992,62a3", keys)
        self.assertEqual([row[0][:6] for row in parser["5992"]], names)
        self.assertFalse(parser["5987"] or parser["62a3"])

    def test_rotations(self):
        # Catalog, S, 25 down, Enter inserts sinh( on 2.55MP.
        sinh = "36 21 2b " + "1 " * 25 + "9 "
        cases = [
            "26 " + x
            for x in (
                "22",
                "19 1b",
                "19 1a",
                "19 12",
                "19 22",
                "19 22 21 21 1a",
                "19 22 21 21 12",
                "19 21 22",
                "19 21 1b",
                "11 1a",
            )
        ]
        cases += ["26 19 " + "21 " * k + "1a" for k in range(2, 8)]
        cases += ["1e 12", "16 23", sinh + "19 1b", sinh + "19 21 1b"]
        for keys in cases:
            with self.subTest(keys=keys):
                events = self.run_keys("2", "74a4,74e6,752a,75c4,7617", keys)
                op = events["74a4"][0][0]
                model = rotate(
                    int(op[4:20]), int(op[2:4], 16), hyperbolic=keys.startswith(sinh)
                )
                (end,) = events["74e6"]
                digits = bytes.fromhex(end[4][4:20])
                self.assertEqual(tuple(digits[: len(model.digits)]), model.digits)
                self.assertEqual(int(end[0][4:20]), model.residual)
                self.assertEqual(int(events["752a"][0][1][4:20]), model.gain)
                states = tuple(
                    (int(a[4:20]), int(b[4:20])) for a, b, *_ in events["75c4"]
                )
                self.assertEqual(states, model.states)
                self.assertEqual(
                    tuple(int(r[0][2:4], 16) for r in events["75c4"]), model.exponents
                )
                flags = int(end[4][:2], 16)
                (result,) = events["7617"]
                self.assertEqual(
                    (real(result[0]), real(result[1])), model.outputs(flags)
                )

    def test_radian_reduction(self):
        scan = dict(zip("0123456789.-", "21 22 1a 12 23 1b 13 24 1c 14 19 11".split()))
        for value in (
            ".78539816339744",
            ".78539816339745",
            ".78539816339746",
            ".80000000000009",
            "1.5707963267949",
            "1.570796326795",
            "3.1415926535898",
            "6.2831853071796",
            "7",
            "10",
            "-4",
            ".000000001",
            "100000000000",
            "1000000000000",
        ):
            with self.subTest(value=value):
                events = self.run_keys(
                    "2", "735d,7367,7489,7617", "26 " + " ".join(scan[c] for c in value)
                )
                self.assertEqual(real(events["735d"][0][0]), D(value))
                if value == "1000000000000":
                    self.assertTrue(events["7367"])
                    self.assertFalse(events["7489"])
                    with self.assertRaises(ValueError):
                        sincos(value)
                    continue
                (entry,) = events["7489"]
                self.assertEqual(
                    (real(entry[0]), int(entry[6][:2], 16) & 11), reduce_radians(value)
                )
                (result,) = events["7617"]
                self.assertEqual((real(result[0]), real(result[1])), sincos(value))

    def test_power_boundary(self):
        for keys, n in [
            ("22", 1),
            ("14", 9),
            ("22 21", 10),
            ("12 1a", 32),
            ("14 14", 99),
            ("22 21 21", 100),
        ]:
            ev = self.run_keys("33", "6401,640a,6425", "1a e " + keys)
            self.assertEqual(len(ev["640a"]), int(n == 100))
            self.assertEqual(
                [int(r[6][:2]) for r in ev["6401"]],
                list(range(n - 1, 0, -1)) if n < 100 else [],
            )
            if n < 100:
                self.assertEqual(real(ev["6425"][0][0]), integer_power(2, n))

    def test_quadrature(self):
        for keys, a, b, f, expected in (
            ("22 3 1a 3 28 2d", 1, 2, lambda x: x * x, "2.3333333333334"),
            ("22 3 22 3 28 2d", 1, 1, lambda x: x * x, "0"),
            (
                "11 22 3 22 3 28 36 2f 12 19 22",
                -1,
                1,
                lambda x: D(x > D(".1")),
                ".90000418269756",
            ),
            (
                "11 22 3 22 3 22 d 1d 22 a 22 21 21 21 21 c 28 2d 15",
                -1,
                1,
                lambda x: 1 / (1 + 10000 * (x * x)),
                ".031134756985969",
            ),
            (
                "11 22 3 22 3 28 e 22 21 21 21 3",
                -1,
                1,
                lambda x: x**1000,
                ".0000086040852157114",
            ),
            ("22 3 11 22 3 28 2d", 1, -1, lambda x: x * x, "-.66666666666667"),
            (
                "11 22 3 22 3 28 e 12 1a 3",
                -1,
                1,
                lambda x: integer_power(x, 32),
                ".060606060606062",
            ),
            (
                "21 3 22 3 26 22 21 21 c 28 15",
                0,
                1,
                lambda x: sincos(100 * x)[0],
                ".0013768112771500",
            ),
        ):
            events = self.run_keys(
                "7", "6642,665d,661e,6621,6579,6481,6496", "2f 14 " + keys + " 3 28"
            )
            panels, points = [], []

            def record(x):
                points.append(x)
                return f(x)

            result = integrate(record, a, b, trace=panels.append)
            self.assertEqual([real(row[0]) for row in events["6642"]], points)
            self.assertEqual(real(events["6579"][0][0]), D(expected))
            returned = [real(r[0]) for r in events["665d"]]
            if expected in (".060606060606062", ".0013768112771500"):
                self.assertEqual(returned, [f(x) for x in points])
                self.assertEqual(
                    [(real(r[0]), real(r[1])) for r in events["661e"]],
                    [(p.gauss, p.kronrod) for p in panels],
                )
            if expected == ".060606060606062":
                squared = points
                for _ in range(5):
                    squared = [integer_power(x, 2) for x in squared]
                self.assertEqual(
                    sum(x == y for x, y in zip(squared, returned, strict=True)), 13
                )
            if expected == ".031134756985969":
                # A queued child coexists with an unprocessed parent.
                third = events["6481"][2]
                self.assertEqual(third[5][:6], "020001")
                self.assertEqual(real(third[1]), 3)
                self.assertEqual(real(events["6496"][2][0]), D("3.3333333193667e-6"))
            if expected == ".0000086040852157114":
                self.assertEqual(sum(not real(r[0]) for r in events["665d"]), 9)
                self.assertGreater(abs(result - D(2) / 1001), D(".0019"))
            self.assertEqual(result, D(expected))
            for panel, pair, diff in zip(
                panels, events["661e"], events["6621"], strict=True
            ):
                for value, op in zip(
                    (panel.gauss, panel.kronrod, panel.error), (*pair[:2], diff[0])
                ):
                    self.assertLess(abs(value - real(op)), D("5e-14"))

    def test_integrand_errors(self):
        # Overflow on 1.5^1000 and a nonreal logarithm at -1.5.
        for fields, code in [
            ("22 3 1a 3 28 e 22 21 21 21 3", "81"),
            ("11 1a 3 11 22 3 2b 28 15", "87"),
        ]:
            ev = self.run_keys("7", "6642,6669,6579", "2f 14 " + fields + " 3 28")
            self.assertEqual(len(ev["6642"]), 1)
            self.assertEqual([r[6][:2] for r in ev["6669"]], [code])
            self.assertFalse(ev["6579"])

    def test_singularities(self):
        for lower, count, exhausted in (("11 22", 1, False), ("21", 73 * 15, True)):
            keys = "2f 14 " + lower + " 3 22 3 22 d 28 3 28"
            events = self.run_keys("7", "6642,6412,6669,6579", keys)
            self.assertEqual(len(events["6642"]), count)
            self.assertEqual(bool(events["6412"]), exhausted)
            self.assertEqual(len(events["6669"]), 1)
            self.assertFalse(events["6579"])
