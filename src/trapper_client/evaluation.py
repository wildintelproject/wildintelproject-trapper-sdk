# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Evaluate the classifications of a model (AI) against the approved result of the people (**Trapper v2 only**).

The criteria, which the guide ``guide/evaluation.md`` repeats:

1. **Truth.** The approved result of each resource. A resource with none is left out of the scores, and the report
   lists them in ``no_truth``. The SDK does no vote of its own.
2. **Pairing.** By resource (the final classification). One model at a time (``ai_provider`` or ``ai_run``): the
   results of two models would give a figure that means nothing. A resource of the truth that the model did not
   classify is *not predicted*: it counts against recall, it is not dropped.
3. **Scoring.** By resource and species: the *set* of labels that the truth has against the set that the model gave.
   In both is a hit, only in the model a false positive, only in the truth a false negative. Counts and the
   individual animals are not scored. A resource without observations, and an observation of type ``blank``, is the
   label ``blank``; ``human`` and ``vehicle`` are their own labels.
4. **Species the project or the model does not have.** A label of the truth that the model did not give is a false
   negative; one that the model gave and is not in the truth is a false positive, with a row of its own. ``normalize``
   maps the species to a higher rank (``lambda name: name.split()[0]`` is the genus) before comparing.
5. **Confidence.** A prediction under ``threshold`` is no prediction. An observation without a confidence always
   passes it.

Example::

    from trapper_client.evaluation import evaluate_ai

    report = evaluate_ai(client, project=1, ai_provider=3)
    print(report)
    report.by_species          # precision, recall, f1 and support of each label
    report.matrix              # a pandas DataFrame (needs the ``data`` extra)
    report.sweep([0.3, 0.5, 0.8])
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping

__all__ = ["BLANK", "NO_PREDICTION", "NOT_IN_TRUTH", "SpeciesScore", "EvaluationReport", "evaluate", "evaluate_ai"]

BLANK = "blank"
#: Row/column of the matrix: the truth had the label and the model gave nothing to pair with it.
NO_PREDICTION = "<no prediction>"
#: Row of the matrix: the model gave a label that the truth did not have, and there was nothing to pair it with.
NOT_IN_TRUTH = "<not in truth>"


def _get(obj: Any, name: str) -> Any:
    """An attribute of an observation, whatever its shape: a dict, a model, or a ``{"value": ...}`` wrapper."""
    value = obj.get(name) if isinstance(obj, Mapping) else getattr(obj, name, None)
    if isinstance(value, Mapping) and "value" in value:
        return value["value"]
    return getattr(value, "value", value)


def _label(obs: Any) -> str:
    kind = str(_get(obs, "observation_type") or "animal").lower()
    if kind != "animal":
        return kind
    species = _get(obs, "species")
    return str(species) if species not in (None, "", "None") else "animal"


def _confidence(obs: Any) -> float | None:
    for name in ("confidence", "classification_confidence"):
        value = _get(obs, name)
        if value not in (None, ""):
            try:
                return float(value)
            except (TypeError, ValueError):
                return None
    return None


def _read(observations: Iterable[Any], normalize: Callable[[str], str] | None) -> list[tuple[str, float | None]]:
    """The ``(label, confidence)`` of each observation; none at all is a blank resource."""
    rows = []
    for obs in observations:
        label = _label(obs)
        if normalize is not None and label not in (BLANK, "human", "vehicle", "animal"):
            label = normalize(label)
        rows.append((label, _confidence(obs)))
    return rows or [(BLANK, None)]


@dataclass(frozen=True)
class SpeciesScore:
    """The scores of one label, over the resources scored.

    Attributes:
        species: The label (a latin name, or ``blank``, ``human``...).
        tp: Resources where the truth and the model both had it.
        fp: Resources where only the model had it.
        fn: Resources where only the truth had it (a resource the model did not classify counts here).
        precision: ``tp / (tp + fp)``; ``None`` if the model never gave it.
        recall: ``tp / (tp + fn)``; ``None`` if the truth never had it.
        f1: Their harmonic mean; ``None`` if either is.
    """

    species: str
    tp: int
    fp: int
    fn: int
    precision: float | None
    recall: float | None
    f1: float | None

    @property
    def support(self) -> int:
        """Resources whose truth has the label."""
        return self.tp + self.fn


def _ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def _score_of(species: str, tp: int, fp: int, fn: int) -> SpeciesScore:
    precision, recall = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    f1 = None if precision is None or recall is None or precision + recall == 0 else 2 * precision * recall / (precision + recall)
    return SpeciesScore(species, tp, fp, fn, precision, recall, f1)


