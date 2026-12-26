import threading
import time
import unittest

from preview.benchmark import benchmark_local_validation
from preview.mock import MockDecisionProvider, fixture_provider
from preview.protocol import mock_output
from preview.session import PreviewSession
from preview.voice import MockTranscriptEvent, MockVoiceBoundary


class MockVoiceBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.session = PreviewSession()
        self.boundary = MockVoiceBoundary(self.session)

    def test_interim_transcript_never_reaches_session_or_provider(self):
        result = self.boundary.submit(
            MockTranscriptEvent("escribí Hol", is_final=False),
            provider=object(),
        )
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["reason"], "interim_transcript_not_accepted")
        self.assertEqual(result["transcript_status"], "interim_rejected")
        self.assertFalse(result["execution_allowed"])
        self.assertIsNone(result["proposal"])
        self.assertFalse(self.session.busy)

    def test_final_transcript_preserves_literal_text(self):
        literal = "  MINI SKY, escribí Hola  "
        result = self.boundary.submit(
            MockTranscriptEvent(literal, is_final=True),
            provider=fixture_provider("write_hola"),
        )
        self.assertEqual(result["status"], "preview")
        self.assertEqual(result["transcript_status"], "final_accepted")
        self.assertEqual(result["raw_text"], literal)
        self.assertEqual(result["proposal"]["parameters"]["text"], "Hola")
        self.assertFalse(result["execution_allowed"])

    def test_final_standalone_stop_cancels_before_provider(self):
        result = self.boundary.submit(
            MockTranscriptEvent("  STOP  ", is_final=True),
            provider=object(),
        )
        self.assertEqual(result["status"], "cancelled")
        self.assertIsNone(result["proposal"])
        self.assertFalse(result["execution_allowed"])

    def test_preset_cancel_wins_before_provider_work(self):
        cancel = threading.Event()
        cancel.set()
        result = self.boundary.submit(
            MockTranscriptEvent("escribí Hola", is_final=True),
            provider=fixture_provider("write_hola"),
            cancel_event=cancel,
        )
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(result["reason"], "local_stop")
        self.assertIsNone(result["proposal"])

    def test_stop_during_provider_discards_preview(self):
        outcome = {}
        provider = MockDecisionProvider(
            mock_output(
                "act", "notepad_write", {"text": "Hola", "select_all": True}
            ),
            delay=0.3,
        )

        def submit():
            outcome["result"] = self.boundary.submit(
                MockTranscriptEvent("escribí Hola", is_final=True),
                provider=provider,
            )

        worker = threading.Thread(target=submit)
        worker.start()
        deadline = time.monotonic() + 2
        while not self.session.busy and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertTrue(self.session.busy)
        self.session.stop()
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(outcome["result"]["status"], "cancelled")
        self.assertIsNone(outcome["result"]["proposal"])
        self.assertFalse(outcome["result"]["execution_allowed"])

    def test_event_contract_is_strict(self):
        with self.assertRaises(ValueError):
            MockTranscriptEvent("hola", is_final=1)
        with self.assertRaises(ValueError):
            MockTranscriptEvent("hola", is_final=True, source="microphone")
        with self.assertRaises(ValueError):
            MockTranscriptEvent("   ", is_final=True)
        with self.assertRaises(TypeError):
            MockVoiceBoundary(object())
        with self.assertRaises(TypeError):
            self.boundary.submit(object())


class BenchmarkTests(unittest.TestCase):
    def test_report_shape_without_timing_thresholds(self):
        report = benchmark_local_validation(iterations=3)
        self.assertEqual(report["iterations"], 3)
        self.assertEqual(report["unit"], "milliseconds")
        self.assertIn("speech recognition", report["excludes"])
        self.assertEqual(
            set(report["phases"]),
            {"prompt_validation", "decision_validation", "mock_voice_preview"},
        )
        for phase in report["phases"].values():
            self.assertEqual(phase["samples"], 3)
            self.assertLessEqual(phase["min_ms"], phase["median_ms"])
            self.assertLessEqual(phase["median_ms"], phase["p95_ms"])
            self.assertLessEqual(phase["p95_ms"], phase["max_ms"])

    def test_iterations_are_bounded(self):
        for value in (0, True, 10_001):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    benchmark_local_validation(iterations=value)


if __name__ == "__main__":
    unittest.main()
