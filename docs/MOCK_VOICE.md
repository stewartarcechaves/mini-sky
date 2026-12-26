# Mock voice boundary and local overhead

This note records a design for a future voice input and a way to measure the local validation cost that exists today. It adds no microphone capture, no speech service, no model call, and no desktop control. The result is still a preview with execution blocked.

## Contract

A caller submits a `MockTranscriptEvent` through `MockVoiceBoundary`.

1. `source` must be exactly `mock`.
2. `is_final` must be a real bool.
3. `text` must pass the existing prompt validation.
4. Interim text is rejected at the boundary. It does not reach the preview session or the provider.
5. Final text is passed through exactly as supplied. The boundary does not trim it, change its case, or normalize its Unicode form.
6. A confidence score is not part of the contract. Confidence must never become permission to act.
7. Each final event is one submission. A caller that can replay events owns deduplication before this boundary.

Literal preservation matters because the typed decision must quote text from the utterance the person actually gave. Cleaning the transcript first could change the quoted text or hide a mismatch.

## Cancellation

Final text uses the existing preview session, so its safety rules stay in one place.

1. A standalone final `STOP` cancels before the provider is consulted.
2. A preset cancel event wins before the provider is consulted.
3. A stop request during provider work discards the proposal at the final locked check in the session.
4. A stop request after that final check cannot withdraw a preview that has already been returned. That check is the linearization point, and the preview still cannot execute anything.

The tests cover the first three cases through the voice boundary. The existing session tests cover the wider race matrix.

## Benchmark method

Run the benchmark from the repository root:

```bash
python3 -B -m preview.benchmark --iterations 200
```

The input is fixed and synthetic. Each phase warms up first, then records one sample per iteration with a monotonic clock. The report gives the sample count, minimum, median, mean, p95, and maximum in milliseconds.

1. `prompt_validation` measures prompt validation plus the standalone stop check.
2. `decision_validation` measures validation of a fixed typed decision envelope.
3. `mock_voice_preview` measures the full local path through the mock voice boundary, a zero delay mock provider, and preview session bookkeeping.

The report states what it includes and excludes in machine readable form. It excludes audio capture, speech recognition, model inference, network time, and desktop action.

## Reading the numbers

Compare runs only on the same machine, Python build, power state, and iteration count. Record those details beside any quoted result. Prefer the median and p95 over the maximum, since the maximum mostly shows scheduling noise on a shared machine.

There is no pass threshold in the benchmark. A threshold chosen from one laptop or one hosted runner would say little about another machine, and a timing assertion in the test suite would be flaky. The tests check the report shape and ordering only.