def _pandas() -> Any:
    try:
        import pandas
    except ImportError as exc:
        raise ImportError('pandas is needed for this table: pip install "wildintel-trapper-sdk[data]"') from exc
    return pandas


@dataclass
class EvaluationReport:
    """What :func:`evaluate` found.

    Attributes:
        threshold: The confidence threshold the report is scored at (``None``: every prediction counts).
        resources: Resources scored: those with an approved result.
        not_predicted: Keys of the resources with a result that the model did not classify.
        no_truth: Keys of the resources the model classified that have no approved result (not scored).
    """

    threshold: float | None
    resources: int
    not_predicted: list[Any]
    no_truth: list[Any]
    _truth: dict[Any, set[str]] = field(repr=False, default_factory=dict)
    _predicted: dict[Any, list[tuple[str, float | None]]] = field(repr=False, default_factory=dict)

    def _tally(self, threshold: float | None) -> tuple[Counter, dict[str, list[int]]]:
        """The matrix cells and the ``[tp, fp, fn]`` of each label at ``threshold``."""
        cells: Counter = Counter()
        counts: dict[str, list[int]] = {}

        def row(label: str) -> list[int]:
            return counts.setdefault(label, [0, 0, 0])

        for key, truth in self._truth.items():
            given = {label for label, conf in self._predicted.get(key, [])
                     if threshold is None or conf is None or conf >= threshold}
            for label in truth & given:
                cells[(label, label)] += 1
                row(label)[0] += 1
            missed, extra = sorted(truth - given), sorted(given - truth)
            for label in missed:
                row(label)[2] += 1
            for label in extra:
                row(label)[1] += 1
            if len(missed) == 1 and len(extra) == 1:  # one wrong each side: nothing to guess
                cells[(missed[0], extra[0])] += 1
            else:
                cells.update({(label, NO_PREDICTION): 1 for label in missed})
                cells.update({(NOT_IN_TRUTH, label): 1 for label in extra})
        return cells, counts

    @property
    def confusion(self) -> dict[tuple[str, str], int]:
        """The cells of the matrix, as ``{(truth, prediction): resources}``.

        A resource that the model got wrong in exactly one label is counted at ``(truth label, predicted label)``.
        When a resource has more or fewer wrong labels on one side than on the other nothing can be paired: each
        missed label is at ``(label, NO_PREDICTION)`` and each extra one at ``(NOT_IN_TRUTH, label)``. The scores
        of each label do not depend on this pairing.
        """
        return dict(self._tally(self.threshold)[0])

    @property
    def matrix(self) -> Any:
        """The confusion matrix as a pandas ``DataFrame``: the truth in the rows, the model's label in the columns.

        Raises:
            ImportError: pandas is not installed (``pip install "wildintel-trapper-sdk[data]"``).
        """
        pandas = _pandas()
        cells = self.confusion
        labels = sorted({t for t, _ in cells} | {p for _, p in cells}, key=lambda x: (x.startswith("<"), x))
        frame = pandas.DataFrame(0, index=[x for x in labels if x != NO_PREDICTION],
                                 columns=[x for x in labels if x != NOT_IN_TRUTH])
        for (truth, given), n in cells.items():
            frame.loc[truth, given] = n
        return frame

    @property
    def by_species(self) -> list[SpeciesScore]:
        """The scores of each label, the most frequent in the truth first."""
        return self._scores(self.threshold)

    def _scores(self, threshold: float | None) -> list[SpeciesScore]:
        counts = self._tally(threshold)[1]
        scores = [_score_of(label, *values) for label, values in counts.items()]
        return sorted(scores, key=lambda s: (-s.support, s.species))

    @property
    def overall(self) -> SpeciesScore:
        """The scores over all the labels together (micro average)."""
        return self._overall(self.by_species)

    @staticmethod
    def _overall(scores: list[SpeciesScore]) -> SpeciesScore:
        return _score_of("<all>", sum(s.tp for s in scores), sum(s.fp for s in scores), sum(s.fn for s in scores))

    def sweep(self, thresholds: Iterable[float]) -> list[dict[str, Any]]:
        """The scores at each confidence threshold: how precision and recall change as the model is asked to be surer.

        Args:
            thresholds: Values from 0 to 1.

        Returns:
            One dict per threshold and label (``threshold``, ``species``, ``tp``, ``fp``, ``fn``, ``precision``,
            ``recall``, ``f1``, ``support``), with the label ``<all>`` for the total.
        """
        rows = []
        for threshold in thresholds:
            scores = self._scores(threshold)
            for score in [self._overall(scores), *scores]:
                rows.append({"threshold": threshold, "species": score.species, "tp": score.tp, "fp": score.fp,
                             "fn": score.fn, "precision": score.precision, "recall": score.recall, "f1": score.f1,
                             "support": score.support})
        return rows

    def to_dataframe(self) -> Any:
        """The scores of each label as a pandas ``DataFrame`` (see :attr:`by_species`)."""
        pandas = _pandas()
        return pandas.DataFrame([{"species": s.species, "tp": s.tp, "fp": s.fp, "fn": s.fn, "precision": s.precision,
                                  "recall": s.recall, "f1": s.f1, "support": s.support} for s in self.by_species])

    def __str__(self) -> str:
        def fmt(value: float | None) -> str:
            return "-" if value is None else f"{value:.2f}"

        total = self.overall
        lines = [f"{self.resources} resources scored, {len(self.not_predicted)} not predicted by the model, "
                 f"{len(self.no_truth)} left out without an approved result"
                 + ("" if self.threshold is None else f" (confidence >= {self.threshold})"),
                 f"{'species':32} {'precision':>9} {'recall':>7} {'f1':>5} {'support':>8}"]
        for score in [total, *self.by_species]:
            lines.append(f"{score.species:32} {fmt(score.precision):>9} {fmt(score.recall):>7} {fmt(score.f1):>5} {score.support:>8}")
        return "\n".join(lines)


