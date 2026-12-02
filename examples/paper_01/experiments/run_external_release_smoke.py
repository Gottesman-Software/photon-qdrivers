#!/usr/bin/env python3
"""Bounded release smoke tests for software discussed in the JSS article.

The checks exercise one public, host-only path per package. They are not a
cross-platform latency benchmark and do not stand in for vendor hardware.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import platform
from pathlib import Path
from typing import Any, Callable


def version(distribution: str) -> str:
    return importlib.metadata.version(distribution)


def run_case(name: str, distribution: str, path: str, fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    record: dict[str, Any] = {
        "system": name,
        "distribution": distribution,
        "version": version(distribution),
        "tested_path": path,
    }
    try:
        record.update({"status": "passed", "observations": fn()})
    except Exception as exc:  # preserve package/API failures as evidence
        record.update(
            {
                "status": "failed",
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        )
    return record


def pennylane_case() -> dict[str, Any]:
    import numpy as np
    import pennylane as qml

    dev = qml.device("default.qubit", wires=2)

    @qml.qnode(dev)
    def bell_probabilities():
        qml.Hadamard(0)
        qml.CNOT(wires=[0, 1])
        return qml.probs(wires=[0, 1])

    probabilities = np.asarray(bell_probabilities(), dtype=float)
    expected = np.asarray([0.5, 0.0, 0.0, 0.5])
    if not np.allclose(probabilities, expected, atol=1.0e-12):
        raise AssertionError(f"unexpected Bell probabilities: {probabilities.tolist()}")

    try:
        backline_available = importlib.util.find_spec("pennylane.backline") is not None
    except ModuleNotFoundError:
        backline_available = False
    return {
        "bell_probabilities": probabilities.tolist(),
        "backline_in_stable_wheel": backline_available,
        "boundary": "default.qubit host simulation; no Backline transport or accelerator hardware",
    }


def perceval_case() -> dict[str, Any]:
    import perceval as pcvl

    circuit = pcvl.Circuit(2).add((0, 1), pcvl.BS()).add(0, pcvl.PS(0.2))
    simulator = pcvl.Simulator(pcvl.BackendFactory.get_backend("SLOS"))
    simulator.set_circuit(circuit)
    probabilities = simulator.probs(pcvl.BasicState([1, 0]))
    observed = {str(state): float(probability) for state, probability in probabilities.items()}
    if abs(sum(observed.values()) - 1.0) > 1.0e-12:
        raise AssertionError(f"probabilities do not sum to one: {observed}")
    return {
        "output_probabilities": observed,
        "boundary": "local SLOS simulation; no remote processor or detector acquisition",
    }


def qibolab_case() -> dict[str, Any]:
    import qibolab

    sequence = qibolab.PulseSequence()
    sequence.append(
        (
            "drive-0",
            qibolab.Pulse(
                duration=40,
                amplitude=0.5,
                envelope=qibolab.Rectangular(),
                relative_phase=0.0,
            ),
        )
    )
    sequence.append(("drive-0", qibolab.Delay(duration=8)))
    sequence.append(("acq-0", qibolab.Acquisition(duration=32)))
    if len(sequence) != 3 or float(sequence.duration) != 48.0:
        raise AssertionError("unexpected sequence size or duration")
    return {
        "operations": [type(operation).__name__ for _, operation in sequence],
        "sequence_duration": float(sequence.duration),
        "boundary": "typed sequence construction; no controller configuration or hardware execution",
    }


def openqasm_case() -> dict[str, Any]:
    import openqasm3

    source = """OPENQASM 3.0;
include \"stdgates.inc\";
qubit[2] q;
bit[2] c;
h q[0];
cx q[0], q[1];
c = measure q;
"""
    program = openqasm3.parse(source)
    statement_types = [type(statement).__name__ for statement in program.statements]
    if "QuantumGate" not in statement_types or "QuantumMeasurementStatement" not in statement_types:
        raise AssertionError(f"missing parsed operations: {statement_types}")
    return {
        "statement_count": len(program.statements),
        "statement_types": statement_types,
        "boundary": "source parsing only; no target lowering or acquisition result",
    }


def qick_case() -> dict[str, Any]:
    import qick

    exposed = [name for name in ("QickConfig", "QickProgram", "AveragerProgram") if hasattr(qick, name)]
    if len(exposed) != 3:
        raise AssertionError(f"expected host API is incomplete: {exposed}")
    return {
        "exposed_host_api": exposed,
        "boundary": "library import only; program construction requires a board-specific SoC configuration",
    }


def strawberry_case() -> dict[str, Any]:
    import numpy as np
    import strawberryfields as sf
    from strawberryfields.ops import BSgate, Sgate

    program = sf.Program(2)
    with program.context as modes:
        Sgate(0.2) | modes[0]
        BSgate() | (modes[0], modes[1])
    state = sf.Engine("gaussian").run(program).state
    means = np.asarray(state.means(), dtype=float)
    covariance = np.asarray(state.cov(), dtype=float)
    if means.shape != (4,) or covariance.shape != (4, 4):
        raise AssertionError(f"unexpected Gaussian state shapes: {means.shape}, {covariance.shape}")
    if not np.isfinite(means).all() or not np.isfinite(covariance).all():
        raise AssertionError("non-finite Gaussian state")
    return {
        "means": means.tolist(),
        "covariance_shape": list(covariance.shape),
        "boundary": "local Gaussian simulation; no remote processor or detector acquisition",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=("main", "strawberry"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.suite == "main":
        cases = [
            run_case("PennyLane", "pennylane", "two-qubit default.qubit execution", pennylane_case),
            run_case("Perceval", "perceval-quandela", "two-mode SLOS simulation", perceval_case),
            run_case("Qibolab", "qibolab", "typed pulse/acquisition sequence construction", qibolab_case),
            run_case("OpenQASM 3", "openqasm3", "parse a gate-and-measurement program", openqasm_case),
            run_case("QICK", "qick", "load the host API without a board configuration", qick_case),
        ]
    else:
        cases = [
            run_case("Strawberry Fields", "strawberryfields", "two-mode Gaussian simulation", strawberry_case)
        ]

    report = {
        "schema": "qdriver-external-release-smoke-v1",
        "suite": args.suite,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "cases": cases,
        "claim_boundary": (
            "Package-specific smoke tests confirm only the recorded host paths. "
            "They are not a common-workload latency benchmark and do not validate vendor hardware."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    if any(case["status"] != "passed" for case in cases):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
