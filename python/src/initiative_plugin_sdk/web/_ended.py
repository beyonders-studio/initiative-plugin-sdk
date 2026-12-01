"""How a sign-in ends, shared by its renewal chains and the authorization
server for MCP clients, which needs no database of its own."""

from __future__ import annotations


class SignInEnded(Exception):
    """The person must sign in again. ``reason`` says why, for the log.

    ``ended_now`` says whether this presentation ended the sign-in. It is false
    when the chain had ended before (``reason`` is then why it ended), and when
    it was left as it was (``in_flight``, ``unknown``), so a plug-in recording
    each sign-in that ends records it once."""

    def __init__(self, reason: str, *, ended_now: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.ended_now = ended_now


class RenewalUnavailable(Exception):
    """Raised by a renewal's ``ask`` when Initiative did not answer: the
    renewal is given back, to be presented again."""
