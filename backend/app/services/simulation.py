"""In-memory environment controls; persisted appliance state is the source of truth."""
import random

class Simulator:
    def __init__(self):
        self.base_watts = 500.0
        self.overrides = {}

    def advance(self):
        self.base_watts = max(200, min(2000, self.base_watts + random.uniform(-100, 100)))

    def read(self, user_id):
        return self.overrides.get(user_id, self.base_watts)

simulator = Simulator()
