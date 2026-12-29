"""Computes the reference values of the loss and its Wilson interval.

The host tests compare `bolis.record` with the values that this script writes,
so the script imports nothing from `bolis`. The interval comes from
`proportion_confint` of statsmodels, and the ratio comes from `fractions`.

statsmodels takes the share outside the interval, `alpha`, and no z value. Its
default of 0.05 gives z = 1.959964. Bolis uses z = 1.96 (docs/design.md,
section 7), so the script passes the `alpha` that belongs to 1.96. The method
"wilson" of statsmodels applies no continuity correction.

The script is a developer tool. It sits outside `src`, so no wheel carries it.
The host package does not depend on statsmodels. Install statsmodels in an
environment of its own, and run the script there.
"""

from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path
from statistics import NormalDist

# The environment of the host package holds no statsmodels, so mypy finds none.
import statsmodels  # type: ignore[import-not-found]
from statsmodels.stats.proportion import (  # type: ignore[import-not-found]
    proportion_confint,
)

# The z value that docs/design.md states for the interval of a loss.
Z = 1.96

METHOD = "wilson"

DEFAULT_OUT = Path(__file__).parents[1] / "tests" / "data" / "loss-reference.json"

# Every loss count of the totals 1 to 5.
SHORT_TOTALS = range(1, 6)

# The loss counts of each longer total. 2000 and 1998 are the packets of a pass
# whose message takes 1 or 2 packets, and 3 packets. 666 is the messages of the
# latter. 1000000 packets are more than any pass sends.
LONG_TOTALS: dict[int, tuple[int, ...]] = {
    666: (0, 11, 333, 665, 666),
    1998: (0, 1, 3, 13, 100, 999, 1997, 1998),
    2000: (0, 1, 3, 13, 100, 1000, 1999, 2000),
    1_000_000: (0, 1, 6500, 50_000, 500_000, 999_999, 1_000_000),
}


def build_case(lost: int, total: int) -> dict[str, int | float]:
    """Computes the reference values of one loss count.

    Args:
        lost: The count that failed, 0 to total.
        total: The count that the share divides, 1 or more.

    Returns:
        The two counts, the ratio, and the two bounds of its interval.
    """
    alpha = 2.0 * NormalDist().cdf(-Z)
    low, high = proportion_confint(lost, total, alpha=alpha, method=METHOD)
    return {
        "lost": lost,
        "total": total,
        "ratio": float(Fraction(lost, total)),
        "low": float(low),
        "high": float(high),
    }


def main() -> int:
    """Writes the fixture.

    Returns:
        The exit status, 0.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    counts = [(lost, total) for total in SHORT_TOTALS for lost in range(total + 1)]
    counts += [(lost, total) for total, row in LONG_TOTALS.items() for lost in row]
    document = {
        "source": f"statsmodels {statsmodels.__version__}",
        "method": METHOD,
        "z": Z,
        "cases": [build_case(lost, total) for lost, total in counts],
    }
    args.out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(f"{len(counts)} cases in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
