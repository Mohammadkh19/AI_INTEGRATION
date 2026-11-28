from datetime import datetime


class Clock:
    """Wall clock that tests can freeze."""

    def __init__(self, fixed=None):
        self.fixed = fixed

    def now(self):
        return self.fixed or datetime.now()
