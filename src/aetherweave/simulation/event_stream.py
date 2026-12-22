"""Headless event-stream pub/sub for the simulation core.

The simulation core is UI-free: it produces ``YearResult`` and ``Event``
objects that any frontend (Textual TUI, CLI, web server, test harness)
consumes by subscribing to this stream. The core never imports or
references any UI module — frontends register callbacks with
``EventStream.subscribe`` and the Director publishes each newly-emitted
``Event`` after appending it to ``WorldState.event_log``.

Subscribers receive events in the order they were published, exactly
once per token. A subscriber's exception is swallowed locally so a
broken consumer cannot crash the Director — other subscribers still
receive the event. Determinism is unaffected: the stream is a
fire-and-forget side channel; it never mutates ``WorldState`` or any
RNG draws.
"""
from __future__ import annotations

from typing import Callable

from aetherweave.models import Event

EventCallback = Callable[[Event], None]


class EventStream:
    """In-process event bus. One stream per Director.

    The stream is intentionally minimal: no priorities, no async, no
    replay buffer. Frontends that need history should walk
    ``WorldState.event_log`` directly — the stream only delivers new
    events from the moment a subscriber registers.
    """

    def __init__(self) -> None:
        self._subscribers: dict[int, EventCallback] = {}
        self._next_token: int = 0

    def subscribe(self, callback: EventCallback) -> int:
        """Register ``callback`` to receive every subsequent published event.

        Returns an opaque token used to unsubscribe. Tokens are
        monotonically increasing integers; they are never reused even
        after ``unsubscribe`` so a stale token is a safe no-op.
        """
        token = self._next_token
        self._next_token += 1
        self._subscribers[token] = callback
        return token

    def unsubscribe(self, token: int) -> None:
        """Remove the subscriber registered under ``token``.

        Unknown tokens are silently ignored — callers don't need to
        track whether they already unsubscribed.
        """
        self._subscribers.pop(token, None)

    def publish(self, event: Event) -> None:
        """Deliver ``event`` to every active subscriber.

        Subscribers are invoked in registration order. An exception in
        one subscriber is caught and dropped so the rest of the chain
        still receives the event.
        """
        for cb in list(self._subscribers.values()):
            try:
                cb(event)
            except Exception:
                continue

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)
