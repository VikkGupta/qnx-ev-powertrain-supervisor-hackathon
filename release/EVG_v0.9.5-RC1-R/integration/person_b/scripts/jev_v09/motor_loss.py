"""Parameterised motor/inverter loss model for the v0.9 JEV advisor.

This module models only the combined motor-plus-inverter conversion loss at
its DC boundary. Gear losses, battery internal losses, and auxiliary loads are
separate accounting terms and must not be folded into this model.

The initial quadratic equation is a synthetic, replaceable model contract:

    P_loss = a*T**2 + b*abs(omega) + c*omega**2 + d
    P_mech = T*omega
    P_dc   = P_mech + P_loss

Positive P_dc means power drawn from the DC bus; negative P_dc means power
returned to the DC bus. Loss remains non-negative in both directions.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real


MODEL_VERSION = "quadratic_motor_inverter_loss_v1"


@dataclass(frozen=True, slots=True)
class MotorLossParameters:
    """Immutable coefficients and provenance for one motor's loss model.

    Coefficient units:
      - a_w_per_nm2: W / Nm^2
      - b_w_per_rad_s: W / (rad/s)
      - c_w_per_rad_s2: W / (rad/s)^2
      - d_w: W

    ``parameter_set_id`` and ``provenance`` are mandatory so synthetic or
    provisional values cannot silently look like calibrated vehicle data.
    All coefficients must be finite and non-negative, which guarantees a
    non-negative loss for every finite torque and angular speed.
    """

    a_w_per_nm2: float
    b_w_per_rad_s: float
    c_w_per_rad_s2: float
    d_w: float
    parameter_set_id: str
    provenance: str

    def __post_init__(self) -> None:
        coefficient_fields = (
            "a_w_per_nm2",
            "b_w_per_rad_s",
            "c_w_per_rad_s2",
            "d_w",
        )
        for field_name in coefficient_fields:
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, Real):
                raise TypeError(f"{field_name} must be a real number")
            try:
                finite_value = float(value)
            except OverflowError as exc:
                raise ValueError(
                    f"{field_name} must be finite and representable as a float"
                ) from exc
            if not math.isfinite(finite_value):
                raise ValueError(f"{field_name} must be finite")
            if value < 0:
                raise ValueError(f"{field_name} must be non-negative")

        if not isinstance(self.parameter_set_id, str) or not self.parameter_set_id.strip():
            raise ValueError("parameter_set_id must be a non-empty string")
        if not isinstance(self.provenance, str) or not self.provenance.strip():
            raise ValueError("provenance must be a non-empty string")


@dataclass(frozen=True, slots=True)
class MotorLossEvaluation:
    """Signed power result at the motor/inverter DC boundary.

    ``operation`` describes the mechanical operating direction from the sign
    of ``mechanical_power_w``; it does not describe the sign of DC-bus power.
    At low-speed regeneration, conversion losses can exceed recovered
    mechanical power, so ``dc_power_w`` can still be positive.
    """

    mechanical_power_w: float
    loss_power_w: float
    dc_power_w: float
    operation: str
    parameter_set_id: str
    model_version: str = MODEL_VERSION


class MotorLossModel:
    """Evaluate one motor's mechanical power, conversion loss, and DC power.

    The object represents one motor (for example, front or rear). Instantiate
    separate models with separate parameter sets when the motors differ.
    This class does not apply torque limits, speed limits, gear efficiency,
    battery feasibility, or Guardian policy; those belong to other layers.
    """

    def __init__(self, parameters: MotorLossParameters) -> None:
        if not isinstance(parameters, MotorLossParameters):
            raise TypeError("parameters must be a MotorLossParameters instance")
        self._parameters = parameters

    @property
    def parameters(self) -> MotorLossParameters:
        """Return this model's immutable parameter set."""
        return self._parameters

    @staticmethod
    def _finite_real(value: object, field_name: str) -> float:
        if isinstance(value, bool) or not isinstance(value, Real):
            raise TypeError(f"{field_name} must be a real number")
        try:
            converted = float(value)
        except OverflowError as exc:
            raise ValueError(
                f"{field_name} must be finite and representable as a float"
            ) from exc
        if not math.isfinite(converted):
            raise ValueError(f"{field_name} must be finite")
        return converted

    def evaluate(
        self,
        torque_nm: float,
        angular_speed_rad_s: float,
    ) -> MotorLossEvaluation:
        """Evaluate signed shaft torque and angular speed.

        Sign convention is derived from ``P_mech = torque * angular_speed``:
        positive is motoring, negative is regeneration, and zero is zero
        mechanical power. In particular, zero torque at non-zero speed still
        incurs speed-dependent and constant losses; it is not short-circuited
        to zero loss.
        """
        torque = self._finite_real(torque_nm, "torque_nm")
        omega = self._finite_real(angular_speed_rad_s, "angular_speed_rad_s")
        params = self._parameters

        mechanical_power = torque * omega
        loss_power = (
            params.a_w_per_nm2 * torque * torque
            + params.b_w_per_rad_s * abs(omega)
            + params.c_w_per_rad_s2 * omega * omega
            + params.d_w
        )
        dc_power = mechanical_power + loss_power

        if not all(math.isfinite(value) for value in (mechanical_power, loss_power, dc_power)):
            raise ValueError("computed motor power is outside the finite numeric range")
        if loss_power < 0:
            # Defensive assertion: validated non-negative coefficients should
            # make this impossible for finite inputs.
            raise ArithmeticError("motor loss model produced negative loss")

        if mechanical_power > 0:
            operation = "motoring"
        elif mechanical_power < 0:
            operation = "regeneration"
        else:
            operation = "zero_mechanical_power"

        return MotorLossEvaluation(
            mechanical_power_w=mechanical_power,
            loss_power_w=loss_power,
            dc_power_w=dc_power,
            operation=operation,
            parameter_set_id=params.parameter_set_id,
        )