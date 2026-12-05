# Verification Log

Environment: Python 3.13.14, pytest 9.2.0, Windows; no third-party runtime deps.
Raw outputs of the authoritative runs are embedded in the delivery body and in
the submit receipt; this file records the command map only.

| Gate | Command |
|---|---|
| Full suite | `python -m pytest tests/ -v` |
| Per-AC gates | `python verify_gates.py` |
| Schema/privacy/replay | covered by the full suite |

No screenshots or local-only evidence are used.
