"""Offline mock voice boundary for final transcripts only.

This module does not capture audio and does not talk to a speech service. It
defines the narrow contract a future recognizer would have to satisfy before
its text can reach the existing preview session.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

from .mock import MockDecisionProvider
from .protocol import prompt_text
from .session import PreviewSession


@dataclass(frozen=True)
class MockTranscriptEvent:
    """One transcript event from the mock source.

    ``text`` is the literal transcript. It is validated but never trimmed,
    case folded, or Unicode normalized by this boundary. ``is_final`` must
    be a real bool. Confidence is deliberately absent: a confidence score
    must never become permission to act.
    """

    text: str
    is_final: bool
    source: str = "mock"

    def __post_init__(self) -> None:
        if type(self.source) is not str or self.source != "mock":
            raise ValueError("mock transcript source must be exactly 'mock'")
        if type(self.is_final) is not bool:
            raise ValueError("mock transcript is_final must be a bool")
        # Validation only. The return value is intentionally not stored, so
        # the literal text reaches the preview session unchanged.
        prompt_text(self.text)


class MockVoiceBoundary:
    """Submit final mock transcripts to a preview session.

    Interim events are rejected here, before the session or provider sees
    them. Final events keep the existing session semantics, including the
    standalone STOP check, busy rejection, and cancellation linearization
    at the session's final locked check.
    """

    def __init__(self, session: PreviewSession) -> None:
        if type(session) is not PreviewSession:
            raise TypeError("session must be a PreviewSession")
        self._session = session

    def submit(
        self,
        event: MockTranscriptEvent,
        provider: MockDecisionProvider | None = None,
        context: str = "empty",
        cancel_event: threading.Event | None = None,
    ) -> dict:
        if type(event) is not MockTranscriptEvent:
            raise TypeError("event must be a MockTranscriptEvent")
        if not event.is_final:
            return {
                "mode": "offline_proposal_only",
                "status": "blocked",
                "reason": "interim_transcript_not_accepted",
                "request_id": None,
                "raw_text": event.text,
                "proposal": None,
                "provider_kind": "none",
                "semantic_verified": False,
                "scope_issued": False,
                "execution_allowed": False,
                "physical_verified": False,
                "dispatch_count": 0,
                "local_overhead_ms": 0.0,
                "transcript_status": "interim_rejected",
                "transcript_source": event.source,
            }
        result = dict(
            self._session.submit(
                event.text,
                provider=provider,
                context=context,
                cancel_event=cancel_event,
            )
        )
        result["transcript_status"] = "final_accepted"
        result["transcript_source"] = event.source
        return result
