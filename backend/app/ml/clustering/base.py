"""The result shape shared by every clustering algorithm."""

from dataclasses import dataclass

from app.ml.common import IntArray, Notice
from app.ml.evaluation.agreement import ClusterSummary
from app.ml.evaluation.metrics import Evaluation


@dataclass(frozen=True)
class ClusterRun[ModelT]:
    labels: IntArray
    summary: ClusterSummary
    evaluation: Evaluation
    model: ModelT
    """Algorithm-specific outputs."""
    fit_ms: float
    """Wall-clock time of the fit alone, on this machine."""
    warnings: list[Notice]
