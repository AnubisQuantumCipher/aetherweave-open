"""Read-only history boundaries. Synthetic session with no file-backed store."""
from contextlib import nullcontext
from unittest import TestCase, main
from unittest.mock import patch

from aetherweave.models import Event
from aetherweave.simulation import create_initial_world
from continuity import Session
import server


class Scope(TestCase):
    def check_window(self, size, query, scanned, earlier, matches):
        world = create_initial_world(417)
        world.event_log = [
            Event(year=2000, category="social", title="Recorded", description="Oldest" if i == 0 else "Recent")
            for i in range(size)
        ]
        state = Session(world=world, revision=2)
        before = state.model_dump_json()
        with patch.object(server, "_session", return_value=nullcontext(state)) as session:
            result = server.read_life_history(**query)
            session.assert_called_once_with()
        self.assertEqual(state.model_dump_json(), before)
        self.assertEqual(len(result["events"]), matches)
        self.assertEqual(result["searched_recent_events"], scanned)
        self.assertIs(result["earlier_events_unchecked"], earlier)
        self.assertIn("life_journal", result["history_note"])

    def test_six_is_not_necessarily_incomplete(self):
        self.check_window(0, {}, 0, False, 0)
        self.check_window(6, {}, 6, False, 6)
        self.check_window(7, {}, 6, True, 6)

    def test_window_and_filter(self):
        self.check_window(256, {"person": "Oldest"}, 256, False, 1)
        self.check_window(257, {"person": "Oldest"}, 256, True, 0)
        self.check_window(257, {"year": 2000, "person": "Oldest"}, 257, False, 1)


if __name__ == "__main__":
    main()
