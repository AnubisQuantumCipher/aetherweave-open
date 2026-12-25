"""Composable same-year personal decisions with checked time and money.

A bounded activity session is not a fictional calendar day or another year's
salary. The model owns every effect. Free-form intent is translated to the
public typed catalog by the client; narration cannot create facts.
"""
from __future__ import annotations

from . import personal_contracts as contracts, rental, reading_hour as reading
from . import life_extensions as extensions
import hashlib
import json
import math
import unicodedata
from collections import Counter
from typing import Any

from aetherweave.agents.career_catalog_agent import load_occupation_catalog
from aetherweave.agents.hobbies_agent import load_hobby_catalog
from aetherweave.agents.skill_ladder_agent import load_skills_catalog
from aetherweave.models import WorldState
from aetherweave.models.career import CareerEvent, Occupation
from aetherweave.models.hobbies import Hobby
from aetherweave.models.money import MAX_CENTS, verify_transition as verify_money
from aetherweave.models.skill_progress import SkillProgress
from aetherweave.models.state import Event, Memory
from aetherweave.simulation.life_context import derive_life_context
from aetherweave.simulation.rules.skills import tick_skill_exponential

ORIGIN = "rule:everyday_agency"
ACTION = "everyday_agency_decide"
MAX_EVENTS = 20_000
MAX_PLANS = 24
MAX_YEAR_MINUTES = 9_600
MAX_PLAN_MINUTES = 480
MAX_BUDGET = 100_000_000
MAX_GIFT_CENTS = 1_000_000
MAX_GIFT_CONTACTS = 64
MAX_SKILLS = 8
MAX_HOBBIES = 3
MAX_APPLICATIONS = 3

# Fictional fixed prices, not current market quotations. Durable assets credit
# the existing aggregate balance at a conservative initial valuation. A home
# purchase does not relocate the character, establish tenancy or prove title.
# (display label, cash cost cents, asset field, asset initial value cents)
ASSETS = {
    "exercise_equipment": ("Exercise equipment", 45_000, "depreciating_assets", 36_000),
    "laptop": ("Laptop", 100_000, "depreciating_assets", 80_000),
    "used_car": ("Used car", 900_000, "depreciating_assets", 765_000),
    "starter_home": ("Starter home", 8_000_000, "real_estate_value", 7_600_000),
}
# The existing world has no professional licensing or specialist degree
# credential model. Do not invent a license or imply eligibility from income.
LICENSE_REQUIRED = frozenset({
    "doctor", "lawyer", "nurse", "electrician", "pilot", "dentist", "paramedic",
    "social_worker", "architect", "real_estate_agent", "financial_advisor",
    "teacher",
})
# Minimum broad capital and skill/education evidence for jobs with modeled
# prerequisites. Other catalog occupations remain openly license-blocked.
REQUIREMENTS = {
    "software_engineer": (40., "programming", 4., 12),
    "chef": (25., "cooking", 3., 0),
    "accountant": (45., "general", 3., 16),
    "mechanic": (30., "craft", 3., 0),
    "journalist": (35., "writing", 3., 12),
    "professor": (65., "research", 5., 20),
    "salesperson": (25., "negotiation", 1., 0),
    "designer": (35., "painting", 3., 0),
    "librarian": (35., "general", 2., 16),
    "scientist": (60., "research", 5., 18),
    "manager": (55., "negotiation", 3., 12),
    "farmer": (25., "gardening", 1., 0),
    "marketing_manager": (55., "public_speaking", 3., 12),
}
SECTORS = {
    "education": "academia", "hospitality": "service", "legal": "service",
    "public_safety": "service", "transportation": "service", "media": "arts",
    "science": "academia", "sales": "service", "design": "arts",
    "government": "service", "agriculture": "trades", "real_estate": "finance",
    "marketing": "service",
}
KINDS = frozenset({"exercise", "rest", "practice", "hobby", "study",
                   "buy_asset", "repay_debt", "apply_job", "work", "budget", "gift_support", "recreation"})
SUBJECT_FREE = frozenset({"exercise", "rest", "study", "repay_debt", "work", "budget"})
MONEY_KINDS = frozenset({"buy_asset", "repay_debt", "gift_support"})
CATEGORY = {
    "exercise": "health", "rest": "health", "practice": "decision",
    "hobby": "decision", "study": "decision", "buy_asset": "decision",
    "repay_debt": "decision", "apply_job": "career", "work": "career",
    "budget": "decision", "gift_support": "social", "recreation": "decision",
}
# A step records its own exact effects; only the summary consumes the plan
# count/time ledger. Signed admission and live replay additionally validate
# the entire resulting world, rather than trusting the event's prose.
METRICS = {
    "exercise": {"vitality_delta", "stress_delta"},
    "rest": {"stress_delta", "stability_delta"},
    "practice": {"skill_delta", "stress_delta"},
    "hobby": {"engagement_delta", "stress_delta"},
    "study": {"capital_delta", "stress_delta"},
    "buy_asset": {"asset_value_delta_cents"},
    "repay_debt": {"debt_delta_cents"},
    "apply_job": {"accepted", "salary_quote_cents", "stress_delta"},
    "work": {"performance_delta", "capital_delta", "stress_delta"},
    "budget": {"stability_priority_delta"},
    "gift_support": {"recipient_delta_cents"},
    "recreation": {"stress_delta"},
}
BOUNDS = {
    "vitality_delta": (0., .7), "stress_delta": (-.032, .032),
    "stability_delta": (0., .8), "skill_delta": (0., .4),
    "engagement_delta": (0., .2), "capital_delta": (0., .4),
    "asset_value_delta_cents": (0., MAX_BUDGET),
    "debt_delta_cents": (-MAX_BUDGET, 0.), "accepted": (0., 1.),
    "salary_quote_cents": (0., 30_000_000), "performance_delta": (0., .04),
    "stability_priority_delta": (0., .02), "recipient_delta_cents": (1., MAX_GIFT_CENTS),
}


KINDS |= {reading.KIND}
CATEGORY[reading.KIND] = "decision"
METRICS[reading.KIND] = {"stress_delta"}
KINDS |= contracts.RULES.keys()
MONEY_KINDS |= contracts.RULES.keys()
CATEGORY.update({k:v[1] for k,v in contracts.RULES.items()})
METRICS.update({k:v[4] for k,v in contracts.RULES.items()})
BOUNDS.update(contracts.BOUNDS)


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False)


