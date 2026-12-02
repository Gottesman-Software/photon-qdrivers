#!/usr/bin/env python3
"""Generate and verify the Qdriver software-architecture benchmark for JSS."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import statistics
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any, Callable


SCRIPT_PATH = Path(__file__).resolve()
REPOSITORY_ROOT = SCRIPT_PATH.parents[3]
SOURCE_ROOT = REPOSITORY_ROOT / "python"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from photon_qdrivers import (  # noqa: E402
    AcquisitionKind,
    ChannelRole,
    ControlChannel,
    ControlEnvelope,
    ControlEvent,
    ControlProgram,
    ControlResourceError,
    ControlValidationError,
    EventKind,
    HardwareProfile,
    RTLInstruction,
    RTLOpcode,
    RTLProgram,
    compile_control_program,
)


DEFAULT_OUTPUT = SCRIPT_PATH.parent / "jss_benchmark_v1"
SIZES = (8, 32, 128, 512, 2_048, 4_096)
REPETITIONS = 31


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"Cannot write empty CSV: {path}")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _profile(
    *,
    max_instructions: int = 4_096,
    channel_roles: dict[str, ChannelRole] | None = None,
    supported_event_kinds: tuple[EventKind, ...] | None = None,
) -> HardwareProfile:
    kwargs: dict[str, Any] = {}
    if supported_event_kinds is not None:
        kwargs["supported_event_kinds"] = supported_event_kinds
    return HardwareProfile(
        profile_id="jss-benchmark-profile",
        clock_period_ns=1.0,
        channel_roles=channel_roles or {"modulator/0": ChannelRole.MODULATOR},
        max_instructions=max_instructions,
        max_waveform_samples=max_instructions,
        max_program_ticks=max_instructions + 16,
        **kwargs,
    )


def _program(size: int, *, program_id: str | None = None) -> ControlProgram:
    events = tuple(
        ControlEvent(
            event_id=f"pulse-{index:05d}",
            kind=EventKind.MODULATOR_PULSE,
            channel="modulator/0",
            start_ns=float(index),
            duration_ns=1.0,
            parameters={"amplitude": (index % 17) / 16.0},
        )
        for index in range(size)
    )
    return ControlProgram(
        program_id=program_id or f"jss-scale-{size}",
        channels=(ControlChannel("modulator/0", ChannelRole.MODULATOR),),
        events=events,
        shots=1,
        repetition_period_ns=float(size + 8),
        provenance={"suite": "qdriver-jss-benchmark-v1"},
    )


def _timings_ns(action: Callable[[], Any], repetitions: int = REPETITIONS) -> list[int]:
    action()
    samples: list[int] = []
    for _ in range(repetitions):
        started = time.perf_counter_ns()
        action()
        samples.append(time.perf_counter_ns() - started)
    return samples


def _summary_ms(samples_ns: list[int]) -> tuple[float, float, float]:
    samples_ms = [value / 1_000_000.0 for value in samples_ns]
    quartiles = statistics.quantiles(samples_ms, n=4, method="inclusive")
    return statistics.median(samples_ms), quartiles[0], quartiles[2]


def _benchmark_size(size: int) -> dict[str, Any]:
    profile = _profile(max_instructions=size)

    build_samples = _timings_ns(lambda: _program(size))
    program = _program(size)
    compile_samples = _timings_ns(lambda: compile_control_program(program, profile))
    compiled = compile_control_program(program, profile)
    channel_map = {"modulator/0": 0}
    rtl_samples = _timings_ns(lambda: RTLProgram.from_compiled(compiled, channel_map))
    rtl = RTLProgram.from_compiled(compiled, channel_map)
    envelope = ControlEnvelope(job_id=f"jss-scale-job-{size}", program=compiled)
    envelope_samples = _timings_ns(lambda: envelope.to_dict())

    tracemalloc.start()
    compile_control_program(program, profile)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    build_median, build_q1, build_q3 = _summary_ms(build_samples)
    compile_median, compile_q1, compile_q3 = _summary_ms(compile_samples)
    rtl_median, rtl_q1, rtl_q3 = _summary_ms(rtl_samples)
    envelope_median, envelope_q1, envelope_q3 = _summary_ms(envelope_samples)
    return {
        "instructions": size,
        "repetitions": REPETITIONS,
        "build_median_ms": round(build_median, 6),
        "build_q1_ms": round(build_q1, 6),
        "build_q3_ms": round(build_q3, 6),
        "compile_median_ms": round(compile_median, 6),
        "compile_q1_ms": round(compile_q1, 6),
        "compile_q3_ms": round(compile_q3, 6),
        "compile_throughput_events_per_s": round(size / (compile_median / 1000.0), 3),
        "rtl_lower_median_ms": round(rtl_median, 6),
        "rtl_lower_q1_ms": round(rtl_q1, 6),
        "rtl_lower_q3_ms": round(rtl_q3, 6),
        "envelope_median_ms": round(envelope_median, 6),
        "envelope_q1_ms": round(envelope_q1, 6),
        "envelope_q3_ms": round(envelope_q3, 6),
        "compiled_json_bytes": len(compiled.canonical_json.encode("utf-8")),
        "envelope_json_bytes": len(_canonical_json(envelope.to_dict()).encode("utf-8")),
        "rtl_hex_bytes": len(rtl.hex_lines.encode("ascii")),
        "compile_peak_kib": round(peak_bytes / 1024.0, 3),
        "compiled_digest": compiled.digest,
        "rtl_digest": rtl.digest,
        "envelope_digest": envelope.envelope_digest,
    }


def _detector_program(kind: AcquisitionKind) -> tuple[ControlProgram, HardwareProfile]:
    program = ControlProgram(
        program_id=f"jss-acquisition-{kind.value}",
        channels=(ControlChannel("detector/0", ChannelRole.DETECTOR),),
        events=(
            ControlEvent(
                event_id="acquire",
                kind=EventKind.ACQUIRE,
                channel="detector/0",
                start_ns=0,
                duration_ns=4,
                acquisition_id="acq-0",
                acquisition_kind=kind,
            ),
        ),
        repetition_period_ns=8,
    )
    profile = HardwareProfile(
        profile_id="jss-detector-profile",
        clock_period_ns=1.0,
        channel_roles={"detector/0": ChannelRole.DETECTOR},
    )
    return program, profile


def _fault_cases() -> list[tuple[str, str, Callable[[], Any]]]:
    valid_program = _program(8, program_id="jss-valid")
    valid_profile = _profile(max_instructions=8)
    compiled = compile_control_program(valid_program, valid_profile)

    def overlap() -> ControlProgram:
        return ControlProgram(
            program_id="jss-overlap",
            channels=(ControlChannel("modulator/0", ChannelRole.MODULATOR),),
            events=(
                ControlEvent("a", EventKind.MODULATOR_PULSE, "modulator/0", 0, 2),
                ControlEvent("b", EventKind.MODULATOR_PULSE, "modulator/0", 1, 2),
            ),
            repetition_period_ns=8,
        )

    def beyond_period() -> ControlProgram:
        return ControlProgram(
            program_id="jss-beyond-period",
            channels=(ControlChannel("modulator/0", ChannelRole.MODULATOR),),
            events=(
                ControlEvent("late", EventKind.MODULATOR_PULSE, "modulator/0", 7, 2),
            ),
            repetition_period_ns=8,
        )

    def unsupported_acquisition() -> RTLProgram:
        program, profile = _detector_program(AcquisitionKind.TIME_TAGS)
        candidate = compile_control_program(program, profile)
        return RTLProgram.from_compiled(candidate, {"detector/0": 0})

    return [
        (
            "instruction_capacity",
            "profile",
            lambda: compile_control_program(_program(16), _profile(max_instructions=15)),
        ),
        (
            "unknown_profile_channel",
            "profile",
            lambda: compile_control_program(
                valid_program,
                _profile(
                    max_instructions=8,
                    channel_roles={"other/0": ChannelRole.MODULATOR},
                ),
            ),
        ),
        (
            "profile_role_mismatch",
            "profile",
            lambda: compile_control_program(
                valid_program,
                _profile(
                    max_instructions=8,
                    channel_roles={"modulator/0": ChannelRole.SOURCE},
                ),
            ),
        ),
        (
            "unsupported_event_kind",
            "profile",
            lambda: compile_control_program(
                valid_program,
                _profile(
                    max_instructions=8,
                    supported_event_kinds=(EventKind.SOURCE_TRIGGER,),
                ),
            ),
        ),
        ("overlapping_events", "program", overlap),
        ("event_beyond_period", "program", beyond_period),
        (
            "invalid_transport_protocol",
            "transport",
            lambda: ControlEnvelope(job_id="jss-job", program=compiled, protocol="BAD"),
        ),
        (
            "missing_rtl_channel",
            "rtl",
            lambda: RTLProgram.from_compiled(compiled, {}),
        ),
        (
            "invalid_rtl_format",
            "rtl",
            lambda: RTLInstruction(
                opcode=RTLOpcode.MODULATOR_PULSE,
                channel_index=0,
                start_tick=0,
                duration_ticks=1,
                format_version=2,
            ),
        ),
        ("unsupported_rtl_acquisition", "rtl", unsupported_acquisition),
    ]


def _run_fault_injection() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for case_id, layer, action in _fault_cases():
        try:
            action()
        except (ControlValidationError, ControlResourceError) as exc:
            rows.append(
                {
                    "case_id": case_id,
                    "layer": layer,
                    "rejected": True,
                    "exception": type(exc).__name__,
                    "message": str(exc),
                }
            )
        else:
            rows.append(
                {
                    "case_id": case_id,
                    "layer": layer,
                    "rejected": False,
                    "exception": "",
                    "message": "",
                }
            )
    return rows


def _log_slope(rows: list[dict[str, Any]], field: str) -> float:
    x = [math.log(float(row["instructions"])) for row in rows]
    y = [math.log(float(row[field])) for row in rows]
    x_mean = statistics.mean(x)
    y_mean = statistics.mean(y)
    numerator = sum((a - x_mean) * (b - y_mean) for a, b in zip(x, y))
    denominator = sum((a - x_mean) ** 2 for a in x)
    return numerator / denominator


def generate(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    benchmark_rows = [_benchmark_size(size) for size in SIZES]
    fault_rows = _run_fault_injection()
    if not all(row["rejected"] for row in fault_rows):
        failed = [row["case_id"] for row in fault_rows if not row["rejected"]]
        raise RuntimeError("Fault cases were not rejected: " + ", ".join(failed))

    benchmark_path = output / "scalability.csv"
    fault_path = output / "fault_injection.csv"
    _write_csv(benchmark_path, benchmark_rows)
    _write_csv(fault_path, fault_rows)

    summary = {
        "suite_id": "qdriver-jss-benchmark-v1",
        "sizes": list(SIZES),
        "repetitions_per_size": REPETITIONS,
        "compiler_log_log_slope": round(
            _log_slope(benchmark_rows, "compile_median_ms"), 6
        ),
        "rtl_lower_log_log_slope": round(
            _log_slope(benchmark_rows, "rtl_lower_median_ms"), 6
        ),
        "largest_case": benchmark_rows[-1],
        "fault_cases": len(fault_rows),
        "fault_cases_rejected": sum(bool(row["rejected"]) for row in fault_rows),
        "environment": {
            "python": sys.version.split()[0],
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "processor": platform.processor() or "not reported",
        },
        "claim_boundary": (
            "Wall-clock timings characterize this host and Python implementation; "
            "they are not FPGA, board, or optical measurements."
        ),
    }
    summary_path = output / "summary.json"
    _write_json(summary_path, summary)

    files = {
        "script": _sha256_file(SCRIPT_PATH),
        "scalability.csv": _sha256_file(benchmark_path),
        "fault_injection.csv": _sha256_file(fault_path),
        "summary.json": _sha256_file(summary_path),
    }
    manifest = {
        "suite_id": "qdriver-jss-benchmark-v1",
        "files": files,
        "suite_digest": _sha256_bytes(_canonical_json(files).encode("utf-8")),
    }
    _write_json(output / "manifest.json", manifest)


def verify(output: Path) -> None:
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    expected = manifest["files"]
    actual = {
        "script": _sha256_file(SCRIPT_PATH),
        "scalability.csv": _sha256_file(output / "scalability.csv"),
        "fault_injection.csv": _sha256_file(output / "fault_injection.csv"),
        "summary.json": _sha256_file(output / "summary.json"),
    }
    if expected != actual:
        raise RuntimeError("JSS benchmark file hashes do not match the manifest.")
    suite_digest = _sha256_bytes(_canonical_json(actual).encode("utf-8"))
    if suite_digest != manifest["suite_digest"]:
        raise RuntimeError("JSS benchmark suite digest does not match the manifest.")
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    if summary["fault_cases"] != 10 or summary["fault_cases_rejected"] != 10:
        raise RuntimeError("The stored fault-injection result is incomplete.")
    if summary["sizes"] != list(SIZES):
        raise RuntimeError("The stored scalability sizes are not the prescribed set.")
    print(f"verified {manifest['suite_id']} {manifest['suite_digest']}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify(args.output)
    else:
        generate(args.output)
        verify(args.output)


if __name__ == "__main__":
    main()
