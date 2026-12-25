"""Actor-scoped projections of immutable plan steps. No second save authority."""

from __future__ import annotations

import json
from collections import Counter
from aetherweave.models.money import MAX_CENTS
from . import life_extensions as extensions, rental

# Fixed-price inventory count, independent of the career wage and annual tax base.
COUNT = "inventory_count_v1"
COUNT_MINUTES = 120
COUNT_GROSS = 3200
COUNT_TAX = 640
COUNT_NET = COUNT_GROSS - COUNT_TAX
COUNT_EFFECTS = {"task_gross_cents": COUNT_GROSS, "withheld_cents": COUNT_TAX,
                 "task_net_cents": COUNT_NET}
COUNT_NOTE = ("Separate inventory job, once per adult per year. Two hours for $32.00 gross, "
              "$6.40 withheld and $25.60 cash on confirmation. No annual salary advance.")


def count_blocker(person, ledger):
    if ledger.sessions[COUNT, "inventory"]:
        return "Inventory count already paid this year."
    if person.finances.cents("liquid_savings") > MAX_CENTS - COUNT_NET:
        return "Inventory pay would exceed the cash limit."
    return None


def count_receipt(before, after, index, *, settled):
    person = before.protagonist()
    opening = person.finances.cents("liquid_savings")
    closing = after.protagonist().finances.cents("liquid_savings")
    if (person.id != after.protagonist_id or before.current_year != after.current_year
            or closing != opening + COUNT_NET or index != len(before.event_log) + 1
            or person.finances.cents("annual_income") != after.protagonist().finances.cents("annual_income")):
        raise ValueError("Inventory payment does not reconcile.")
    if settled:
        event = after.event_log[index]
        if (event.actor_id != person.id or event.year != before.current_year
                or event.origin != "rule:everyday_agency" or json.loads(event.tags[4])["kind"] != COUNT
                or any(event.impacts.get(k) != v for k, v in COUNT_EFFECTS.items())):
            raise ValueError("Inventory receipt lacks a matching step.")
    return {"job": COUNT, "actor_id": person.id, "year": before.current_year,
            "step_index": index, "settled": settled, "minutes": COUNT_MINUTES,
            **COUNT_EFFECTS, "cash_before_cents": opening, "cash_after_cents": closing,
            "salary_advance_cents": 0, "annual_task_residual_cents": 0}


# label, category, price (fictional cents), minimum session, exact effect keys
RULES = {
    COUNT: ("Count inventory", "career", 0, COUNT_MINUTES, set(COUNT_EFFECTS)),
    rental.RENT: ("Rent a local room", "decision", rental.PRICE, 30, set()),
    rental.EXIT: ("Leave rented room", "decision", 0, 15, set()),
    "buy_title": ("Buy a studio title", "decision", 3_000_000, 90, {"asset_value_delta_cents"}),
    "move_home": ("Relocate to owned studio", "decision", 40_000, 120, {"stress_delta"}),
    "course": ("Attend vocational training", "decision", 2500, 60, {"capital_delta", "certified"}),
    "project": (
        "Complete a workplace assignment",
        "career",
        0,
        60,
        {"performance_delta", "stress_delta"},
    ),
    "appointment": (
        "Attend a wellness appointment",
        "health",
        3500,
        30,
        {"stability_delta", "vitality_delta"},
    ),
    "care_visit": (
        "Offer practical support",
        "social",
        0,
        30,
        {"accepted", "recipient_stress_delta", "stress_delta"},
    ),
    "marriage_talk": ("Discuss your future and marriage", "social", 0, 30, {"accepted", "marriage_interest", "trust_delta", "affection_delta"}),
    "private_intimacy": ("Invite your adult partner to private intimacy", "social", 0, 30, {"accepted", "trust_delta", "affection_delta"}),
    "wedding": ("Ask to marry in a civil ceremony", "family", 0, 60, {"accepted"}),
    "share_home": ("Invite spouse to share your studio", "family", 0, 60, {"accepted"}),
    "set_limit": ("Set annual personal plan spending limit", "decision", 0, 15, {"limit_cents"}),
    "pay_bill": ("Pay a fictional service invoice", "decision", 0, 15, {"paid_cents"}),
}
RULES.update(extensions.RULES)
ROMANCE = {"marriage_talk", "private_intimacy"}
SEPARATE_CONSENT = ROMANCE | extensions.INVITATIONS
PEOPLE = {"care_visit", "wedding", "share_home"} | ROMANCE | extensions.INVITATIONS | extensions.CARE
ROMANCE_LIMITS = {"marriage_talk": 4, "private_intimacy": 4}
COURSES = {"kitchen": "chef", "bookkeeping": "accountant", "digital_design": "designer"}
PROJECTS = {"mentoring": 0.003, "delivery": 0.004}
CLINICS = {"counselling", "physical_wellness"}
BILLS = {"utilities": 12000, "communications": 4500}
BOUNDS = {
    "recipient_stress_delta": (-0.04, 0.0),
    "trust_delta": (0.0, 1.0),
    "affection_delta": (0.0, 1.0),
    "marriage_interest": (-1.0, 1.0),
    "certified": (0.0, 1.0),
    "limit_cents": (0.0, 100_000_000.0),
    "paid_cents": (1.0, 12000.0),
}

