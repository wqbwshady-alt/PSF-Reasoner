"""Stop rule-based or model text from inventing binding free energies.

Local interaction scores and sandboxed external outputs may report their own
numbers. A drafted claim may repeat a number only when that number is already
in the physical evidence. Other kcal/mol or ΔΔG figures are removed.
"""

from __future__ import annotations

import re

from psf_reasoner.schemas.common import Claim
from psf_reasoner.schemas.evidence import PhysicalEvidence

_ENERGY_PATTERN = re.compile(
    r"(?:ΔΔG|ddG|delta[- ]delta[- ]G|binding free energy)"
    r"\s*(?:=|of|is|:)?\s*-?\d+(?:\.\d+)?"
    r"(?:\s*(?:kcal/mol|kcal|kJ/mol))?"
    r"|-?\d+(?:\.\d+)?\s*(?:kcal/mol|kJ/mol)",
    re.IGNORECASE,
)
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")

REDACTION = "[numeric binding free energy removed: not present in physical evidence]"
REDACTION_LIMITATION = (
    "A numeric binding free energy was removed from the drafted text because "
    "it was not present in the physical evidence. Local scores and external "
    "predictor outputs are not PSF binding free energies."
)


def allowed_energy_values(evidence: tuple[PhysicalEvidence, ...]) -> set[float]:
    """Numbers that drafted text may repeat because the evidence already states them."""
    allowed: set[float] = set()
    for item in evidence:
        measurement = item.measurement
        if measurement is None or measurement.value is None:
            continue
        unit = (measurement.unit or "").lower()
        external = item.external_predictor is not None
        if external or "kcal" in unit or "kj" in unit or "energy" in (measurement.name or "").lower():
            allowed.add(float(measurement.value))
            if measurement.reference_value is not None:
                allowed.add(float(measurement.reference_value))
    return allowed


def scrub_invented_binding_energies(text: str, allowed_values: set[float]) -> str:
    def replace(match: re.Match[str]) -> str:
        numbers = [float(value) for value in _NUMBER.findall(match.group(0))]
        if numbers and all(_close(number, allowed_values) for number in numbers):
            return match.group(0)
        return REDACTION

    return _ENERGY_PATTERN.sub(replace, text)


def scrub_claim[T: Claim](claim: T, evidence: tuple[PhysicalEvidence, ...]) -> T:
    allowed = allowed_energy_values(evidence)
    title = scrub_invented_binding_energies(claim.title, allowed)
    description = scrub_invented_binding_energies(claim.description, allowed)
    if title == claim.title and description == claim.description:
        return claim
    limitations = claim.limitations
    if REDACTION_LIMITATION not in limitations:
        limitations = (*limitations, REDACTION_LIMITATION)
    return claim.model_copy(
        update={"title": title, "description": description, "limitations": limitations}
    )


def _close(number: float, allowed: set[float], tolerance: float = 1e-6) -> bool:
    return any(abs(number - value) <= tolerance for value in allowed)
