def soft_limit(x, gain=1.0, compression=0.1):
    return gain * x / (1.0 + compression * abs(x))
