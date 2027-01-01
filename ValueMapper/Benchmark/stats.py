"""The rule for "as fast as the fastest" (SG-601, #235). Fixed before measuring.

Each independent round gives one ratio of the mapper's mean to the other mapper's mean, so that
machine drift between rounds cancels. The 90% confidence interval of the geometric mean ratio
(two one-sided tests at 95%) is compared with a 3% equivalence margin:

    equivalent    the interval lies within [1/1.03, 1.03]
    faster        the interval lies wholly below 1
    slower        the interval lies wholly above 1
    inconclusive  anything else

Only "faster" and "equivalent" meet the performance target. At least 3 rounds are needed to
compute an interval; a checkpoint claim needs 5.
"""
import math
import statistics

MARGIN = 1.03
# One-sided 95% Student t quantiles by degrees of freedom
_T = {2: 2.920, 3: 2.353, 4: 2.132, 5: 2.015, 6: 1.943, 7: 1.895, 8: 1.860, 9: 1.833}


def interval(mine, other):
    """(ratio, low, high) of paired per-round means."""
    if len(mine) != len(other) or len(mine) < 3:
        raise ValueError("need the same three or more rounds for both")
    logs = [math.log(a / b) for a, b in zip(mine, other)]
    mean = statistics.fmean(logs)
    # Beyond the table, the df=9 value is slightly conservative
    half = _T.get(len(logs) - 1, 1.833) * statistics.stdev(logs) / math.sqrt(len(logs))
    return math.exp(mean), math.exp(mean - half), math.exp(mean + half)


def verdict(mine, other):
    _, low, high = interval(mine, other)
    if low >= 1 / MARGIN and high <= MARGIN:
        return "equivalent"
    if high < 1:
        return "faster"
    if low > 1:
        return "slower"
    return "inconclusive"
