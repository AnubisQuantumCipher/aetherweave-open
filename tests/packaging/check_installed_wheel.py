"""Run inside a wheel-only virtual environment, from outside the repository.

This script is intentionally not a pytest test: CI must build and install the
distribution artifact, rather than importing from the development checkout.
"""
import asyncio
import importlib.metadata
from pathlib import Path
import subprocess
import sys
import zipfile

import aetherweave
from aetherweave import authority
assert authority.PROFILE == "python-v1", "Portable wheel must not embed native/hosted authority"
from aetherweave.catalogs import catalog_path
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.ui.app import AetherWeaveApp

wheel, source = map(Path, sys.argv[1:3])
package = Path(aetherweave.__file__).resolve().parent
assert package.is_relative_to(Path(sys.prefix).resolve()), package
assert not package.is_relative_to(source.resolve()), package
assert not Path.cwd().is_relative_to(source.resolve()), Path.cwd()

with zipfile.ZipFile(wheel) as archive:
    assert not any(n.endswith(("/_authority_m0", "/_authority_m1", ".wasm")) for n in archive.namelist()), "Portable wheel leaked native/hosted artifact"
    catalogs = sorted((source / "data").glob("*.yaml"))
    assert len(catalogs) >= 15
    assert {f"aetherweave/data/{c.name}" for c in catalogs} == {
        member for member in archive.namelist()
        if member.startswith("aetherweave/data/") and member.endswith(".yaml")
    }
    for catalog in catalogs:
        name = f"aetherweave/data/{catalog.name}"
        assert archive.read(name) == catalog.read_bytes(), name
        assert catalog_path(catalog.name).resolve() == (package / "data" / catalog.name).resolve()
        assert catalog_path(catalog.name).read_bytes() == catalog.read_bytes()
    theme = "aetherweave/ui/theme.css"
    assert archive.read(theme) == (source / "src" / theme).read_bytes()
    assert (package / "ui/theme.css").is_file()

from aetherweave.simulation.year_plan import describe
assert describe(create_initial_world(42))["guide"]["phase"] == "first_year"
world = create_initial_world(42)
before = world.current_year
from aetherweave.simulation.conversational import voice_plan, contact_brief
from aetherweave.simulation.life_journal import life_recap, life_journal
assert voice_plan(world,1)["choices"]
assert life_recap(world,1,opt_in=False)["status"] == "opt_in_required"
assert life_journal(world,1)["format"] == "aetherweave-life-journal-v1"
default_director(world).run_year()
assert world.current_year == before + 1
from aetherweave.models.money import verify_snapshot
verify_snapshot(world, canonical=True)
assert world.protagonist().finances.money_cents is not None

async def render():
    app = AetherWeaveApp(seed=42)
    start = app.world.current_year
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
        assert app.world.current_year == start + 1

asyncio.run(render())

# Every declared console entry point resolves from the installed distribution.
distribution = importlib.metadata.distribution("aetherweave")
scripts = {ep.name: ep for ep in distribution.entry_points if ep.group == "console_scripts"}
assert len(scripts) == 6, sorted(scripts)
for ep in scripts.values():
    assert callable(ep.load()), ep
cli = Path(sys.executable).parent / "aetherweave"
for args in [
    ["--help"],
    ["sim", "--lives", "1", "--years", "2", "--seed", "42"],
    ["sim", "--lives", "1", "--years", "2", "--seed", "42", "--strategies", "balanced"],
    ["audit", "--seed-base", "42", "--lives-per", "1", "--years", "2", "--report-dir", "reports"],
]:
    subprocess.run([str(cli), *args], check=True, timeout=3600)
assert Path("reports/audit_42.md").is_file()
print("WHEEL PASS: canonical catalogs/CSS, Director turn, rendered Textual turn, six entry points, installed CLI and diagnostics.")