def _digest(value: Any) -> str:
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _skills():
    return {e.id: e for e in load_skills_catalog()}


def _hobbies():
    return {e.id: e for e in load_hobby_catalog()}


def _jobs():
    return {e.id: e for e in load_occupation_catalog()}


def _recreation_label(subject: str) -> bool:
    # Plain inert display label, not a command, URL, markup, multi-line
    # instruction, or catalog-backed simulation of a distinct activity.
    return (1<=len(subject)<=60 and subject.strip()==subject and "  " not in subject
            and unicodedata.normalize("NFC",subject)==subject
            and any(c.isalpha() for c in subject)
            and subject[0].isalnum()
            and (subject[-1].isalnum() or unicodedata.category(subject[-1]).startswith("M"))
            and all(unicodedata.category(c)[0] in "LMN" or c in " -'’" for c in subject))


def _steps(actions: list[dict]) -> list[dict]:
    if type(actions) is not list or not 1 <= len(actions) <= 4:
        raise ValueError("Compose one to four ordered activity steps.")
    result = []
    for row in actions:
        if type(row) is not dict or set(row) - ({"day"} if not result else set()) != {"kind", "subject", "minutes", "amount_cents"}:
            raise ValueError("Each step requires kind, subject, minutes and amount_cents.")
        kind, subject, minutes, amount = (row[k] for k in ("kind", "subject", "minutes", "amount_cents"))
        if type(kind) is str and kind not in KINDS:
            raise ValueError("Unsupported activity mechanic. No participant was asked and nothing changed. "
                             "Read life_action_catalog for supported steps. For an outing with a known "
                             "contact, use preview_living_moment separately.")
        if (type(kind) is not str or kind not in KINDS or
                type(subject) is not str or len(subject) > 80 or
                type(minutes) is not int or not 15 <= minutes <= 480 or
                type(amount) is not int or not 0 <= amount <= MAX_BUDGET):
            raise ValueError("Invalid activity step.")
        if kind=="recreation" and not _recreation_label(subject):
            raise ValueError("Enter a plain activity label of 1–60 characters, not instructions or markup.")
        if kind in SUBJECT_FREE and subject:
            raise ValueError("This activity does not require a subject.")
        if ((kind == "practice" and subject not in _skills()) or
                (kind == "hobby" and subject not in _hobbies()) or
                (kind == "apply_job" and subject not in _jobs()) or
                (kind == "buy_asset" and subject not in ASSETS)):
            raise ValueError("Choose a subject from the relevant activity catalog.")
        if "day" in row and (type(row["day"]) is not int or not 1<=row["day"]<=365):
            raise ValueError("Select a day from 1 through 365.")
        if kind in contracts.RULES:
            contracts.check(row)
        elif kind == "repay_debt":
            if amount <= 0:
                raise ValueError("Debt repayment must specify positive exact cents.")
        elif kind == "gift_support":
            if not subject or not 1<=amount<=MAX_GIFT_CENTS:
                raise ValueError("A gift requires an exact recipient ID and positive fictional cents within the gift limit.")
        elif amount != 0:
            raise ValueError("Only debt repayment and gift support accept a player-specified amount.")
        if kind == "exercise" and minutes > 180:
            raise ValueError("One exercise session is limited to 180 minutes.")
        if kind in {"buy_asset", "apply_job", "repay_debt", "budget"} and minutes < 30:
            raise ValueError("Allow at least 30 minutes for this activity.")
        result.append(dict(row))
    if any(s["kind"] == reading.KIND for s in result) and result != [reading.step()]:
        raise ValueError("Confirm one free 60-minute reading hour separately, without a target or chosen day.")
    if len(result) != 1 and any(s["kind"] == contracts.COUNT for s in result):
        raise ValueError("Confirm inventory work separately before spending the proceeds.")
    if len(result) != 1 and any(s["kind"] in rental.KINDS for s in result):
        raise ValueError("Preview a rental decision separately.")
    if sum(s["kind"] in contracts.SEPARATE_CONSENT for s in result)>1:
        raise ValueError("Only one separate romantic invitation per plan; each needs fresh consent.")
    if len({s["subject"] for s in result if s["kind"] in extensions.INTENTIONS}) != sum(s["kind"] in extensions.INTENTIONS for s in result):
        raise ValueError("Only one intention change per domain in a plan.")
    if len({(s["kind"],s["subject"]) for s in result if s["kind"] in extensions.CARE}) != sum(s["kind"] in extensions.CARE for s in result):
        raise ValueError("One session per child and kind in a plan.")
    if sum(s["kind"]=="apply_job" for s in result)>1:
        raise ValueError("Apply for at most one occupation within each confirmed plan.")
    if sum(s["minutes"] for s in result) > MAX_PLAN_MINUTES:
        raise ValueError("An activity plan may contain at most eight hours (480 minutes). Nothing changed. "
                         "Choose a shorter plan or preview separate plans, each with its own confirmation. "
                         "Refresh after each decision.")
    return result


def _step_cost(s: dict) -> int:
    if s["kind"] in contracts.RULES:
        return s["amount_cents"] if s["kind"]=="pay_bill" else contracts.RULES[s["kind"]][2]
    if s["kind"] == "buy_asset":
        return ASSETS[s["subject"]][1]
    if s["kind"] in {"repay_debt", "gift_support"}:
        return s["amount_cents"]
    return 0


def _label(s: dict) -> str:
    name = s["kind"]
    if name == reading.KIND:
        return reading.TITLE
    if name in contracts.RULES:
        return contracts.RULES[name][0] + (" · "+s["subject"] if s["subject"] else "")
    if name == "practice":
        return "Practice " + _skills()[s["subject"]].name
    if name == "hobby":
        return "Spend time on " + _hobbies()[s["subject"]].name
    if name == "apply_job":
        return "Apply for " + _jobs()[s["subject"]].title
    if name == "buy_asset":
        return "Purchase " + ASSETS[s["subject"]][0]
    if name == "recreation":
        return "Generic recreational session"
    return {"exercise": "Exercise", "rest": "Rest and recover",
            "study": "Study independently", "repay_debt": "Repay debt",
            "work": "Focus on current work", "budget": "Review finances and budget",
            "gift_support": "Give financial support"}[name]


