import random


def backoff_seconds(base, retry_number):
    """Sample a delay between 75% and 100% of the exponential ceiling."""
    return base * (2**retry_number) * random.uniform(0.75, 1.0)