BOUNDS.update(extensions.BOUNDS)
BOUNDS.update({k: (v, v) for k, v in COUNT_EFFECTS.items()})

def check(s):
    kind, name = s["kind"], s["subject"]
    if s["minutes"] < RULES[kind][3]:
        raise ValueError(f"Allow at least {RULES[kind][3]} minutes for {kind}.")
    if kind == COUNT and s["minutes"] != COUNT_MINUTES:
        raise ValueError("Inventory count takes exactly 120 minutes.")
    choices = {
        COUNT: {"inventory"},
        "course": COURSES,
        "project": PROJECTS,
        "appointment": CLINICS,
        "pay_bill": BILLS,
        "set_limit": {""},
        **{k: extensions.DOMAINS for k in extensions.INTENTIONS},
    }
    if (kind in choices and name not in choices[kind]) or (kind not in choices and not name):
        raise ValueError("Choose an exact contract subject from the catalog.")
    if kind == "pay_bill" and not 0 < s["amount_cents"] <= BILLS[name]:
        raise ValueError("Provide a positive payment within the invoice amount.")
    if kind not in {"set_limit", "pay_bill"} and s["amount_cents"]:
        raise ValueError("This contract has a fixed price.")


def history(world, actor):
    for i, e in enumerate(world.event_log):
        if (
            e.actor_id == actor
            and e.origin == "rule:everyday_agency"
            and e.tags[:2] == ["everyday_agency", "step"]
        ):
            yield i, e, json.loads(e.tags[4])


def calendar(world, actor):
    day = 0
    attendance = {r.step_index: r.day for r in world.reading_hours_v1
                  if r.contact_id == actor and r.year == world.current_year and r.contact_minutes}
    for i, e in enumerate(world.event_log):
        if i in attendance:
            day = attendance[i]
        if e.year != world.current_year:
            continue
        if e.origin == "rule:everyday_agency" and e.actor_id == actor and e.tags[1] == "plan":
            day = json.loads(e.tags[4])["actions"][0].get("day", day + 1)
        if (
            e.origin == "rule:shared_journeys"
            and e.tags[:3] == ["shared_journey", "travel", "completed"]
            and actor in e.involved
        ):
            day += int(e.impacts["days"])
    return day


def accepted_contract(event):
    """Recognize milestone receipts only, never a declaration in prose."""
    if (
        event.origin != "rule:everyday_agency"
        or len(event.tags) != 5
        or event.tags[:3] != ["everyday_agency", "step", "v1"]
        or event.impacts.get("accepted") != 1.0
        or event.category != "family"
    ):
        return None
    step = json.loads(event.tags[4])
    if step["kind"] in {"wedding", "share_home"} and event.involved == [
        event.actor_id,
        step["subject"],
    ]:
        return step["kind"]
    return None


def milestone_tags(event):
    """Read-only semantic view. Never rewrite archival action tags or trigger a second ceremony."""
    if getattr(event,"origin",None)=="rule:everyday_agency" and accepted_contract(event)=="wedding":
        return [*event.tags,"marriage"]
    return event.tags


def partner_id(world, actor):
    """Only the current, living pair. Never pass a prior actor's consent to an heir."""
    j = world.relationship_journey
    if (
        not j
        or j.status not in {"dating", "committed"}
        or world.protagonist_id != j.protagonist_id
        or actor not in (j.protagonist_id, j.participant_id)
    ):
        return None
    if any(
        x not in world.characters or world.characters[x].death_year is not None
        for x in (j.protagonist_id, j.participant_id)
    ):
        return None
    return j.participant_id if actor == j.protagonist_id else j.protagonist_id


