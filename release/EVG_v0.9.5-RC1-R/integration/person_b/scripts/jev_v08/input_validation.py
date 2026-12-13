
"""Validate JEV inputs without silently modifying observations."""

import math

try:
    from parameter_config import (
        PLANT_DOMAINS,
        GUARDIAN_LIMITS,
        GUARDIAN_SOC_DOMAIN,
    )
except ModuleNotFoundError:
    from scripts.jev_v08.parameter_config import (
        PLANT_DOMAINS,
        GUARDIAN_LIMITS,
        GUARDIAN_SOC_DOMAIN,
    )

REQUIRED_INPUTS = ("request_f", "request_r", "soc", "temp")


def validate_inputs(request_f, request_r, soc, temp):
    raw_values = {
        "request_f": request_f,
        "request_r": request_r,
        "soc": soc,
        "temp": temp,
    }

    report = {
        "numerically_valid": True,
        "plant_domain_valid": True,
        "guardian_input_valid": True,
        "advisory_usable": True,
        "values": {},
        "errors": [],
        "warnings": [],
        "interventions": [],
        "fields": {},
    }

    # First check whether every input is present, numeric and finite.
    for name, raw_value in raw_values.items():
        field = {
            
            "numeric_valid": False,
            "plant_domain_valid": None,
            "guardian_input_valid": None,
            "intervention_required": False,
        }
        report["fields"][name] = field

        if raw_value is None:
            report["errors"].append(f"{name} is missing")
            report["numerically_valid"] = False
            report["fields"][name] = field
            continue

        try:
            value = float(raw_value)
        except (ValueError, TypeError):
            report["errors"].append(f"{name} is not numeric")
            report["numerically_valid"] = False
            report["fields"][name] = field
            continue

        if not math.isfinite(value):
            report["errors"].append(f"{name} must be finite")
            report["numerically_valid"] = False
            report["fields"][name] = field
            continue

        field["numeric_valid"] = True
        report["values"][name] = value

        # Check whether the observation is inside the plant model domain.
        lower, upper = PLANT_DOMAINS[name]

        inside_plant_domain = (
            (lower is None or value >= lower)
            and (upper is None or value <= upper)
        )

        field["plant_domain_valid"] = inside_plant_domain

        if not inside_plant_domain:
            report["plant_domain_valid"] = False
            report["warnings"].append(
                f"{name} is outside the plant model domain"
            )

        # Check the Guardian's separate SOC input-validity range.
        if name == "soc":
            soc_min, soc_max = GUARDIAN_SOC_DOMAIN
            guardian_soc_valid = soc_min <= value <= soc_max
            field["guardian_input_valid"] = guardian_soc_valid

            if not guardian_soc_valid:
                report["guardian_input_valid"] = False
                report["errors"].append(
                    "soc must be between 0.0 and 1.0"
                )

    # Do not evaluate operational thresholds if an input is unusable.
    if report["numerically_valid"]:
        values = report["values"]

        # Guardian torque limits restrict excessive demand; they do not
        # make a finite torque observation invalid.
        for name in ("request_f", "request_r"):
            if abs(values[name]) > GUARDIAN_LIMITS[name]:
                report["fields"][name]["intervention_required"] = True
                report["interventions"].append(
                    f"{name} exceeds the Guardian torque limit"
                )

        # SOC intervention thresholds are inclusive.
        if (
            values["soc"] <= GUARDIAN_LIMITS["soc_low"]
            or values["soc"] >= GUARDIAN_LIMITS["soc_high"]
        ):
            report["fields"]["soc"]["intervention_required"] = True
            report["interventions"].append(
                "SOC is at or beyond a Guardian inhibition threshold"
            )

        # Temperature at or above 60°C requires intervention.
        if values["temp"] >= GUARDIAN_LIMITS["temp_high"]:
            report["fields"]["temp"]["intervention_required"] = True
            report["interventions"].append(
                "Battery temperature is at or above the Guardian threshold"
            )

    # Advisory use requires numerical validity, supported plant inputs,
    # and valid Guardian input domains.
    report["advisory_usable"] = (
        report["numerically_valid"]
        and report["plant_domain_valid"]
        and report["guardian_input_valid"]
    )

    if not report["numerically_valid"]:
        report["values"] = None

    # Backward-compatible status: retains the previous basic input-validity meaning.
    report["valid"] = (
    report["numerically_valid"]
    and report["guardian_input_valid"]
    )
    return report