def _step_description(step, impacts, attendance=None):
    kind=step["kind"]
    note=_label(step)
    if kind == reading.KIND:
        if attendance is None:
            raise ValueError("Missing reading hour receipt.")
        return note + ". " + reading.description(attendance)
    if kind == contracts.COUNT:
        return note + ". Separate two-hour job. Gross $32.00, withheld $6.40, net cash $25.60."
    if kind == rental.RENT:
        return note + ". " + rental.TERMS
    if kind == rental.EXIT:
        return note + ". Occupancy ends now. No refund. The original essentials offset remains."
    if kind in contracts.PEOPLE:
        note += ". Accepted." if impacts["accepted"] else ". Declined. No change to the other person."
    if kind in extensions.PREGNANCY:
        note += " A fictional pregnancy is recorded; no birth yet." if impacts["pregnancy"] else " No pregnancy recorded."
    if kind=="family_talk" and impacts["accepted"]:
        note += {1.: " They are interested in exploring parenthood.", 0.: " They are not ready to decide.", -1.: " They do not want that at present."}[impacts["family_interest"]]
    if kind=="marriage_talk" and impacts["accepted"]:
        stance = {-1.: "Their priorities differ from marriage at present.", 0.: "They are open to talking, but are not ready to decide.", 1.: "They are interested in exploring a future marriage."}[impacts["marriage_interest"]]
        note += " " + stance + " No engagement, wedding or promise is created."
    if kind=="private_intimacy" and impacts["accepted"]:
        note += " Both adults agreed to private intimacy; details remain private. No future consent, pregnancy, or marriage is implied."
    if kind=="set_limit":
        note+=f" at {int(impacts['limit_cents'])} fictional cents."
    if kind=="pay_bill":
        note+=f". Paid {int(impacts['paid_cents'])} fictional cents."
    if kind=="course" and impacts["certified"]:
        note += ". Fictional vocational certificate earned."
    if kind=="study":
        note+=". No degree or attendance year was awarded."
    elif kind=="buy_asset":
        note+=". Added to the aggregate asset balance; no relocation or title guarantee."
    elif kind=="budget":
        note+=". No savings or income was created."
    elif kind=="work":
        note+=". No extra annual wages or promotion were awarded."
    elif kind=="recreation":
        note="Recorded generic recreational session: "+step["subject"]+". Only bounded stress relief is modeled; no specialized skill, equipment, achievement, or relationship outcome is created."
    elif kind=="gift_support":
        note+=f" of ${step['amount_cents']/100:,.2f} to recorded recipient {step['subject']}. No affection or consent is implied."
    elif kind=="apply_job":
        if impacts["accepted"]:
            salary=impacts["salary_quote_cents"]
            note+=f". Employer offered the position and the confirmed application accepts it; annual quote is ${salary/100:,.2f}, not earned income."
        else:
            note+=". Employer declined the application; current occupation unchanged."
    return note


def _summary(descriptions):
    return "Completed "+str(len(descriptions))+" personal activity steps: "+"; ".join(descriptions)


def _header_tags(phase, payload, digest):
    return ["everyday_agency", phase, "v1", digest, _json(payload)]


def _parse_header(e):
    if len(e.tags) != 5 or e.tags[:3] != ["everyday_agency", "plan", "v1"]:
        raise ValueError("Invalid or orphan activity plan record")
    digest = e.tags[3]
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("Invalid activity digest")
    if len(e.tags[4]) > 2400:
        raise ValueError("Activity plan evidence too large")
    payload = json.loads(e.tags[4])
    if type(payload) is not dict or set(payload) != {"actions", "budget_cents"}:
        raise ValueError("Invalid activity plan terms")
    actions = _steps(payload["actions"])
    budget = payload["budget_cents"]
    if actions[0]["kind"] == reading.KIND and budget != 0:
        raise ValueError("Invalid reading budget.")
    total = sum(_step_cost(s) for s in actions)
    minutes = sum(s["minutes"] for s in actions)
    if type(budget) is not int or not total <= budget <= MAX_BUDGET or _json(payload) != e.tags[4]:
        raise ValueError("Invalid activity price or budget")
    return actions, total, minutes, digest, payload


def _rows(world: WorldState):
    return [(i, e) for i, e in enumerate(world.event_log[:MAX_EVENTS]) if e.origin == ORIGIN]


def _totals(world, actor, year):
    plans = [(i, e) for i, e in _rows(world)
             if e.year == year and e.actor_id == actor and e.tags[:2] == ["everyday_agency", "plan"]]
    return len(plans), sum(int(e.impacts["minutes"]) for _, e in plans)


