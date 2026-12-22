"""
God-view screen — browse every saved life.

Lists all lives from :func:`aetherweave.persistence.list_lives` in a
sortable DataTable. Selecting a row opens the rich postmortem screen
in read-only mode (no "continue as child" affordance) so the operator
can browse without forking lineage.

The screen is a regular Textual ``Screen`` (not a modal) — it is the
primary view when launched via ``aetherweave god``. Construction of
the row payload is factored into the pure helpers ``derive_era``,
``build_rows``, and ``sort_rows`` so tests can render the listing
against a stub manifest without booting a Textual App.
"""
from __future__ import annotations

from typing import Any, Callable

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import Screen
from textual.widgets import DataTable, Footer, Header, Static

from aetherweave.models import WorldState
from aetherweave.persistence import list_lives as _list_lives_default
from aetherweave.persistence import load_world as _load_world_default

# Sort keys cycle in this order. "lineage" leads because the headline
# question after a few continue-as-child forks becomes "which family
# tree is this row part of?" — flat lifespan sort buries that. Lifespan
# still cycles in for "which run lived longest?", followed by seed
# (reproducibility lookup) and era (chronological browsing).
SORT_KEYS: tuple[str, ...] = ("lineage", "lifespan", "seed", "era")

# Glyphs used by the lineage renderer. Plain ASCII so terminals without
# extended box-drawing support still read as a tree. The bullet sits
# flush against the id column to keep the table grid stable.
_LINEAGE_ROOT_GLYPH: str = "* "
_LINEAGE_CHILD_GLYPH: str = "  └ "


def _parse_life_id(life_id: str) -> tuple[int, int] | None:
    """Return ``(seed, timestamp)`` parsed from a ``life_<seed>_<ts>`` id.

    Returns ``None`` when the id doesn't match the canonical pattern —
    operator-imported saves or hand-renamed files should still render,
    just without lineage grouping. ``persistence.save_world`` is the
    sole minter and it always uses this shape, so the happy path is the
    norm.
    """
    if not life_id.startswith("life_"):
        return None
    parts = life_id.split("_")
    if len(parts) < 3:
        return None
    try:
        seed = int(parts[1])
        # Timestamp is the final segment; ids with extra suffix segments
        # (none in current shape, but defensive) still parse cleanly.
        ts = int(parts[-1])
    except ValueError:
        return None
    return seed, ts


def derive_era(current_year: int) -> str:
    """Map an in-world year to a coarse era label.

    Kept intentionally simple — the in-sim calendar isn't a strict
    historical timeline, so we bucket by century for browsing rather
    than naming named periods. Sub-1900 + post-2100 are flagged so an
    operator can spot wild runs at a glance.
    """
    if current_year < 1900:
        return "Pre-1900"
    if current_year < 2000:
        return "1900s"
    if current_year < 2100:
        return "2000s"
    return "Future"


def _safe_lifespan(world: WorldState | None) -> int:
    """Years lived by the protagonist, or 0 if the snapshot is unloadable."""
    if world is None:
        return 0
    prot = world.protagonist()
    end = prot.death_year if prot.death_year is not None else world.current_year
    return max(0, end - prot.birth_year)


def build_rows(
    manifest: list[dict[str, Any]],
    world_loader: Callable[[str], WorldState] | None = None,
) -> list[dict[str, Any]]:
    """Convert manifest entries into structured row dicts.

    Pure function: the loader is injected so tests can stub it (or pass
    ``None`` to skip per-life loading entirely — in that case lifespan
    is reported as 0 and ``dead`` is None). Each row carries the raw
    fields used by both the DataTable renderer and the sort key.
    """
    rows: list[dict[str, Any]] = []
    for entry in manifest:
        lid = str(entry.get("id", ""))
        seed = int(entry.get("seed", 0))
        year = int(entry.get("current_year", 0))
        protagonist = str(entry.get("protagonist", ""))
        # Only load the full world when the caller actually wants
        # lifespan / death info — godview pays this cost once at mount.
        world: WorldState | None = None
        if world_loader is not None and lid:
            try:
                world = world_loader(lid)
            except Exception:
                # A corrupt save must not break the entire listing.
                world = None
        lifespan = _safe_lifespan(world)
        dead = (
            world.protagonist().death_year is not None
            if world is not None
            else None
        )
        parsed = _parse_life_id(lid)
        # ``lineage_seed`` is the grouping key the tree renderer uses.
        # When the id doesn't parse we still group by the manifest seed
        # so hand-imported saves stay coherent with their siblings.
        lineage_seed = parsed[0] if parsed is not None else seed
        # Timestamp suffix orders rows within a lineage (older=root,
        # newer=descendants). ``None`` for unparseable ids; the lineage
        # renderer treats those as roots in id order.
        lineage_ts: int | None = parsed[1] if parsed is not None else None
        rows.append(
            {
                "id": lid,
                "seed": seed,
                "current_year": year,
                "protagonist": protagonist,
                "lifespan": lifespan,
                "era": derive_era(year),
                "dead": dead,
                "lineage_seed": lineage_seed,
                "lineage_ts": lineage_ts,
            }
        )
    return rows


