
"""Central parameter configuration for the JEV v0.8 reference pipeline."""

# Supported plant-model input domains (inclusive).
PLANT_DOMAINS = {
    "request_f": (None, None),  # Any finite signed torque demand (Nm).
    "request_r": (None, None),  # Any finite signed torque demand (Nm).
    "soc": (0.05, 0.95),         # Battery state of charge (fraction).
    "temp": (-40.0, 120.0),      # Battery temperature (°C).
}

# Guardian intervention thresholds.
GUARDIAN_LIMITS = {
    "request_f": 150.0,  # Front torque magnitude limit (Nm).
    "request_r": 180.0,  # Rear torque magnitude limit (Nm).
    "soc_low": 0.10,
    "soc_high": 0.95,
    "temp_high": 60.0,
}

# Guardian's basic SOC input-validity range.
GUARDIAN_SOC_DOMAIN = (0.0, 1.0)
