"""Persistent execution and acceptance controls for research-paper-pipeline."""

from .core import Pipeline, PipelineError, DEFAULT_STAGES

__all__ = ["Pipeline", "PipelineError", "DEFAULT_STAGES"]