def union_record(world, j):
    """One view of a consent interval over structurally admitted immutable receipts.

    Death may be recorded before the Director closes the journey. A marriage
    ends immediately in that case, including during the terminal ribbon pass.
    """
    if not j or not getattr(j, "steps", None):
        return None
    commitment = next(
        (
            s.event_index
            for s in j.steps
            if s.action == "commit_relationship" and s.response == "accept"
        ),
        None,
    )
    if commitment is None:
        return None
    actor, other = j.protagonist_id, j.participant_id
    closed = j.status != "committed"
    stop = j.steps[-1].event_index if closed else len(world.event_log)
    engaged = False
    ceremony = household = None
    for i in range(commitment + 1, min(stop, len(world.event_log))):
        e = world.event_log[i]
        if e.involved != [actor, other]:
            continue
        if (
            e.origin == "rule:shared_journeys"
            and len(e.tags) == 10
            and e.tags[:3] == ["shared_journey", "proposal", "response"]
            and e.actor_id == other
            and e.tags[4] == j.journey_id
            and e.tags[7] == "accept"
        ):
            engaged = True
        if not engaged:
            continue
        kind = accepted_contract(e)
        if kind == "wedding":
            if ceremony is not None:
                raise ValueError("Repeated marriage receipt.")
            ceremony = i
        elif kind == "share_home" and ceremony is not None:
            household = i
    if ceremony is None:
        return None
    year = world.event_log[ceremony].year
    end = j.steps[-1].year if closed else None
    status = "married"
    if closed:
        status = "divorced" if j.steps[-1].action in {"withdraw", "npc_end"} else "closed"
    if status != "divorced":
        death = world.characters[actor].death_year
        loss = world.characters[other].death_year
        if loss is not None and (end is None or loss <= end) and (death is None or loss < death):
            status, end = "widowed", loss
        elif death is not None and (end is None or death <= end):
            status, end = "deceased", death
        elif not closed and world.protagonist_id != actor:
            status, end = "closed", world.current_year
    if end is not None and end < year:
        raise ValueError("Marriage outside participant lifetime.")
    return {
        "journey_id": j.journey_id,
        "actor_id": actor,
        "partner_id": other,
        "status": status,
        "marriage_year": year,
        "marriage_event": ceremony,
        "household_event": household,
        "end_year": end,
        "closure_event": j.steps[-1].event_index if closed else None,
    }


def married(world, j):
    record = union_record(world, j)
    return bool(record and record["status"] == "married" and j == world.relationship_journey)


def spouse_id(world, actor):
    partner = partner_id(world, actor)
    return partner if partner and married(world, world.relationship_journey) else None


def is_married(character, world=None):
    """World-aware lookup for named unions. A bare legacy character carries only old markers."""
    return "marriage_year" in character.values_alignment or (
        world is not None and spouse_id(world, character.id) is not None
    )


def marriage_years(world, person):
    """Longest continuous union, never sum unrelated partnerships."""
    until = person.death_year if person.death_year is not None else world.current_year
    legacy = person.values_alignment.get("marriage_year")
    years = max(0, int(until) - int(legacy)) if legacy is not None else 0
    for j in [*world.closed_journeys, world.relationship_journey]:
        if j and person.id in (j.protagonist_id, j.participant_id):
            record = union_record(world, j)
            if record:
                years = max(
                    years, min(until, record["end_year"] or until) - record["marriage_year"]
                )
    return years


def stage(world, j):
    record = union_record(world, j)
    return record["status"] if record else j.status


def household(world, actor):
    ledger = Ledger(world, actor)
    j = world.relationship_journey
    if j and actor == j.participant_id and married(world, j):
        owner = Ledger(world, j.protagonist_id)
        if owner.housemate == actor:
            ledger.housemate = j.protagonist_id
            ledger.home = owner.home
    return {
        "location_id": world.characters[actor].location_id,
        "occupied_studio": ledger.home,
        **({"room_v1": rental.terms(world, ledger)} if rental.current(ledger, world.current_year) else {}),
        "housemate_id": ledger.housemate,
        "spouse_id": spouse_id(world, actor),
        "titles_by_location_event": ledger.titles,
    }