def evaluate(
    truth: Mapping[Any, Iterable[Any]],
    predictions: Mapping[Any, Iterable[Any]],
    threshold: float | None = None,
    normalize: Callable[[str], str] | None = None,
) -> EvaluationReport:
    """Score the observations of a model against the truth, by resource. See the module for the criteria.

    Args:
        truth: The observations of each resource that has an approved result, by the key of the resource (anything
            that is the same on both sides). An observation is a model of the SDK or a dict with
            ``observation_type``, ``species`` and, for a prediction, ``confidence``. An empty list is a blank resource.
        predictions: The observations of the model for each resource it classified.
        threshold: A prediction with a lower ``confidence`` is no prediction.
        normalize: Maps a species name to the rank to compare at.

    Returns:
        The :class:`EvaluationReport`.
    """
    truth_labels = {key: {label for label, _ in _read(obs, normalize)} for key, obs in truth.items()}
    predicted = {key: _read(obs, normalize) for key, obs in predictions.items()}
    return EvaluationReport(
        threshold=threshold,
        resources=len(truth_labels),
        not_predicted=[key for key in truth_labels if key not in predicted],
        no_truth=[key for key in predicted if key not in truth_labels],
        _truth=truth_labels,
        _predicted=predicted,
    )


def evaluate_ai(
    client: Any,
    project: int,
    *,
    ai_provider: int | None = None,
    ai_run: str | None = None,
    threshold: float | None = None,
    normalize: Callable[[str], str] | None = None,
) -> EvaluationReport:
    """Evaluate one model of a classification project against the approved results (**Trapper v2 only**).

    Reads the approved classifications of the project and the AI classifications of the model, every page of both. When
    the model has more than one classification of a resource (two runs), the latest (the highest ``pk``) is used.

    Args:
        client: The client.
        project: Classification project.
        ai_provider: The model (``ai_provider`` of the AI classifications).
        ai_run: Or one run of it (``ai_run``). One of the two is needed: models are not mixed.
        threshold: A prediction with a lower confidence is no prediction.
        normalize: Maps a species name to the rank to compare at.

    Returns:
        The :class:`EvaluationReport`.

    Raises:
        UnsupportedVersionError: On Trapper v1.
        ValueError: Neither ``ai_provider`` nor ``ai_run`` is given.
    """
    from trapper_client.components._annotations import require_new_api

    require_new_api(client, "evaluate_ai")
    if ai_provider is None and ai_run is None:
        raise ValueError("give ai_provider or ai_run: the results of two models are not mixed")
    filters = {k: v for k, v in (("ai_provider", ai_provider), ("ai_run", ai_run)) if v is not None}
    truth = {c.pk: c.dynamic_attrs for c in client.classification_results.where(project=project, approved=True)}
    latest: dict[Any, Any] = {}
    for ai in client.ai_classifications.where(project=project, **filters):
        key = ai.final_classification
        if key is not None and (key not in latest or ai.pk > latest[key].pk):
            latest[key] = ai
    return evaluate(truth, {key: ai.dynamic_attrs for key, ai in latest.items()}, threshold, normalize)
