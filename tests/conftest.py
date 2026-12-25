import os

os.environ.setdefault("RATE_PER_MIN", "0")          # the tests send more in a minute than a visitor may; test_guard.py sets its own limit