def validate_committed_world(world: WorldState):
    """Validate structural historic evidence, not its external authenticity."""
    if any(e.origin == ORIGIN for e in world.event_log[MAX_EVENTS:]):
        raise ValueError("Activity evidence exceeds limit")
    readings = reading.index_records(world)
    rows = _rows(world)
    if not rows:
        rental.validate_links(world, rows)
        extensions.validate(world)
        return
    by_index = dict(rows)
    seen = set()
    digests = set()
    counts, duration, submitted, applications = Counter(), Counter(), Counter(), Counter()
    for i, e in rows:
        if i in seen:
            continue
        actions, total, minutes, digest, payload = _parse_header(e)
        if digest in digests:
            raise ValueError("Repeated historic activity digest")
        digests.add(digest)
        pid = e.actor_id
        if (pid not in world.characters or e.involved != [pid] or e.cause_id is not None
                or e.title != "Personal activity plan" or e.category != "decision"
                or e.description!="Confirmed ordered personal activity plan."
                or e.ripple_horizon != 0 or e.year > world.current_year
                or e.year - world.characters[pid].birth_year < 5
                or (world.characters[pid].death_year is not None and world.characters[pid].death_year < e.year)
                or e.impacts != {"quoted_cents": float(total), "minutes": float(minutes)}):
            raise ValueError("Invalid historic activity plan")
        key = (pid, e.year)
        counts[key] += 1
        duration[key] += minutes
        if counts[key] > MAX_PLANS or duration[key] > MAX_YEAR_MINUTES:
            raise ValueError("Historic personal activity capacity exceeded")
        seen.add(i)
        descriptions=[]
        for n, s in enumerate(actions, start=1):
            j = i + n
            step = by_index.get(j)
            kind = s["kind"]
            participants=[pid,s["subject"]] if kind=="gift_support" or kind in contracts.PEOPLE else [pid]
            if kind=="gift_support" or kind in contracts.PEOPLE:
                recipient=world.characters.get(s["subject"])
                if (recipient is None or s["subject"]==pid or recipient.id!=s["subject"]
                        or e.year-recipient.birth_year<(0 if kind in extensions.CARE else 18)
                        or (recipient.death_year is not None and recipient.death_year<e.year)):
                    raise ValueError("Historic gift recipient is not an eligible distinct adult.")
            attendance = readings.get(j)
            tags = _header_tags("step", s, digest)
            if kind == reading.KIND:
                if attendance is None or step is None or not -.0025-1e-10 <= step.impacts.get("stress_delta", 1.) <= 0:
                    raise ValueError("Missing or invalid reading hour evidence.")
                tags[2] = reading.tag(attendance)
                participants = reading.participants(attendance)
            minimum_age = 18 if kind == reading.KIND or kind in MONEY_KINDS or kind in {"apply_job", "work", "budget"} else 8 if kind in {"hobby", "practice"} else 5
            if (e.year - world.characters[pid].birth_year < minimum_age or step is None
                    or step.tags != tags
                    or step.cause_id != j-1 or step.actor_id != pid or step.involved != participants
                    or step.year != e.year or step.category != CATEGORY[kind]
                    or step.title != _label(s) or step.ripple_horizon != 0
                    or set(step.impacts) != {"spent_cents", "minutes"} | METRICS[kind]
                    or step.impacts["spent_cents"] != _step_cost(s) or step.impacts["minutes"] != s["minutes"]):
                raise ValueError("Missing exact activity step evidence")
            if not all(math.isfinite(x) for x in step.impacts.values()):
                raise ValueError("Non-finite activity outcome")
            if any(not BOUNDS[k][0]-1e-10 <= step.impacts[k] <= BOUNDS[k][1]+1e-10 for k in METRICS[kind]):
                raise ValueError("Historic activity outside bounded effects")
            if kind == "repay_debt" and step.impacts["debt_delta_cents"] != -s["amount_cents"]:
                raise ValueError("Historic debt receipt mismatch")
            if kind=="recreation" and not -.02-1e-10 <= step.impacts["stress_delta"] <= 1e-10:
                raise ValueError("Generic recreational effect outside its modeled domain.")
            if kind == "gift_support" and step.impacts["recipient_delta_cents"] != s["amount_cents"]:
                raise ValueError("Historic gift receipt mismatch")
            if kind == "buy_asset" and step.impacts["asset_value_delta_cents"] != ASSETS[s["subject"]][3]:
                raise ValueError("Historic asset receipt mismatch")
            if kind == "apply_job":
                accepted = step.impacts["accepted"]
                if (accepted not in (0., 1.) or
                        step.impacts["salary_quote_cents"] != (70 * _jobs()[s["subject"]].income if accepted else 0)
                        or accepted and s["subject"] in LICENSE_REQUIRED):
                    raise ValueError("Historic career response mismatch")
                submitted[(pid,e.year,s["subject"])] += 1
                applications[(pid,e.year)] += 1
                if submitted[(pid,e.year,s["subject"])] > 1 or applications[(pid,e.year)]>MAX_APPLICATIONS:
                    raise ValueError("Historic job application capacity exceeded")
            if step.description!=_step_description(s,step.impacts,attendance):
                raise ValueError("Activity description differs from recorded effects")
            descriptions.append(step.description)
            seen.add(j)
        k = i + len(actions) + 1
        done = by_index.get(k)
        if (done is None or done.category != "decision" or done.title != "Personal activity plan completed"
                or done.description!=_summary(descriptions)
                or done.ripple_horizon != 0 or done.cause_id != k-1 or done.actor_id != pid
                or done.involved != [pid] or done.year != e.year
                or done.tags != _header_tags("completed", payload, digest)
                or done.impacts != {"spent_cents": float(total), "minutes": float(minutes),
                                    "completed_steps": float(len(actions))}):
            raise ValueError("Missing complete activity plan receipt")
        seen.add(k)
    if seen != set(by_index):
        raise ValueError("Orphan activity plan evidence")
    contracts.validate(world)
    rental.validate_links(world, rows)
    extensions.validate(world)


def _prior_jobs(world, year, pid):
    results = set()
    for _, e in _rows(world):
        if e.year == year and e.actor_id == pid and e.tags[:2] == ["everyday_agency", "step"]:
            s = json.loads(e.tags[4])
            if s["kind"] == "apply_job":
                results.add(s["subject"])
    return results


def _skills_level(player, sid):
    if sid in player.skills_ladder:
        return player.skills_ladder[sid].level
    return player.skills.get(sid, 0.)


def _job_blocker(player, role):
    if role in LICENSE_REQUIRED:
        return "The required professional license is not recorded in this game's credential model."
    if role not in REQUIREMENTS:
        return "No modeled prerequisites for this occupation."
    capital, skill, level, school = REQUIREMENTS[role]
    if player.career.human_capital < capital:
        return f"Requires career capital {capital:g}."
    measured=_skills_level(player,skill)
    if not math.isfinite(measured) or not 0<=measured<=10 or measured < level:
        return f"Requires recorded {skill} skill at least {level:g}."
    if player.education_record.years_attended < school:
        return f"Requires {school} recorded years of education."
    return None


