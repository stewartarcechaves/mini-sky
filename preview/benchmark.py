"""Measure local validation overhead with fixed offline inputs.

The numbers describe this process on this machine only. They exclude audio
capture, speech recognition, model inference, network time, and any desktop
action, because none of those exist in the preview path.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from collections.abc import Callable

from .mock import fixture_provider
from .protocol import mock_output, parse_decision, prompt_text
from .session import PreviewSession, standalone_stop
from .voice import MockTranscriptEvent, MockVoiceBoundary

SAMPLE_TEXT = "MINI SKY, escribí Hola y seleccioná todo"
MAX_ITERATIONS = 10_000


def _summarize(samples_ns: list[int]) -> dict:
    ordered = sorted(samples_ns)
    p95_index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return {
        "samples": len(ordered),
        "min_ms": ordered[0] / 1_000_000,
        "median_ms": statistics.median(ordered) / 1_000_000,
        "mean_ms": statistics.fmean(ordered) / 1_000_000,
        "p95_ms": ordered[p95_index] / 1_000_000,
        "max_ms": ordered[-1] / 1_000_000,
    }


def _measure(operation: Callable[[], object], iterations: int) -> dict:
    for _ in range(min(10, iterations)):
        operation()
    samples = []
    for _ in range(iterations):
        started = time.perf_counter_ns()
        operation()
        samples.append(time.perf_counter_ns() - started)
    return _summarize(samples)


def benchmark_local_validation(iterations: int = 200) -> dict:
    """Return timing summaries for the three local validation phases."""
    if type(iterations) is not int or not 1 <= iterations <= MAX_ITERATIONS:
        raise ValueError(
            f"iterations must be an int from 1 to {MAX_ITERATIONS}"
        )

    provider = fixture_provider("write_hola")
    envelope = mock_output(
        "act", "notepad_write", {"text": "Hola", "select_all": True}
    )
    boundary = MockVoiceBoundary(PreviewSession())

    def prompt_validation() -> object:
        return prompt_text(SAMPLE_TEXT), standalone_stop(SAMPLE_TEXT)

    def decision_validation() -> object:
        return parse_decision(envelope, utterance=SAMPLE_TEXT)

    def mock_voice_preview() -> object:
        result = boundary.submit(
            MockTranscriptEvent(SAMPLE_TEXT, is_final=True),
            provider=provider,
        )
        if result["status"] != "preview" or result["execution_allowed"]:
            raise RuntimeError("benchmark input did not produce a safe preview")
        return result

    return {
        "schema_version": 1,
        "unit": "milliseconds",
        "iterations": iterations,
        "input": SAMPLE_TEXT,
        "includes": [
            "prompt validation",
            "typed decision validation",
            "mock final transcript boundary",
            "zero delay mock provider",
            "preview session bookkeeping",
        ],
        "excludes": [
            "audio capture",
            "speech recognition",
            "model inference",
            "network time",
            "desktop action",
        ],
        "phases": {
            "prompt_validation": _measure(prompt_validation, iterations),
            "decision_validation": _measure(decision_validation, iterations),
            "mock_voice_preview": _measure(mock_voice_preview, iterations),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Measure local preview validation overhead."
    )
    parser.add_argument("--iterations", type=int, default=200)
    args = parser.parse_args()
    try:
        report = benchmark_local_validation(args.iterations)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