class Ledger:
    @classmethod
    def empty(cls, actor, year):
        return cls(None, actor, year)

    def __init__(self, world, actor, year=None):
        self.year = world.current_year if world else year
        self.actor = actor
        self.titles = {}
        self.reservation = None
        self.home = None
        self.training = Counter()
        self.limit = None
        self.spent = 0
        self.paid = Counter()
        self.sessions = Counter()
        # Project only this actor's current year, including earlier steps in a
        # detached plan. Loading old repeated offers does not replay their effects.
        self.declined_care = {}
        self.spouse = self.housemate = None
        self.j = world.relationship_journey if world else None
        if world is None:
            return
        for i, e, step in history(world, actor):
            self.record(i, e.year, step, e.impacts)
        # The receipt ledger also supports detached, ordered previews. Existing
        # spouse and household rights must resolve through the current interval.
        self.spouse = spouse_id(world, actor)
        if self.housemate != self.spouse:
            self.housemate = None
        if world.characters[actor].death_year is not None:
            self.titles.clear()
            self.home = self.housemate = None
        if self.home != world.characters[actor].location_id:
            self.home = None
        if not self.home or (
            self.housemate and world.characters[self.housemate].location_id != self.home
        ):
            self.housemate = None

    def record(self, i, year, s, effects):
        k, name = s["kind"], s["subject"]
        if k in rental.KINDS:
            self.reservation = rental.transition(self.reservation, k, name, year, i, self.home)
        elif k == "buy_title":
            if name in self.titles or effects["asset_value_delta_cents"] != 2_850_000:
                raise ValueError("Duplicate title or invalid appraisal.")
            self.titles[name] = i
        elif k == "move_home":
            paid = rental.current(self, year)
            if paid and paid.occupied:
                raise ValueError("Leave your rented room before moving into a studio.")
            if name not in self.titles:
                raise ValueError("Relocation requires an owned studio.")
            self.home = name
            self.housemate = None
        elif k == "course":
            self.training[name] += s["minutes"]
            if self.training[name] > 480 or effects["certified"] != int(self.training[name] == 480):
                raise ValueError("Training must total exactly 480 minutes for a certificate.")
        elif (
            k in {"wedding", "share_home"}
            and effects["accepted"]
            and self.j
            and self.j.status == "committed"
            and i > self.j.steps[0].event_index
        ):
            if self.j.participant_id != name:
                raise ValueError("Wrong partnership.")
            if k == "wedding":
                if self.spouse:
                    raise ValueError("Duplicate marriage.")
                self.spouse = name
            else:
                if not self.home or not self.spouse:
                    raise ValueError("No married household to join.")
                self.housemate = name
        if year == self.year:
            self.sessions[k, name] += 1
            if k == "care_visit" and effects["accepted"] == 0:
                self.declined_care[name] = i
            self.spent += int(effects["spent_cents"])
            if k == "set_limit":
                self.limit = s["amount_cents"]
                if effects["limit_cents"] != self.limit:
                    raise ValueError("Invalid spending limit.")
            if self.limit is not None and self.spent > self.limit:
                raise ValueError("Personal plan spending exceeds the confirmed annual limit.")
            if k == "pay_bill":
                self.paid[name] += s["amount_cents"]
                if self.paid[name] > BILLS[name] or effects["paid_cents"] != s["amount_cents"]:
                    raise ValueError("Payment exceeds unpaid invoice or differs from terms.")

    def catalog(self, world, contacts):
        adult = self.year - world.characters[self.actor].birth_year >= 18
        invoices = BILLS if adult else {}
        locations = [
            {"id": loc.id, "label": loc.name}
            for loc in sorted(world.locations.values(), key=lambda l: l.id)
        ]
        partners = (
            [{"id": self.j.participant_id, "label": world.characters[self.j.participant_id].name}]
            if self.j and self.j.status == "committed"
            else []
        )
        romantic = partner_id(world, self.actor)
        romantic_subjects = [{"id": romantic, "label": world.characters[romantic].name}] if romantic else []
        room = rental.terms(world, self)
        local = [item for item in locations if item["id"] == room["location_id"]]
        subjects = {
            COUNT: [{"id": "inventory", "label": "Inventory count"}],
            rental.RENT: local if adult and not room["paid_cents"] and not self.home else [],
            rental.EXIT: local if room["occupied"] else [],
            "marriage_talk": romantic_subjects,
            "private_intimacy": romantic_subjects,
            **{k: romantic_subjects for k in extensions.INVITATIONS},
            **{k: [{"id": x, "label": world.characters[x].name} for x in extensions._tree(world).children_of(self.actor) if world.characters[x].death_year is None and 0 <= world.current_year-world.characters[x].birth_year < 18] for k in extensions.CARE},
            **{k: [{"id": x, "label": x} for x in extensions.DOMAINS] for k in extensions.INTENTIONS},
            "buy_title": [x for x in locations if x["id"] not in self.titles],
            "move_home": locations,
            "care_visit": [{"id": x["target_id"], "label": x["name"]} for x in contacts
                           if x["target_id"] not in self.declined_care],
            "wedding": partners,
            "share_home": partners,
        }
        for k, names in (
            ("course", COURSES),
            ("appointment", CLINICS),
            ("project", PROJECTS),
            ("pay_bill", invoices),
        ):
            subjects[k] = [{"id": n, "label": n.replace("_", " ")} for n in sorted(names)]
        return {
            "day_used_through": calendar(world, self.actor),
            "titles_by_location_event": self.titles,
            "occupied_studio": self.home,
            **({"room_v1": {**room, "cash_cents": world.characters[self.actor].finances.cents("liquid_savings")}}
               if adult and world.characters[self.actor].finances.money_cents is not None else {}),
            "spouse_id": self.spouse,
            "family_planning": extensions.status(world, self.actor),
            "unions": [
                r
                for j in [*world.closed_journeys, world.relationship_journey]
                if j
                and self.actor in (j.protagonist_id, j.participant_id)
                and (r := union_record(world, j))
            ],
            "housemate_id": self.housemate,
            "course_minutes": dict(self.training),
            "certificate_at_minutes": 480,
            "certificate_job_bonus": dict(COURSES),
            "certificate_effect": "Adds 0.12 to employer acceptance probability up to 0.98 for the matching job after prerequisites.",
            "current_job": world.characters[self.actor].career.current_occupation.title
            if world.characters[self.actor].career.current_occupation
            else None,
            "scope": "Individual studio title, separate occupancy and spouse invitation. Limits cover everyday plans only. Annual invoices have no interest or automatic debit.",
            "plan_limit_cents": self.limit,
            "plan_spending_cents": self.spent,
            "invoice_remaining_cents": {n: v - self.paid[n] for n, v in invoices.items()},
            "invoice_actor_id": self.actor if adult else None,
            "invoice_scope": (
                "Optional personal payments reset each year. They are separate from annual "
                "essentials and do not establish studio ownership, tenancy or residence."
                if adult else "No personal invoices before age 18. No household payer is recorded here."
            ),
            "housing_scope": "A studio title establishes ownership. Moving in is separate. A local room gives temporary occupancy only.",
            "pay_timing": "Job offers and work shifts pay no immediate wages. Earnings are assessed during annual processing. " + COUNT_NOTE,
            "rules": {
                k: {
                    "label": v[0],
                    "fixed_cents": v[2] if k != "pay_bill" else None,
                    "minimum_minutes": v[3],
                    "subjects": subjects.get(k, []),
                }
                for k, v in RULES.items()
            },
        }