def _practice_count(player, skill, threshold, entry):
    """Full sessions on the existing curve, bounded by a whole activity year."""
    progress = player.skills_ladder.get(skill)
    if progress is None and len(player.skills_ladder) >= MAX_SKILLS:
        return None, "No free skill slot."
    if progress is not None and progress.skill != skill:
        return None, "Recorded skill mismatch."
    source = progress if progress is not None else entry
    value = _skills_level(player, skill)
    if not 0 <= value < threshold <= source.ceiling or source.learning_rate <= 0:
        return None, "No supported practice path at the recorded level, ceiling or learning rate."
    for count in range(1, MAX_YEAR_MINUTES // MAX_PLAN_MINUTES + 1):
        value = tick_skill_exponential(value, ceiling=source.ceiling,
                                       learning_rate=min(.08, source.learning_rate),
                                       practice_intensity=(MAX_PLAN_MINUTES / 60) / 30)
        if value >= threshold:
            return count, None
    return None, "More than a full activity year of practice at the current rate."


def _job_path(player, role, skills, slots, minutes, education):
    capital, skill, level, years = REQUIREMENTS[role]
    current = player.career.human_capital
    attended = player.education_record.years_attended
    measured = _skills_level(player, skill)
    if not 0 <= measured <= 10:
        return "Recorded skill outside the supported range. No practice estimate.", None
    # Round down for display. A value just below a threshold must stay below.
    details = [f"Capital {math.floor(current*100)/100:g}/{capital:g}",
               f"{skill.replace('_', ' ')} {math.floor(measured*100)/100:g}/{level:g}",
               f"school years {attended}/{years}" if years else "no school minimum"]
    if current < capital:
        details.append("Independent study adds 0.4 capital per free 480 min session.")
    if attended < years or (skill == "general" and measured < level):
        details.append("Review education_study in year_plan. Attendance takes a year and reduces earned wages to 70%."
                       if education else "No higher education plan available now. Short courses cannot add school years.")
    if measured >= level or skill not in skills:
        return " · ".join(details), None
    count, reason = _practice_count(player, skill, level, skills[skill])
    if reason:
        details.append(reason)
    else:
        details.append(f"Skill only: {count} × 480 min free practice at current rates.")
        if current >= capital and attended >= years:
            if count + 1 <= slots and count * MAX_PLAN_MINUTES + 30 <= minutes:
                return " · ".join(details), skill
            details.append("Full sessions plus a separate application exceed remaining capacity.")
    return " · ".join(details), None


def career_guide(world, revision, available):
    """Read projection only. Never create a proposal, predict a hire or reserve a day."""
    if (available["kind_blockers"]["apply_job"] or world.schema_version != 2
            or getattr(world, "_historical_money_replay", False) or not 1 <= revision < 1000):
        return
    from aetherweave.agents.education_agent import education_focus_allowed
    education = education_focus_allowed(world, world.current_year)
    player = world.protagonist()
    slots = min(available["remaining_plans"], 365 - available["contracts"]["day_used_through"],
                1000 - revision, (MAX_EVENTS - len(world.event_log)) // 3)
    minutes = available["remaining_activity_minutes"]
    skills = _skills()
    applied = _prior_jobs(world, world.current_year, player.id)
    current = player.career.current_occupation
    for row in available["jobs"]:
        role = row["id"]
        if role in LICENSE_REQUIRED:
            row["path"] = "No in-game license route for this application. A course cannot unlock it."
            continue
        if role not in REQUIREMENTS:
            continue
        row["path"], skill = _job_path(player, role, skills, slots, minutes, education)
        if current and current.title == row["label"]:
            row["blocker"] = "Already employed in this role."
        elif not available["remaining_job_applications"] or role in applied:
            row["blocker"] = row["blocker"] if role in applied else "No applications left this year."
        elif slots < 1 or minutes < 30:
            row["blocker"] = "No remaining slot for a separate application."
        elif row["blocker"] is None:
            row["preview_step"] = dict(kind="apply_job", subject=role, minutes=30, amount_cents=0)
        elif skill and not available["kind_blockers"]["practice"]:
            row["preview_step"] = dict(kind="practice", subject=skill, minutes=MAX_PLAN_MINUTES, amount_cents=0)
    available["career_guide"] = (
        "Current / required. Practice counts assume full sessions and no other changes. "
        "Each suggested step costs $0 and uses a separate activity day. Preview one step, "
        "confirm only by choice and refresh after each. Courses cost $25 per session and can improve "
        "matching employer odds after 480 minutes. They waive no requirements. Applications take 30 min. "
        "Confirming records even a refusal and accepts any offered job. No immediate pay. "
        "Salary depends on the job and attendance at annual settlement."
    )


def _gift_blocker(world, target):
    p=world.protagonist()
    recipient=world.characters.get(target)
    if target==p.id or recipient is None or recipient.id!=target:
        return "Select a distinct recorded recipient."
    if recipient.death_year is not None or world.current_year-recipient.birth_year<18:
        return "Direct support requires a living adult recipient; no minor or guardian transfer is modeled."
    if world.graph.get(p.id,target) is None or world.graph.get(target,p.id) is None:
        return "Direct support requires a known reciprocal contact."
    if recipient.finances.money_cents is None:
        return "The recipient needs canonical recorded money balances."
    if recipient.finances.cents("liquid_savings")>=MAX_CENTS:
        return "The recipient account is at the modeled money limit."
    return None


def status(world: WorldState):
    validate_committed_world(world)
    p = world.protagonist()
    ledger = contracts.Ledger(world,p.id)
    used, minutes = _totals(world,p.id,world.current_year)
    applied = _prior_jobs(world,world.current_year,p.id)
    blocked = {kind:_activity_blocker(world,kind) for kind in sorted(KINDS)}
    room = rental.terms(world, ledger)
    if room["paid_cents"] or ledger.home or p.location_id not in world.locations:
        blocked[rental.RENT] = "One local booking per year, with no occupied studio."
    if not blocked[rental.RENT]:
        if p.finances.cents("liquid_savings") < rental.PRICE:
            blocked[rental.RENT] = "Insufficient personal cash for the full reservation."
        elif ledger.limit is not None and ledger.limit - ledger.spent < rental.PRICE:
            blocked[rental.RENT] = "The reservation exceeds the remaining plan limit."
    if not room["occupied"]:
        blocked[rental.EXIT] = "No active rental."
    else:
        blocked["move_home"] = "Leave your room before moving."
    blocked[contracts.COUNT] = blocked[contracts.COUNT] or contracts.count_blocker(p, ledger)
    if world.schema_version != 2 or len(world.event_log) + 3 > MAX_EVENTS:
        blocked[contracts.COUNT] = "Requires current money rules and room for a complete receipt."
    for kind in (*rental.KINDS, contracts.COUNT):
        if (used >= MAX_PLANS or contracts.calendar(world, p.id) >= 365
                or MAX_YEAR_MINUTES - minutes < contracts.RULES[kind][3]):
            blocked[kind] = "No activity slot remains for this decision."
    if (world.schema_version != 2 or len(world.event_log) + 3 > MAX_EVENTS
            or used >= MAX_PLANS or contracts.calendar(world, p.id) >= 365 or MAX_YEAR_MINUTES - minutes < 60):
        blocked[reading.KIND] = "No activity slot for a reading hour."
    career = []
    for role, e in sorted(_jobs().items()):
        reason = blocked["apply_job"] or _job_blocker(p, role)
        if not reason and len(applied)>=MAX_APPLICATIONS:
            reason = "The yearly job application allowance is exhausted."
        if role in applied:
            reason = "An application to this role is already recorded this year."
        career.append({"id": role, "label": e.title, "blocker": reason,
                       "entry_salary_quote_cents_if_accepted": 70 * e.income,
                       "note":"Employer response is independent; no job or earnings without confirmation."})
    gift_contacts=[]
    for pid in sorted(world.characters)[:MAX_EVENTS]:
        if len(gift_contacts)>=MAX_GIFT_CONTACTS:
            break
        if pid!=p.id and world.graph.get(p.id,pid) is not None and world.graph.get(pid,p.id) is not None:
            person=world.characters[pid]
            gift_contacts.append({"target_id":pid,"name":person.name[:160],"blocker":blocked["gift_support"] or _gift_blocker(world,pid)})
    terms = ledger.catalog(world,gift_contacts)
    if blocked["care_visit"]:
        terms["rules"]["care_visit"]["subjects"] = []
    return {"year": world.current_year, "actor_id": p.id,
            "contracts":terms,
            "remaining_plans": max(0,MAX_PLANS-used),
            "remaining_activity_minutes": max(0,MAX_YEAR_MINUTES-minutes),
            "maximum_plan_minutes": MAX_PLAN_MINUTES, "maximum_budget_cents": MAX_BUDGET,
            "kinds": sorted(KINDS),"kind_blockers": blocked,
            "remaining_job_applications":max(0,MAX_APPLICATIONS-len(applied)),
            "skills": [{"id": sid,"label": e.name,"level":_skills_level(p,sid),"ceiling": e.ceiling} for sid,e in sorted(_skills().items())],
            "hobbies": [{"id": sid,"label":e.name} for sid,e in sorted(_hobbies().items())],
            "assets": [{"id": sid,"label":s[0],"cost_cents":s[1],"asset_field":s[2],"initial_value_cents":s[3]} for sid,s in sorted(ASSETS.items())],
            "jobs":career,"maximum_gift_cents":MAX_GIFT_CENTS,"gift_recipients":gift_contacts,
            "recreation":{"subject":"Plain activity label, 1–60 characters","amount_cents":0,
                "effect":"Recorded generic recreation with bounded stress relief only; no skills, equipment, achievement or relationship outcomes."},
            "recent": [{"event_index":i,"year":e.year,"description":e.description,"impacts":e.impacts}
                       for i,e in _rows(world) if e.actor_id==p.id and e.tags[:2]==["everyday_agency","completed"]][-8:],
            "note":"Read-only. Compose 1–4 steps, use exact catalog subjects, or a known adult contact ID for gift support, or a plain label for generic recreation, plus integer minutes/amount_cents. One plan occupies one activity day, optionally set day on the first step. Completed trips reserve consecutive days. No annual advance. Job applications include acceptance of the offered fictional job if selected; degrees and years are not invented."}


def _add_delta(model, field, delta, low, high):
    old = getattr(model,field)
    updated = min(high,max(low,old+delta))
    setattr(model,field,updated)
    return updated-old


def _activity_blocker(world, kind):
    p=world.protagonist()
    age=world.current_year-p.birth_year
    ctx=derive_life_context(world).status
    if ctx=="deceased" or age<5:
        return "This life cannot undertake a self-directed activity."
    if ctx in {"incarcerated","hospitalized"} and kind not in {"rest","study"}:
        return "Current life circumstances restrict this activity; rest or independent study remain available."
    if kind == reading.KIND:
        return reading.blocker(world)
    if kind in {"practice","hobby"} and age<8:
        return "This child is too young for a tracked self-directed skill or hobby."
    if kind == "care_visit" and age < 18:
        return "Offering a care visit requires age 18 or older. The other adult can accept or decline."
    if age < 18 and (kind in contracts.ROMANCE or kind in extensions.PREGNANCY or kind == "family_talk"):
        return "This choice requires two adult partners (18+)."
    if (kind in MONEY_KINDS or kind in {"apply_job","work","budget"}) and age<18:
        return "Independent finances or employment require an adult."
    if kind in {"exercise","recreation"} and p.health.vitality<30:
        return "Vitality too low for optional exercise or generic recreation; rest first."
    if kind in MONEY_KINDS and p.finances.money_cents is None:
        return "Canonical money balances are required."
    if kind in {"work","project"} and (p.career.current_occupation is None or age>=73 or ctx=="retired"):
        return "No current working occupation."
    if kind in {"apply_job", contracts.COUNT} and (age>=73 or ctx=="retired"):
        return "The current career system does not employ retirees at this stage."
    return None


def _apply(world, step, seen_jobs, ledger, attendance=None):
    p = world.protagonist()
    k, subject, minutes = (step[f] for f in ("kind","subject","minutes"))
    blocker=_activity_blocker(world,k)
    if blocker:
        raise ValueError(blocker)
    hours = minutes / 60
    health, career = p.health,p.career
    cost = _step_cost(step)
    if cost and (p.finances.money_cents is None or cost > p.finances.cents("liquid_savings")):
        raise ValueError("This purchase, gift or repayment exceeds liquid savings or canonical money availability.")
    impacts = {"spent_cents":float(cost), "minutes":float(minutes)}
    if k in contracts.RULES:
        contracts.apply(world,ledger,step,impacts,_add_delta)
    elif k == "exercise":
        impacts["vitality_delta"] = _add_delta(health,"vitality",.2*hours,0.,100.)
        impacts["stress_delta"] = _add_delta(health,"stress_load",-.006*hours,0.,1.)
    elif k in {"recreation", reading.KIND}:
        impacts["stress_delta"]=_add_delta(health,"stress_load",-.0025*hours,0.,1.)
    elif k == "rest":
        impacts["stress_delta"] = _add_delta(health,"stress_load",-.004*hours,0.,1.)
        impacts["stability_delta"] = _add_delta(health,"mental_stability",.10*hours,0.,100.)
    elif k == "practice":
        entry = _skills()[subject]
        old = _skills_level(p,subject)
        if subject not in p.skills_ladder:
            if len(p.skills_ladder)>=MAX_SKILLS or not 0 <= old <= entry.ceiling:
                raise ValueError("Skill ladder capacity or existing skill level prevents new tracking.")
            p.skills_ladder[subject]=SkillProgress(skill=subject,level=old,ceiling=entry.ceiling,learning_rate=entry.learning_rate)
        progress=p.skills_ladder[subject]
        if progress.skill!=subject or progress.level>progress.ceiling:
            raise ValueError("Existing skill progress inconsistent.")
        if progress.level>=progress.ceiling:
            raise ValueError("This skill is already at its modeled ceiling.")
        new=tick_skill_exponential(progress.level,ceiling=progress.ceiling,
                                   learning_rate=min(.08,progress.learning_rate),
                                   practice_intensity=hours/30)
        impacts["skill_delta"] = new-progress.level
        progress.level=new
        p.skills[subject]=new
        impacts["stress_delta"]=_add_delta(health,"stress_load",.0015*hours,0.,1.)
    elif k == "hobby":
        matches=[h for h in p.hobbies if h.id==subject]
        if len(matches)>1:
            raise ValueError("Duplicate existing hobby.")
        if not matches:
            if len(p.hobbies)>=MAX_HOBBIES:
                raise ValueError("The tracked hobby list is full; practice an existing hobby.")
            h=Hobby(id=subject,name=_hobbies()[subject].name,engagement_level=0.,years_practiced=0)
            p.hobbies.append(h)
        else:
            h=matches[0]
        impacts["engagement_delta"]=_add_delta(h,"engagement_level",.025*hours,0.,1.)
        impacts["stress_delta"]=_add_delta(health,"stress_load",-.05*_hobbies()[subject].stress_relief*hours,0.,1.)
    elif k == "study":
        impacts["capital_delta"]=_add_delta(career,"human_capital",.05*hours,0.,120.)
        impacts["stress_delta"]=_add_delta(health,"stress_load",.002*hours,0.,1.)
    elif k == "buy_asset":
        _,_,field,value=ASSETS[subject]
        if p.finances.cents(field)+value > MAX_CENTS:
            raise ValueError("This asset account is at the modeled money limit.")
        p.finances.post("liquid_savings",debit=cost)
        p.finances.post(field,credit=value)
        impacts["asset_value_delta_cents"]=float(value)
    elif k == "repay_debt":
        if cost>p.finances.cents("debt_principal"):
            raise ValueError("Repayment exceeds outstanding debt principal.")
        p.finances.post("liquid_savings",debit=cost)
        p.finances.post("debt_principal",debit=cost)
        impacts["debt_delta_cents"]=float(-cost)
    elif k == "gift_support":
        problem=_gift_blocker(world,subject)
        if problem:
            raise ValueError(problem)
        target=world.characters[subject]
        if cost>MAX_CENTS-target.finances.cents("liquid_savings"):
            raise ValueError("The gift would exceed the recipient account limit.")
        old=target.finances.cents("liquid_savings")
        p.finances.transfer_to(target.finances,cost,donor_id=p.id,recipient_id=subject)
        impacts["recipient_delta_cents"]=float(target.finances.cents("liquid_savings")-old)
    elif k == "budget":
        old = p.values_alignment.get("stability",.5)
        if not math.isfinite(old) or not 0. <= old <=1.:
            raise ValueError("Recorded stability priority outside its domain.")
        p.values_alignment["stability"]=min(1.,old+.0025*hours)
        impacts["stability_priority_delta"]=p.values_alignment["stability"]-old
    elif k == "work":
        impacts["performance_delta"]=_add_delta(career,"performance_score",.005*hours,0.,1.)
        impacts["capital_delta"]=_add_delta(career,"human_capital",.03*hours,0.,120.)
        impacts["stress_delta"]=_add_delta(health,"stress_load",.004*hours,0.,1.)
    elif k == "apply_job":
        if subject in seen_jobs:
            raise ValueError("This role already received a recorded application this year.")
        if len(seen_jobs)>=MAX_APPLICATIONS:
            raise ValueError("The yearly job application allowance is exhausted.")
        role=_jobs()[subject]
        blocker=_job_blocker(p,subject)
        if blocker:
            raise ValueError(blocker)
        if career.current_occupation and career.current_occupation.title == role.title:
            raise ValueError("This is already the current occupation.")
        score=min(.98,max(.05,.45 + career.human_capital/240 + career.reputation_professional*.10
                          + world.world_econ_mood*.10))
        if any(role_id==subject and ledger.training[course]==480 for course,role_id in contracts.COURSES.items()):
            score=min(.98,score+.12)
        employer_draw=int(_digest([world.seed,world.current_year,p.id,subject,"employer-v1"])[:13],16)/(16**13)
        accepted=employer_draw < score
        salary=70*role.income if accepted else 0
        seen_jobs.add(subject)
        impacts["accepted"]=float(accepted)
        impacts["salary_quote_cents"]=float(salary)
        impacts["stress_delta"]=_add_delta(health,"stress_load",.002*hours,0.,1.)
        if accepted:
            previous=career.current_occupation.title if career.current_occupation else None
            sector=SECTORS.get(role.sector,role.sector)
            career.current_occupation=Occupation(title=role.title,sector=sector,income=salary/100,
                                                income_unit="usd",income_cents=salary,prestige=role.prestige)
            career.history.append(CareerEvent(year=world.current_year,kind="pivot" if previous else "hire",title=role.title,
                                              notes="Accepted a fictional offer after a confirmed application."))
    else:
        raise ValueError("Unsupported activity")
    result={"kind":k,"subject":subject,"label":_label(step),"description":_step_description(step,impacts,attendance),
            "impacts":impacts}
    if k in contracts.RULES:
        result["minutes"]=minutes
        result["cost_cents"]=cost
    if k=="project":
        result["occupation"]=career.current_occupation.title
    if k in {"buy_title","move_home"} or k in rental.KINDS:
        result["location_name"]=world.locations[subject].name
    if k=="share_home":
        result["location_id"]=ledger.home
    if k in contracts.PEOPLE:
        result["response"]="accept" if impacts["accepted"] else "decline"
        result["reason"]="recorded_readiness" if impacts["accepted"] else "not_ready"
    if k=="gift_support" or k in contracts.PEOPLE:
        result["recipient_name"]=world.characters[subject].name[:160]
    return result


def _simulate(world: WorldState, actions: list[dict], budget_cents: int):
    actions=_steps(actions)
    validate_committed_world(world)
    if world.schema_version!=2 or getattr(world,"_historical_money_replay",False):
        raise ValueError("The corrected fictional rules are needed; advance a year explicitly first.")
    if type(budget_cents) is not int or not 0<=budget_cents<=MAX_BUDGET:
        raise ValueError("Invalid integer-cent fictional spending ceiling.")
    p=world.protagonist()
    if world.current_year - p.birth_year < 18 and any(s["kind"] == "buy_asset" for s in actions):
        raise ValueError("Buying an asset requires age 18 or older, regardless of savings.")
    if any(s["kind"] == "pay_bill" for s in actions):
        blocker = _activity_blocker(world, "pay_bill")
        if blocker:
            raise ValueError(blocker)
    total=sum(_step_cost(s) for s in actions)
    minutes=sum(s["minutes"] for s in actions)
    count,used_minutes=_totals(world,p.id,world.current_year)
    if total>budget_cents or total>p.finances.cents("liquid_savings"):
        raise ValueError("The composed plan exceeds the fictional budget or available savings.")
    if count>=MAX_PLANS or used_minutes+minutes>MAX_YEAR_MINUTES:
        raise ValueError("The available same-year personal activity allowance is exhausted.")
    if len(world.event_log)+len(actions)+2>MAX_EVENTS:
        raise ValueError("Insufficient activity evidence capacity.")
    staged=world.model_copy(deep=True)
    seen=_prior_jobs(world,world.current_year,p.id)
    ledger=contracts.Ledger(world,p.id)
    elapsed=contracts.calendar(world,p.id)
    day=actions[0].get("day",elapsed+1)
    if not elapsed < day <= 365:
        raise ValueError("Choose a remaining activity day after all previous plans and travel.")
    attendance = None
    if actions[0]["kind"] == reading.KIND:
        if budget_cents != 0:
            raise ValueError("Reading requires a zero spending cap.")
        attendance = reading.project(world, day)
    outcomes=[]
    for i,s in enumerate(actions,len(world.event_log)+1):
        outcome=_apply(staged,s,seen,ledger,attendance)
        ledger.record(i,world.current_year,s,outcome["impacts"])
        outcomes.append(outcome)
    offer={"actor_id":p.id,"year":world.current_year,"actions":actions,"budget_cents":budget_cents,
           "quoted_cents":total,"minutes":minutes,"outcomes":outcomes,
           "remaining_plans_after_commit":MAX_PLANS-count-1,
           "remaining_activity_minutes_after_commit":MAX_YEAR_MINUTES-used_minutes-minutes,
           "note":"Preview only. No year advance; all steps commit together only with the exact digest after explicit confirmation."}
    # Bind proposal to exact canonical state, not a small set of editable
    # chapter flags. Model JSON is the persistence serialization boundary.
    # Implicit day is derived entirely from the bound world. Preserve old
    # action digests for replay when no new term was requested.
    if attendance:
        offer[reading.KIND] = reading.receipt(world, attendance, settled=False)
        offer["note"] = "Prediction only. " + reading.NOTE
        staged.reading_hours_v1.append(attendance)
    if actions[0]["kind"] == contracts.COUNT:
        offer[contracts.COUNT] = contracts.count_receipt(world, staged, len(world.event_log) + 1, settled=False)
    if actions[0]["kind"] in rental.KINDS:
        offer["room_v1"] = rental.receipt(world, staged, ledger, total)
    offer["offer_digest"]=_digest([offer,json.loads(world.model_dump_json())])
    offer["activity_day"]=day
    verify_money(world,staged)
    return offer,staged


def preview(world: WorldState, actions:list[dict], budget_cents:int):
    """Return exact simulated outcomes on a discardable copy; never writes."""
    return _simulate(world,actions,budget_cents)[0]


def decide(world: WorldState, actions:list[dict], budget_cents:int, offer_digest:str):
    """Apply a whole confirmed plan atomically to its detached world."""
    offer,staged=_simulate(world,actions,budget_cents)
    if type(offer_digest) is not str or offer_digest!=offer["offer_digest"]:
        raise ValueError("Stale or altered personal activity plan; preview again.")
    p=staged.protagonist()
    payload={"actions":offer["actions"],"budget_cents":budget_cents}
    idx=len(staged.event_log)
    staged.event_log.append(Event(year=staged.current_year,category="decision",title="Personal activity plan",
        description="Confirmed ordered personal activity plan.",actor_id=p.id,involved=[p.id],
        tags=_header_tags("plan",payload,offer_digest),origin=ORIGIN,ripple_horizon=0,
        impacts={"quoted_cents":float(offer["quoted_cents"]),"minutes":float(offer["minutes"])}))
    for j,(s,o) in enumerate(zip(offer["actions"],offer["outcomes"],strict=True),start=1):
        participants=[p.id,s["subject"]] if s["kind"]=="gift_support" or s["kind"] in contracts.PEOPLE else [p.id]
        tags = _header_tags("step",s,offer_digest)
        if s["kind"] == reading.KIND:
            attendance = staged.reading_hours_v1[-1]
            tags[2] = reading.tag(attendance)
            participants = reading.participants(attendance)
        staged.event_log.append(Event(year=staged.current_year,category=CATEGORY[s["kind"]],title=o["label"],
            description=o["description"],actor_id=p.id,involved=participants,cause_id=idx+j-1,
            tags=tags,origin=ORIGIN,ripple_horizon=0,impacts=o["impacts"]))
    summary=_summary([o["description"] for o in offer["outcomes"]])
    staged.event_log.append(Event(year=staged.current_year,category="decision",title="Personal activity plan completed",
        description=summary,actor_id=p.id,involved=[p.id],cause_id=len(staged.event_log)-1,
        tags=_header_tags("completed",payload,offer_digest),origin=ORIGIN,ripple_horizon=0,
        impacts={"spent_cents":float(offer["quoted_cents"]),"minutes":float(offer["minutes"]),
                 "completed_steps":float(len(offer["actions"]))}))
    p.memories.append(Memory(year=staged.current_year,text=summary,valence=.1,salience=1.,
                             tags=["everyday_agency","completed",f"event_index:{len(staged.event_log)-1}"],involved=[p.id]))
    validate_committed_world(staged)
    WorldState.model_validate_json(staged.model_dump_json())
    object.__setattr__(world,"__dict__",staged.__dict__)
    object.__setattr__(world,"__pydantic_fields_set__",staged.__pydantic_fields_set__)
    object.__setattr__(world,"__pydantic_extra__",staged.__pydantic_extra__)
    object.__setattr__(world,"__pydantic_private__",staged.__pydantic_private__)
    return world.event_log[-1]


def verify_transition(before,after,action,args):
    validate_committed_world(before)
    validate_committed_world(after)
    if action==ACTION:
        expected=before.model_copy(deep=True)
        decide(expected,args["actions"],args["budget_cents"],args["offer_digest"])
        if expected.model_dump()!=after.model_dump():
            raise ValueError("Personal activity candidate differs from exact deterministic replay.")
    elif before.reading_hours_v1 != after.reading_hours_v1:
        raise ValueError("Only confirmed reading hours may change attendance.")
    elif any(e.origin==ORIGIN for e in after.event_log[len(before.event_log):]):
        raise ValueError("Personal activity evidence requires explicitly confirmed plan.")
