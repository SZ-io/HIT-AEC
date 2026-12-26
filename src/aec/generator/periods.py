"""The one place that splits the history by time. The attacks and the saved dataset both use it."""

PERIOD_ENDS = (0.6, 0.8, 1)  # the first 60% of the history, the next 20% and the last 20%


def period_end_times(logins):
    """Return the time at which each period ends. The logins must be in time order."""
    first, last = logins[0].timestamp, logins[-1].timestamp
    return [first + (last - first) * end for end in PERIOD_ENDS]