def move(person, destination, world):
    old = world.locations.get(person.location_id)
    person.location_id = destination
    if not person.location_id_history or person.location_id_history[-1] != destination:
        person.location_id_history.append(destination)
    person.values_alignment["last_move_year"] = float(world.current_year)
    person.values_alignment["last_move_opportunity_delta"] = world.locations[
        destination
    ].opportunity_score - (old.opportunity_score if old else 0.5)


def apply(world, ledger, s, effects, delta):
    p = world.protagonist()
    k, name, minutes = s["kind"], s["subject"], s["minutes"]
    hours = minutes / 60
    if k in extensions.RULES:
        extensions.apply(world,ledger,s,effects,delta)
    elif k == COUNT:
        blocker = count_blocker(p, ledger)
        if blocker:
            raise ValueError(blocker)
        p.finances.post("liquid_savings", credit=COUNT_NET)
        effects.update(COUNT_EFFECTS)
    elif k in rental.KINDS:
        if (name not in world.locations or world.locations[name].id != name
                or p.location_id != name or ledger.housemate):
            raise ValueError("A single room requires your current location and no shared home.")
    elif k in {"buy_title", "move_home"}:
        if name not in world.locations or world.locations[name].id != name:
            raise ValueError("Choose a registered location.")
        if k == "buy_title":
            if p.finances.cents("real_estate_value") > MAX_CENTS - 2_850_000:
                raise ValueError("Appraisal exceeds the account limit.")
            p.finances.post("real_estate_value", credit=2_850_000)
            effects["asset_value_delta_cents"] = 2_850_000.0
        else:
            if ledger.housemate or ledger.home == name:
                raise ValueError("Already home or a shared move requires separate agreement.")
            move(p, name, world)
            effects["stress_delta"] = delta(p.health, "stress_load", 0.015, 0.0, 1.0)
    elif k == "course":
        effects["capital_delta"] = delta(p.career, "human_capital", 0.045 * hours, 0.0, 120.0)
        effects["certified"] = float(ledger.training[name] + minutes == 480)
    elif k == "project":
        if ledger.sessions[k, name] >= 3:
            raise ValueError("Three assignments of this type per year.")
        effects["performance_delta"] = delta(
            p.career, "performance_score", PROJECTS[name] * hours, 0.0, 1.0
        )
        effects["stress_delta"] = delta(p.health, "stress_load", 0.003 * hours, 0.0, 1.0)
    elif k == "appointment":
        if ledger.sessions[k, name] >= 2:
            raise ValueError("Two wellness visits per track per year.")
        effects["stability_delta"] = delta(
            p.health, "mental_stability", 0.6 if name == "counselling" else 0.1, 0.0, 100.0
        )
        effects["vitality_delta"] = delta(
            p.health, "vitality", 0.5 if name == "physical_wellness" else 0.0, 0.0, 100.0
        )
    elif k in PEOPLE:
        npc = world.characters.get(name)
        rel = world.graph.get(name, p.id)
        if (
            not npc
            or npc.id != name
            or name == p.id
            or npc.death_year is not None
            or world.current_year - npc.birth_year < 18
            or rel is None
            or world.graph.get(p.id, name) is None
        ):
            raise ValueError("Requires a distinct living adult reciprocal contact.")
        from .shared_journeys import _free

        if not _free(world, npc):
            raise ValueError("The contact is unavailable in their current circumstances.")
        if k == "care_visit":
            if name in ledger.declined_care:
                index = ledger.declined_care[name]
                if index >= len(world.event_log):
                    raise ValueError("An earlier care offer in this preview would be declined. Remove the repeat.")
                raise ValueError(f"Care was declined at event #{index}. Do not repeat this offer this year.")
            if ledger.sessions[k, name] >= 4:
                raise ValueError("Four offers of care per contact per year.")
            yes = rel.trust >= 30 and rel.conflict < 45
            effects["recipient_stress_delta"] = delta(
                npc.health, "stress_load", -0.005 * hours if yes else 0.0, 0.0, 1.0
            )
            effects["stress_delta"] = delta(
                p.health, "stress_load", 0.002 * hours if yes else 0.0, 0.0, 1.0
            )
        elif k in ROMANCE:
            from .relationship_journey import validate_world, _kin
            validate_world(world)
            if partner_id(world, p.id) != name or _kin(world, p.id, name):
                raise ValueError("Requires a current consenting adult non-relative relationship.")
            if ledger.sessions[k, name] >= ROMANCE_LIMITS[k]:
                raise ValueError("This relationship activity reached its yearly offer limit.")
            if any(e.year == world.current_year and step["kind"] == k and step["subject"] == name
                   and not e.impacts["accepted"] for _, e, step in history(world, p.id)):
                raise ValueError("Respect the previous refusal; do not ask again this year.")
            ready = npc.health.stress_load < 0.80 and npc.health.vitality >= 30 and rel.conflict < 35
            if k == "marriage_talk":
                yes = ready and rel.trust >= 35 and rel.affection >= 15
                interest = (1 if rel.trust >= 65 and rel.affection >= 50 and npc.values_alignment.get("family", .5) >= .45
                            else -1 if npc.values_alignment.get("family", .5) < .25 else 0) if yes else 0
                effects["marriage_interest"] = float(interest)
            else:
                yes = (ready and rel.trust >= 55 and rel.affection >= 40
                       and npc.health.stress_load < .65 and rel.conflict < 25)
            effects["trust_delta"] = delta(rel, "trust", .65 if yes else 0., 0., 100.)
            effects["affection_delta"] = delta(rel, "affection", .6 if yes else 0., -100., 100.)
        else:
            from .relationship_journey import validate_world

            validate_world(world)
            j = ledger.j
            if (
                not j
                or j.status != "committed"
                or j.participant_id != name
                or j.protagonist_id != p.id
            ):
                raise ValueError("Requires your current committed partner.")
            if ledger.sessions[k, name]:
                raise ValueError("One invitation of this kind per partner per year.")
            if k == "wedding":
                if ledger.spouse or not any(
                    e.origin == "rule:shared_journeys"
                    and e.tags[:3] == ["shared_journey", "proposal", "response"]
                    and e.tags[4] == j.journey_id
                    and e.tags[7] == "accept"
                    and e.involved == [p.id, name]
                    for e in world.event_log
                ):
                    raise ValueError("A separate accepted proposal is required before marriage.")
            elif not ledger.spouse or ledger.housemate or not ledger.home:
                raise ValueError(
                    "Requires marriage and an occupied owned studio without a housemate."
                )
            yes = (
                rel.trust >= 65
                and rel.affection >= 50
                and rel.conflict < 25
                and npc.health.stress_load < 0.75
                and npc.values_alignment.get("family", 0.5) >= 0.25
            )
            if k == "share_home":
                # A wedding is not permission to relocate. High autonomy or
                # a strong local career can independently outweigh trust.
                yes = (
                    yes
                    and npc.values_alignment.get("freedom", 0.5) <= 0.8
                    and (
                        npc.location_id == ledger.home
                        or npc.career.current_occupation is None
                        or rel.trust >= 75
                    )
                )
            if k == "share_home" and yes:
                move(npc, ledger.home, world)
        effects["accepted"] = float(yes)
    elif k == "set_limit":
        effects["limit_cents"] = float(s["amount_cents"])
    elif k == "pay_bill":
        effects["paid_cents"] = float(s["amount_cents"])
    if effects["spent_cents"]:
        p.finances.post("liquid_savings", debit=int(effects["spent_cents"]))


