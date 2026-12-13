
"""Feature extraction for the initial JEV advisory pipeline."""

# Current Guardian prototype thresholds.
SOC_LOWER_LIMIT = 0.10
TEMPERATURE_LIMIT_C = 60.0


def extract_features(
    request_f,
    request_r,
    soc,
    temp,
    soc_lower_limit=SOC_LOWER_LIMIT,
    temperature_limit_c=TEMPERATURE_LIMIT_C,
):
    """Extract derived features from the four approved JEV inputs."""

    # Preserve the original signed torque requests.
    front_torque = float(request_f)
    rear_torque = float(request_r)
    battery_soc = float(soc)
    battery_temp = float(temp)

    # Calculate the absolute torque demand of each motor.
    front_abs = abs(front_torque)
    rear_abs = abs(rear_torque)

    # Calculate the combined absolute torque demand.
    total_abs = front_abs + rear_abs

    # Calculate front torque share, avoiding division by zero.
    if total_abs > 0:
        front_share = front_abs / total_abs
    else:
        front_share = 0.0

    # Calculate distance from the current Guardian thresholds.
    soc_margin = battery_soc - soc_lower_limit
    temperature_margin = temperature_limit_c - battery_temp

    return {
        "request_f": front_torque,
        "request_r": rear_torque,
        "soc": battery_soc,
        "temp": battery_temp,
        "front_demand_abs": front_abs,
        "rear_demand_abs": rear_abs,
        "total_demand_abs": total_abs,
        "front_torque_share": front_share,
        "soc_lower_margin": soc_margin,
        "temperature_margin": temperature_margin,
    }
