"""Causal persistence and bounded trend; no preview in control."""
from collections import deque
HORIZONS=(50,100,250,500,1000)
class Predictor:
    def __init__(self,rate_limit=3000):self.history=deque(maxlen=5);self.rate_limit=rate_limit
    def update(self,t,d):
        if self.history and t<=self.history[-1][0]:raise ValueError('forecast chronology')
        self.history.append((t,d));t0,d0=self.history[0];rate=(d-d0)/((t-t0)/1e9) if t>t0 else 0.
        rate=max(-self.rate_limit,min(self.rate_limit,rate))
        return {str(h):{'persistence':d,'trend':d+rate*h/1000} for h in HORIZONS}