def validate(world):
    """Replay non-scalar prerequisites over the full history, including prior actors."""
    ledgers = {}
    days = Counter()
    readings = {r.step_index: r for r in world.reading_hours_v1}
    married_ids = set()
    shared_ids = set()
    occupied = {}
    attempts = Counter()
    refused_romance = set()
    journeys = [*world.closed_journeys, world.relationship_journey]
    for i, e in enumerate(world.event_log):
        if e.origin == "rule:shared_journeys" and e.tags[:3] == [
            "shared_journey",
            "travel",
            "completed",
        ]:
            for person in e.involved:
                days[person, e.year] += int(e.impacts.get("days", 0))
                if days[person, e.year] > 365:
                    raise ValueError("Travel exceeds annual calendar.")
        if e.origin != "rule:everyday_agency" or len(e.tags) != 5:
            continue
        actor = e.actor_id
        if e.tags[1] == "plan":
            key = actor, e.year
            day = json.loads(e.tags[4])["actions"][0].get("day", days[key] + 1)
            if type(day) is not int or not days[key] < day <= 365:
                raise ValueError("Invalid activity calendar.")
            days[key] = day
        if e.tags[1] != "step":
            continue
        s = json.loads(e.tags[4])
        k, name = s["kind"], s["subject"]
        if i in readings:
            row = readings[i]
            if row.day != days[actor, e.year] or (row.contact_id and days[row.contact_id, e.year] >= row.day):
                raise ValueError("Reading hour calendar mismatch.")
            if row.contact_minutes:
                days[row.contact_id, e.year] = row.day
        if actor not in ledgers:
            ledgers[actor] = Ledger.empty(actor, e.year)
        ledger = ledgers[actor]
        if ledger.year != e.year:
            ledger.year = e.year
            ledger.paid.clear()
            ledger.spent = 0
            ledger.limit = None
        if k in rental.KINDS and (name not in world.locations or world.locations[name].id != name):
            raise ValueError("Missing rental location.")
        if k in {"buy_title", "move_home"} and name not in world.locations:
            raise ValueError("Missing title location.")
        if k in PEOPLE and e.impacts["accepted"] not in (0.0, 1.0):
            raise ValueError("Invalid contact decision.")
        if (
            k in PEOPLE
            and not e.impacts["accepted"]
            and any(e.impacts.get(m, 0) for m in ("recipient_stress_delta", "stress_delta"))
        ):
            raise ValueError("Declined care cannot grant effects.")
        if k in ROMANCE:
            from .shared_journeys import _historic_consent
            from .relationship_journey import _kin
            if not _historic_consent(world, actor, name, i, e.year) or _kin(world, actor, name):
                raise ValueError("Missing historical adult non-relative relationship consent.")
            key = (actor, name, k, e.year)
            attempts[key] += 1
            if attempts[key] > ROMANCE_LIMITS[k] or key in refused_romance:
                raise ValueError("Repeated invitation exceeds consent bounds.")
            if not e.impacts["accepted"]:
                refused_romance.add(key)
                if any(e.impacts.get(metric, 0) for metric in ("trust_delta", "affection_delta", "marriage_interest")):
                    raise ValueError("Declined romantic invitation cannot grant effects.")
            if k == "marriage_talk" and e.impacts["marriage_interest"] not in (-1., 0., 1.):
                raise ValueError("Invalid marriage conversation stance.")
        if k in {"wedding", "share_home"}:
            j = next(
                (
                    j
                    for j in journeys
                    if j
                    and (j.protagonist_id, j.participant_id) == (actor, name)
                    and any(
                        t.action == "commit_relationship"
                        and t.response == "accept"
                        and t.event_index < i
                        for t in j.steps
                    )
                    and (j.status == "committed" or j.steps[-1].event_index > i)
                ),
                None,
            )
            if not j or not any(
                t.origin == "rule:shared_journeys"
                and t.tags[:3] == ["shared_journey", "proposal", "response"]
                and t.tags[4] == j.journey_id
                and t.tags[7] == "accept"
                and t.involved == [actor, name]
                for t in world.event_log[:i]
            ):
                raise ValueError("Missing active engagement.")
            attempts[actor, name, k, e.year] += 1
            if attempts[actor, name, k, e.year] > 1:
                raise ValueError("Repeated invitation.")
            if k == "wedding":
                if j.journey_id in married_ids:
                    raise ValueError("Duplicate wedding.")
                if e.impacts["accepted"]:
                    married_ids.add(j.journey_id)
            elif j.journey_id not in married_ids or not ledger.home or j.journey_id in shared_ids:
                raise ValueError("Missing marriage or home.")
            elif e.impacts["accepted"]:
                shared_ids.add(j.journey_id)
                occupied[j.journey_id] = ledger.home
        if k == "move_home" and any(
            j
            and j.journey_id in shared_ids
            and j.protagonist_id == actor
            and (j.status == "committed" or j.steps[-1].event_index > i)
            for j in journeys
        ):
            raise ValueError("Unilateral move would override a shared household.")
        if k == COUNT:
            attempts[actor, k, e.year] += 1
            if (attempts[actor, k, e.year] != 1 or e.year - world.characters[actor].birth_year >= 73
                    or any(e.impacts.get(key) != value for key, value in COUNT_EFFECTS.items())):
                raise ValueError("Invalid or repeated inventory payment.")
        if k in {"care_visit", "appointment", "project"}:
            attempts[actor, name, k, e.year] += 1
            if (
                attempts[actor, name, k, e.year]
                > {"care_visit": 4, "appointment": 2, "project": 3}[k]
            ):
                raise ValueError("Repeated session exceeds yearly allowance.")
        ledger.record(i, e.year, s, e.impacts)

    for actor, ledger in ledgers.items():
        row = rental.current(ledger, world.current_year)
        if row and row.occupied and world.characters[actor].location_id != row.location:
            raise ValueError("Active rental location changed without exit.")
    for j in journeys:
        if not j:
            continue
        record = union_record(world, j)
        if bool(record) != (j.journey_id in married_ids):
            raise ValueError("Marriage evidence inconsistent with the partnership interval.")
        if record and record["status"] == "married" and j.journey_id in occupied:
            for actor in (j.protagonist_id, j.participant_id):
                if world.characters[actor].location_id != occupied[j.journey_id]:
                    raise ValueError("Shared household location changed without consent.")
