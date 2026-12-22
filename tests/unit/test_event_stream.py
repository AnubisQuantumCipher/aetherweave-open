"""EventStream pub/sub roundtrip + unsubscribe semantics."""
from __future__ import annotations

from aetherweave.models import Event
from aetherweave.simulation import (
    Director,
    EventStream,
    create_initial_world,
    default_director,
)


def _make_event(year: int, title: str) -> Event:
    return Event(
        year=year,
        category="health",
        title=title,
        description=f"{title} body",
    )


def test_publish_delivers_to_both_subscribers():
    stream = EventStream()
    received_a: list[Event] = []
    received_b: list[Event] = []
    stream.subscribe(received_a.append)
    stream.subscribe(received_b.append)

    ev1 = _make_event(2001, "first")
    ev2 = _make_event(2002, "second")
    stream.publish(ev1)
    stream.publish(ev2)

    assert [e.title for e in received_a] == ["first", "second"]
    assert [e.title for e in received_b] == ["first", "second"]
    assert received_a[0] is ev1
    assert received_b[1] is ev2


def test_unsubscribe_stops_further_delivery():
    stream = EventStream()
    received_a: list[Event] = []
    received_b: list[Event] = []
    token_a = stream.subscribe(received_a.append)
    stream.subscribe(received_b.append)

    stream.publish(_make_event(2001, "before"))
    stream.unsubscribe(token_a)
    stream.publish(_make_event(2002, "after"))

    assert [e.title for e in received_a] == ["before"]
    assert [e.title for e in received_b] == ["before", "after"]
    # Idempotent unsubscribe on the same token is a no-op.
    stream.unsubscribe(token_a)
    assert stream.subscriber_count == 1


def test_subscriber_exception_does_not_break_chain():
    stream = EventStream()
    received: list[Event] = []

    def boom(_ev: Event) -> None:
        raise RuntimeError("subscriber blew up")

    stream.subscribe(boom)
    stream.subscribe(received.append)
    stream.publish(_make_event(2001, "still delivered"))
    assert [e.title for e in received] == ["still delivered"]


def test_director_publishes_events_during_run_year():
    world = create_initial_world(seed=4242)
    director = default_director(world)
    captured: list[Event] = []
    director.event_stream.subscribe(captured.append)

    # Run a handful of years; at least one curated/decision/agent event
    # must arrive over a short window.
    for _ in range(8):
        result = director.run_year()
        if result.death_occurred:
            break

    log_titles = [e.title for e in world.event_log]
    streamed_titles = [e.title for e in captured]
    # Every event published must be a member of the world log; the
    # stream is a republish of the canonical log, not a divergent feed.
    assert set(streamed_titles).issubset(set(log_titles))
    assert len(captured) >= 1


def test_director_accepts_external_stream():
    world = create_initial_world(seed=9001)
    stream = EventStream()
    director = Director(world, event_stream=stream)
    assert director.event_stream is stream
