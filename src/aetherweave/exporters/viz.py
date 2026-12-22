"""Matplotlib-based visualisation exporters (gated on the ``viz`` extra).

Three artifacts are produced from a ``WorldState`` snapshot:

  * ``export_life_curves`` — line plot of the protagonist's four
    headline stats (vitality, mental_stability, stress_load,
    performance_score) across every lived year. Per-year values are
    reconstructed from the model defaults plus the cumulative impacts
    in ``world.event_log`` for that signal; this is the cheapest
    defensible source of a per-year curve when the engine doesn't
    snapshot stats annually. Final year is clamped to current state so
    the curve always ends at "where the protagonist actually is."

  * ``export_event_timeline`` — categorical scatter where x is the
    event's year and y is its category. Marker size encodes total
    absolute impact magnitude so high-leverage events read at a glance.

  * ``export_family_tree`` — generational layered layout of the
    protagonist's lineage (above) and descendants (below). Built on the
    existing ``FamilyTree.from_graph`` projection to avoid duplicating
    kinship traversal logic. Falls back to an ASCII tree when
    matplotlib is unavailable so callers can still get a useful
    artifact in the no-extras path.

Matplotlib is imported lazily inside each function so importing this
module never requires the extra. When matplotlib is missing the curves
and timeline functions raise ``ImportError`` with the install hint
included; the family-tree function instead writes the ASCII fallback
to the same path so callers get *something* either way.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Iterable

from aetherweave.models import Event, FamilyTree, HealthState, WorldState
from aetherweave.models.career import CareerState

INSTALL_HINT: str = (
    "matplotlib is required for visual exports. Install it via: uv sync --extra viz"
)

# Signal names we chart on the life-curves figure. Kept aligned with the
# four headline stats that appear in the postmortem / weaver narrative
# so the visual artifact reads as the same story in a different format.
_CURVE_SIGNALS: tuple[str, ...] = (
    "vitality",
    "mental_stability",
    "stress_load",
    "performance_score",
)

# Categorical y-axis order for the event timeline. Matches the
# Event.category Literal in models/state.py — sorted by the rough
# narrative weight (life-and-death first, ambient last) so the figure
# reads top-down as "what mattered most."
_EVENT_CATEGORIES: tuple[str, ...] = (
    "health",
    "family",
    "career",
    "social",
    "decision",
    "chaos",
    "world",
)


def _baseline_signal_value(signal: str) -> float:
    """Pydantic-default starting value for each charted signal.

    Sourced from the field defaults on ``HealthState`` /
    ``CareerState`` so this stays in sync if the underlying model is
    re-tuned (e.g. starting vitality changes from 85.0).
    """
    health_defaults = type(HealthState()).model_fields
    career_defaults = type(CareerState()).model_fields
    if signal in {"vitality", "mental_stability", "stress_load"}:
        return float(health_defaults[signal].default)
    if signal == "performance_score":
        return float(career_defaults[signal].default)
    return 0.0


def _signal_bounds(signal: str) -> tuple[float, float]:
    """Display clamp for each charted signal — mirrors model bounds."""
    if signal in {"vitality", "mental_stability"}:
        return (0.0, 100.0)
    # stress_load and performance_score both live in [0.0, 1.0].
    return (0.0, 1.0)


def _reconstruct_per_year_signal(
    world: WorldState,
    signal: str,
    years: list[int],
) -> list[float]:
    """Walk the event log forward to reconstruct the signal trajectory.

    Starts from the Pydantic default for ``signal``, then for every
    year in ``years`` adds the sum of ``impacts.get(signal, 0)`` across
    events whose ``ev.year == y``. The result is clamped to the model
    bounds for that signal. The final value is then nudged toward the
    protagonist's current state so the visual ends "where they are"
    even if rule paths bypass the event-impact pipeline for some
    decay terms.
    """
    lo, hi = _signal_bounds(signal)
    current = _baseline_signal_value(signal)

    # Group impacts by year once so we don't re-walk the log per year.
    per_year: dict[int, float] = defaultdict(float)
    for ev in world.event_log:
        delta = ev.impacts.get(signal)
        if delta is None:
            continue
        per_year[ev.year] += float(delta)

    curve: list[float] = []
    for y in years:
        current = max(lo, min(hi, current + per_year.get(y, 0.0)))
        curve.append(current)

    # Final-year correction so the chart ends at the protagonist's
    # actual current value. This is the cheapest way to absorb the
    # natural-decay terms in HealthState.apply_year that don't surface
    # as Event impacts.
    if curve:
        prot = world.protagonist()
        if signal == "vitality":
            final = float(prot.health.vitality)
        elif signal == "mental_stability":
            final = float(prot.health.mental_stability)
        elif signal == "stress_load":
            final = float(prot.health.stress_load)
        elif signal == "performance_score":
            final = float(prot.career.performance_score)
        else:
            final = curve[-1]
        curve[-1] = max(lo, min(hi, final))
    return curve


def _lived_years(world: WorldState) -> list[int]:
    """Inclusive year range the protagonist has lived through.

    Uses ``death_year`` when set, otherwise ``world.current_year - 1``
    (since ``current_year`` is the next-to-be-simulated year after the
    engine advances).
    """
    prot = world.protagonist()
    end_year = prot.death_year if prot.death_year is not None else max(prot.birth_year, world.current_year - 1)
    if end_year < prot.birth_year:
        end_year = prot.birth_year
    return list(range(prot.birth_year, end_year + 1))


def export_life_curves(world: WorldState, out_path: Path) -> Path:
    """Plot the protagonist's headline-stat trajectory to ``out_path``.

    Raises ``ImportError`` (with install hint) when matplotlib is not
    installed; the CLI catches this and prints the hint cleanly.
    """
    try:
        import matplotlib

        matplotlib.use("Agg")  # headless backend; safe in CLI + CI.
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise ImportError(INSTALL_HINT) from exc

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    years = _lived_years(world)
    if not years:
        # Single-point figure rather than an empty file — keeps the
        # contract "function produced an artifact" intact for edge
        # cases where a life ends at birth.
        years = [world.protagonist().birth_year]

    fig, ax = plt.subplots(figsize=(10.0, 6.0))
    for signal in _CURVE_SIGNALS:
        curve = _reconstruct_per_year_signal(world, signal, years)
        ax.plot(years, curve, label=signal, linewidth=1.6)

    prot = world.protagonist()
    ax.set_title(f"Life curves — {prot.name} (seed {world.seed})")
    ax.set_xlabel("Year")
    ax.set_ylabel("Value (0–100 for vitality/mental; 0–1 for stress/performance)")
    ax.legend(loc="best", fontsize=8)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


def export_event_timeline(world: WorldState, out_path: Path) -> Path:
    """Scatter plot of (year, category) for every logged event.

    Marker size encodes the event's total absolute impact magnitude so
    high-leverage events stand out. Categories not present in the log
    still appear on the y-axis to preserve a stable visual frame
    across lives.
    """
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise ImportError(INSTALL_HINT) from exc

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cat_to_idx = {cat: i for i, cat in enumerate(_EVENT_CATEGORIES)}
    xs: list[int] = []
    ys: list[int] = []
    sizes: list[float] = []
    for ev in world.event_log:
        if ev.category not in cat_to_idx:
            continue
        magnitude = sum(abs(float(v)) for v in ev.impacts.values())
        # Floor at 20 so zero-impact flavor events still render as dots
        # rather than disappearing entirely.
        sizes.append(20.0 + magnitude * 8.0)
        xs.append(ev.year)
        ys.append(cat_to_idx[ev.category])

    fig, ax = plt.subplots(figsize=(10.0, 5.0))
    if xs:
        ax.scatter(xs, ys, s=sizes, alpha=0.6, edgecolors="black", linewidths=0.5)

    ax.set_yticks(list(range(len(_EVENT_CATEGORIES))))
    ax.set_yticklabels(list(_EVENT_CATEGORIES))
    ax.set_xlabel("Year")
    ax.set_ylabel("Category")
    prot = world.protagonist()
    ax.set_title(f"Event timeline — {prot.name} ({len(world.event_log)} events)")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


def _name_for(world: WorldState, char_id: str) -> str:
    """Best-effort display name for ``char_id``.

    Falls back to a humanised form of the id (``father_of_x`` →
    ``father of x``) when the id is a seeded-parent convention id that
    doesn't carry a Character record.
    """
    char = world.characters.get(char_id)
    if char is not None:
        return char.name
    if char_id.startswith("father_of_") or char_id.startswith("mother_of_"):
        return char_id.replace("_", " ")
    return char_id


def _ascii_family_tree(world: WorldState) -> str:
    """Render a plain-text family tree as a fallback when matplotlib
    is unavailable. Includes ancestors above and descendants below the
    protagonist, each indented by generational depth.
    """
    prot = world.protagonist()
    tree = FamilyTree.from_graph(
        world.graph,
        include_id_convention=True,
        character_ids=list(world.characters.keys()) + [
            f"father_of_{prot.id}",
            f"mother_of_{prot.id}",
        ],
    )
    lines: list[str] = []
    lines.append(f"Family tree — {prot.name}")
    lines.append("=" * 60)

    ancestors = tree.lineage_of(prot.id)
    if ancestors:
        lines.append("Ancestors:")
        for depth, pid in enumerate(ancestors, start=1):
            lines.append(f"{'  ' * depth}{_name_for(world, pid)}  [{pid}]")
    else:
        lines.append("Ancestors: (none recorded)")
    lines.append(f"\nProtagonist:\n  {prot.name}  [{prot.id}]\n")

    descendants = tree.descendants_of(prot.id)
    if descendants:
        lines.append("Descendants:")
        # Re-derive per-descendant depth via children_of walk so the
        # indent reflects generations rather than BFS order alone.
        depth_of: dict[str, int] = {prot.id: 0}
        for did in descendants:
            # Parent we already know in depth_of decides our depth.
            parents = tree.parents.get(did, set())
            known_depths = [depth_of[p] for p in parents if p in depth_of]
            depth_of[did] = (min(known_depths) + 1) if known_depths else 1
            lines.append(f"{'  ' * depth_of[did]}{_name_for(world, did)}  [{did}]")
    else:
        lines.append("Descendants: (none recorded)")
    return "\n".join(lines) + "\n"


def export_family_tree(world: WorldState, out_path: Path) -> Path:
    """Render the protagonist's family tree to ``out_path``.

    When matplotlib is available: a generational layered scatter where
    ancestors sit above the protagonist (positive y) and descendants
    below (negative y). When matplotlib is unavailable: an ASCII tree
    is written to the same path with a ``.txt`` suffix so callers get
    a useful artifact in the no-extras path.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        # ASCII fallback: replace the binary-image suffix with .txt so
        # we don't silently produce a non-image file at the requested
        # path that downstream readers might mis-interpret.
        ascii_path = out_path.with_suffix(".txt")
        ascii_path.write_text(_ascii_family_tree(world))
        return ascii_path

    prot = world.protagonist()
    tree = FamilyTree.from_graph(
        world.graph,
        include_id_convention=True,
        character_ids=list(world.characters.keys()) + [
            f"father_of_{prot.id}",
            f"mother_of_{prot.id}",
        ],
    )

    # Generational layout: protagonist at (0, 0). Ancestors are placed
    # on positive y (one tier per generation up), descendants on
    # negative y. Within a tier we spread nodes evenly along x so
    # siblings don't collide.
    positions: dict[str, tuple[float, float]] = {prot.id: (0.0, 0.0)}
    by_tier: dict[int, list[str]] = defaultdict(list)
    by_tier[0].append(prot.id)

    # Ancestors — walk lineage_of and assign tier = parent-distance.
    ancestor_depth: dict[str, int] = {prot.id: 0}
    for pid in tree.lineage_of(prot.id):
        kids_in_known = [c for c in tree.children.get(pid, set()) if c in ancestor_depth]
        depth = (min(ancestor_depth[c] for c in kids_in_known) + 1) if kids_in_known else 1
        ancestor_depth[pid] = depth
        by_tier[depth].append(pid)

    # Descendants — walk descendants_of and assign tier = -depth.
    desc_depth: dict[str, int] = {prot.id: 0}
    for did in tree.descendants_of(prot.id):
        parents = [p for p in tree.parents.get(did, set()) if p in desc_depth]
        depth = (min(desc_depth[p] for p in parents) + 1) if parents else 1
        desc_depth[did] = depth
        by_tier[-depth].append(did)

    # Lay out each tier with even x spacing centred on 0.
    for tier, members in by_tier.items():
        if tier == 0:
            continue
        n = len(members)
        for i, member in enumerate(sorted(members)):
            x = (i - (n - 1) / 2.0) * 1.8
            positions[member] = (x, float(tier))

    fig, ax = plt.subplots(figsize=(10.0, 7.0))

    # Draw edges first so node markers paint on top.
    for child_id, parent_set in tree.parents.items():
        if child_id not in positions:
            continue
        for parent_id in parent_set:
            if parent_id not in positions:
                continue
            px, py = positions[parent_id]
            cx, cy = positions[child_id]
            ax.plot([px, cx], [py, cy], color="#888", linewidth=0.8, alpha=0.7, zorder=1)

    for cid, (x, y) in positions.items():
        is_prot = cid == prot.id
        ax.scatter(
            [x],
            [y],
            s=320 if is_prot else 220,
            c="#c5a26f" if is_prot else "#7090c0",
            edgecolors="black",
            linewidths=0.8,
            zorder=2,
        )
        ax.annotate(
            _name_for(world, cid),
            (x, y),
            xytext=(0, -16),
            textcoords="offset points",
            ha="center",
            fontsize=8,
        )

    ax.set_title(f"Family tree — {prot.name}")
    ax.axhline(0.0, color="#bbb", linewidth=0.5, linestyle="--", alpha=0.4)
    ax.set_xlabel("← siblings • descendants below • ancestors above →")
    ax.set_ylabel("Generation (0 = protagonist)")
    ax.grid(True, alpha=0.2)
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


def export_all(world: WorldState, out_dir: Path) -> dict[str, Path]:
    """Render all three viz artifacts under ``out_dir``.

    Returns a mapping of artifact name → written path. Used by the CLI
    so that file-naming stays in one place.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    life_id_hint = f"{world.protagonist().id}"
    return {
        "life_curves": export_life_curves(world, out_dir / f"{life_id_hint}_life_curves.png"),
        "event_timeline": export_event_timeline(world, out_dir / f"{life_id_hint}_event_timeline.png"),
        "family_tree": export_family_tree(world, out_dir / f"{life_id_hint}_family_tree.png"),
    }


__all__: Iterable[str] = (
    "INSTALL_HINT",
    "export_life_curves",
    "export_event_timeline",
    "export_family_tree",
    "export_all",
)
