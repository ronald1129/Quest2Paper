"""Lossless API evidence normalization at the text-based handoff boundary."""
import json
from .core import PipelineError


def evidence_text(value):
    """Preserve existing text; encode nonempty JSON objects deterministically.

    This validates representation only. It does not verify scientific evidence
    or turn a failed review into a passing one.
    """
    if isinstance(value, str) and value.strip():
        return value
    if isinstance(value, dict) and value:
        try:
            return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError, OverflowError) as exc:
            raise PipelineError("Evidence object must contain finite JSON-compatible values") from exc
    raise PipelineError("Evidence must be nonempty text or a nonempty JSON object")
