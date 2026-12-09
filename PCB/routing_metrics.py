"""Native KiCad routing coordinates used by the optimizer and first-article check."""
from math import gcd

BASELINE_70_STRADDLE = "8c86e39031f0bbd0286a7836b7fc3ad1cb41686d4b2aea820516bb86e1db0a3a"


def line_interval(a, b):
    """Canonical integer line and projected endpoints for two native nm coordinates."""
    a, b = sorted((a, b))
    dx, dy = b[0] - a[0], b[1] - a[1]
    steps = gcd(dx, dy)
    if not steps:
        return None
    ux, uy = dx // steps, dy // steps
    return (ux, uy, ux * a[1] - uy * a[0]), (ux * a[0] + uy * a[1], ux * b[0] + uy * b[1])