def group_by_lineage(rows: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Partition rows into lineage groups, oldest save first within each.

    A lineage is everything sharing a ``lineage_seed`` — by construction
    a parent and every continue-as-child descendant carry the same
    ``world.seed``, and ``save_world`` mints monotonically-increasing
    timestamps so the oldest save in a group is the originator.

    Groups themselves are returned ordered by the originator's
    timestamp (descending: most recently started lineage first), with
    ``None``-timestamp rows treated as roots ordered by id. This keeps
    the output deterministic across runs even when several lineages
    were started in the same second.
    """
    groups: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(int(row["lineage_seed"]), []).append(row)
    for seed in groups:
        # Within a group: by timestamp asc (root first), unparseable
        # rows pinned to the top in id order so they read as roots.
        groups[seed].sort(
            key=lambda r: (
                r["lineage_ts"] if r["lineage_ts"] is not None else -1,
                r["id"],
            )
        )
    # Order groups by their root timestamp descending (newest lineage
    # first), with id as the deterministic tiebreaker.
    ordered = sorted(
        groups.values(),
        key=lambda group: (
            -(group[0]["lineage_ts"] if group[0]["lineage_ts"] is not None else 0),
            group[0]["id"],
        ),
    )
    return ordered


def sort_rows(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    """Return a new list sorted by the named key.

    Lifespan and seed sort descending (operator usually wants longest /
    most recent first); era sorts by raw year ascending so chronology
    reads top-to-bottom. ``lineage`` groups rows by shared seed (parent
    + continue-as-child descendants) and annotates each row with a
    ``lineage_glyph`` (root vs descendant) plus an ``is_lineage_root``
    flag so the table renderer can indent / decorate without redoing
    the parse. Unknown keys fall back to id order so the table is
    always deterministic.
    """
    if key == "lineage":
        out: list[dict[str, Any]] = []
        for group in group_by_lineage(rows):
            for idx, row in enumerate(group):
                # Defensive copy: callers (and tests) pass row dicts in;
                # annotating in place would leak lineage metadata into
                # the next sort cycle's view of the same row.
                annotated = dict(row)
                annotated["is_lineage_root"] = idx == 0
                annotated["lineage_glyph"] = (
                    _LINEAGE_ROOT_GLYPH if idx == 0 else _LINEAGE_CHILD_GLYPH
                )
                # Depth makes nested rendering trivial if a future
                # multi-generation chain wants extra indentation.
                annotated["lineage_depth"] = idx
                out.append(annotated)
        return out
    if key == "lifespan":
        return sorted(rows, key=lambda r: (-int(r["lifespan"]), r["id"]))
    if key == "seed":
        return sorted(rows, key=lambda r: (-int(r["seed"]), r["id"]))
    if key == "era":
        return sorted(rows, key=lambda r: (int(r["current_year"]), r["id"]))
    return sorted(rows, key=lambda r: r["id"])


class GodViewScreen(Screen):
    """List every saved life; Enter opens postmortem read-only."""

    BINDINGS = [
        Binding("q", "quit_app", "Quit", show=True),
        Binding("escape", "quit_app", "Quit", show=False),
        Binding("o", "cycle_sort", "Sort", show=True),
        Binding("enter", "open_selected", "Open", show=True),
    ]

    DEFAULT_CSS = """
    GodViewScreen {
        background: #0f0c1a;
    }

    #godview-title {
        color: #c5a26f;
        text-style: bold;
        padding: 1 2 0 2;
    }

    #godview-empty {
        color: #a89cd9;
        padding: 2;
        text-style: italic;
    }

    DataTable {
        background: #0f0c1a;
        color: #e8e1d0;
        border: round #2d2553;
        margin: 1 2;
    }
    """

    def __init__(
        self,
        *,
        list_lives: Callable[[], list[dict[str, Any]]] | None = None,
        load_world: Callable[[str], WorldState] | None = None,
    ) -> None:
        super().__init__()
        # Injected for tests; defaults route through the real persistence
        # layer so the production path stays a one-liner.
        self._list_lives = list_lives or _list_lives_default
        self._load_world = load_world or _load_world_default
        self._sort_key: str = SORT_KEYS[0]
        self._rows: list[dict[str, Any]] = []

    def compose(self) -> ComposeResult:
        yield Header()
        with Vertical():
            yield Static(self._title_text(), id="godview-title")
            # The empty-state Static is mounted lazily by on_mount when
            # the manifest yields no rows — keeps compose() declarative.
            yield DataTable(id="godview-table", zebra_stripes=True, cursor_type="row")
        yield Footer()

    def _title_text(self) -> str:
        return (
            f"God-view  •  {len(self._rows)} saved lives  •  sort: {self._sort_key}  "
            "(o to cycle, enter to open, q to quit)"
        )

    def on_mount(self) -> None:
        self._refresh_rows()

    def _refresh_rows(self) -> None:
        manifest = self._list_lives()
        self._rows = sort_rows(build_rows(manifest, self._load_world), self._sort_key)
        table = self.query_one("#godview-table", DataTable)
        table.clear(columns=True)
        table.add_columns("id", "protagonist", "seed", "year", "era", "lifespan", "status")
        lineage_mode = self._sort_key == "lineage"
        for row in self._rows:
            status = (
                "—" if row["dead"] is None
                else ("deceased" if row["dead"] else "alive")
            )
            # Lineage mode prefixes a glyph + indent to the protagonist
            # column (not the id — operators copy ids verbatim into
            # ``aetherweave play``, so we keep that cell pristine). Sort
            # modes that don't group leave the cell unchanged so the
            # rendering stays a no-op outside the lineage view.
            if lineage_mode:
                glyph = row.get("lineage_glyph", "")
                protagonist_cell = f"{glyph}{row['protagonist']}"
            else:
                protagonist_cell = row["protagonist"]
            table.add_row(
                row["id"],
                protagonist_cell,
                str(row["seed"]),
                str(row["current_year"]),
                row["era"],
                str(row["lifespan"]),
                status,
                key=row["id"],
            )
        self.query_one("#godview-title", Static).update(self._title_text())
        if not self._rows:
            # Inline empty-state hint — surfaced inside the table area so
            # the operator immediately understands the screen is wired
            # but the manifest is genuinely empty.
            table.add_row("(no lives yet — run 'aetherweave new' first)")

    def action_cycle_sort(self) -> None:
        idx = (SORT_KEYS.index(self._sort_key) + 1) % len(SORT_KEYS)
        self._sort_key = SORT_KEYS[idx]
        self._refresh_rows()

    def action_open_selected(self) -> None:
        if not self._rows:
            return
        table = self.query_one("#godview-table", DataTable)
        cursor_row = table.cursor_row
        if cursor_row is None or cursor_row < 0 or cursor_row >= len(self._rows):
            return
        row = self._rows[cursor_row]
        try:
            world = self._load_world(row["id"])
        except Exception:
            # Corrupt or missing save — the listing already flagged it
            # via the status column; we silently no-op here rather than
            # crash the screen.
            return
        # Lazy import keeps the screens package free of circular
        # references between godview and postmortem.
        from aetherweave.ui.screens.postmortem import PostmortemScreen
        peak = world.protagonist().health.vitality
        self.app.push_screen(
            PostmortemScreen(
                world=world,
                results=[],
                peak_vitality=peak,
                read_only=True,
            )
        )

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        # Enter/click on a row fires this event; reuse the same path so
        # keyboard and mouse stay in sync.
        self.action_open_selected()

    def action_quit_app(self) -> None:
        self.app.exit()
