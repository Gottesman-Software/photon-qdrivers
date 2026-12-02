# Current-release host checks

These bounded checks support Table 1 of the JSS article. They record behavior
observed on 23 November 2026 on an arm64 Mac Studio running macOS 15.7.4 and
Python 3.14.7. The checks are not a common-workload latency benchmark and do
not validate vendor hardware.

The main environment contained PennyLane 0.45.1, Perceval 1.3.1, Qibolab
0.2.18, OpenQASM 3 1.0.2, and QICK 0.2.450. Each recorded host path passed.
PennyLane's stable wheel did not expose the Backline module.

Strawberry Fields 0.23.0 was evaluated in a separate environment to avoid
dependency conflicts. Its import failed because that release requested
`scipy.integrate.simps`, which is unavailable in SciPy 1.18.1. This result is
specific to the recorded Python and SciPy environment; it does not establish
incompatibility with older supported combinations. The failure is preserved in
`strawberry_results.json`.

Files:

- `../run_external_release_smoke.py`: executable test definition.
- `main_results.json`: five passing bounded checks.
- `strawberry_results.json`: preserved import failure and exact exception.
- `manifest.json`: SHA-256 hashes and execution boundary.
