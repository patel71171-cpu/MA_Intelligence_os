"""Compatibility alias for the Synopsys/ANSYS bundle assembler.

The implementation lives in :mod:`src.flagship`; this module keeps the
historical ``src.primary`` import path working for the test suite, the
deliverables script and :func:`src.fairness.engine.run_fairness_differential`.
"""

from __future__ import annotations

from src.flagship import AS_OF, build_flagship_bundle

__all__ = ["AS_OF", "build_flagship_bundle"]
