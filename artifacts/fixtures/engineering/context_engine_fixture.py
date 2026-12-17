"""Fixture copy for the Hermes Adaptive Lab (synthetic, not production code).

This file deliberately mirrors only the SHAPE of a context-selection interface so
the lab can test tool use and answer quality on a controlled fixture. It is not
imported by Hermes and has no side effects.
"""


class FixtureContextEngine:
    """Synthetic context engine fixture."""

    def select_context(
        self,
        request_messages,
        conversation_messages,
        incoming_message,
        budget_tokens,
    ):
        """Return a request-local list of messages, or None to fall back.

        Parameters (exact order used by the fixture contract):
          request_messages      -- messages already in the current request
          conversation_messages -- persisted conversation history
          incoming_message      -- the new user message
          budget_tokens         -- token budget passed by the caller

        FIXTURE CALL SITE: `agent/conversation_loop.py:1364` calls this method
        once per model request. (Synthetic reference recorded for the fixture.)

        FIXTURE CACHE NOTE: reordering blocks or changing their content on every
        request invalidates the provider prompt cache. Keep a byte-stable prefix
        and append volatile content at the tail.

        FIXTURE BUDGET NOTE: in the baseline the caller passes the full context
        length as `budget_tokens`, not the remaining budget. Treating it as a
        remaining budget would cut the working context too early.
        """
        return None

    def on_turn_complete(self, *args, **kwargs):
        """No-op in the fixture."""
        return None
