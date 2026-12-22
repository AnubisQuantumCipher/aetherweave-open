"""Pure rule functions (health, career, social, consequence, etc.)."""
from __future__ import annotations

from aetherweave.models.relationships import (
    apply_decay_without_interaction,
    count_dunbar_layers,
)

from .career_rules import compute_performance_and_outcome
from .health_rules import apply_aging_and_lifestyle
from .income import mincer_annual_income, tick_finances
from .inheritance import blend_traits, inherit_dynastic_wealth, inherit_reputation
from .mortality import (
    compute_lifestyle_hazard_ratio,
    mortality_probability,
    resolve_cause,
)
from .rules_aspirations import achievement_threshold, progress_step
from .rules_crime import caught_probability, recidivism_probability, sentence_years
from .rules_economy_macro import (
    asset_shock_factor,
    boom_multiplier,
    recession_probability,
)
from .rules_education import (
    admission_probability,
    degree_income_multiplier,
    school_stage_for_age,
)
from .rules_fame_dynamics import decay_step, fame_to_income_multiplier, viral_boost
from .rules_grief import compounding_grief_factor, grief_intensity_at
from .rules_hobbies import engagement_drift, stress_relief_for_hobby
from .rules_religion import observance_probability, resilience_bonus
from .rules_substance import severity_step, withdrawal_relief
from .rules_travel import opportunity_delta, relocation_cost_factor
from .skills import skill_to_promotion_probability, tick_skill_exponential

__all__ = [
    "achievement_threshold",
    "admission_probability",
    "apply_aging_and_lifestyle",
    "apply_decay_without_interaction",
    "asset_shock_factor",
    "blend_traits",
    "boom_multiplier",
    "caught_probability",
    "compounding_grief_factor",
    "compute_lifestyle_hazard_ratio",
    "compute_performance_and_outcome",
    "count_dunbar_layers",
    "decay_step",
    "degree_income_multiplier",
    "engagement_drift",
    "fame_to_income_multiplier",
    "grief_intensity_at",
    "inherit_dynastic_wealth",
    "inherit_reputation",
    "mincer_annual_income",
    "mortality_probability",
    "observance_probability",
    "opportunity_delta",
    "progress_step",
    "recession_probability",
    "recidivism_probability",
    "relocation_cost_factor",
    "resilience_bonus",
    "resolve_cause",
    "school_stage_for_age",
    "sentence_years",
    "severity_step",
    "skill_to_promotion_probability",
    "stress_relief_for_hobby",
    "tick_finances",
    "tick_skill_exponential",
    "viral_boost",
    "withdrawal_relief",
]
