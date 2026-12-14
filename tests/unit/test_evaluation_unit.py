"""Evaluate a model against the approved results. No server needed."""
from __future__ import annotations

from types import SimpleNamespace as NS
from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.evaluation import (
    BLANK, NO_PREDICTION, NOT_IN_TRUTH, evaluate, evaluate_ai,
)
from trapper_client.schemas.classifications import DynamicAttr
from trapper_client.schemas.user_classifications import UserObservationAttr


def animal(species, confidence=None):
    return {"observation_type": "animal", "species": species} | ({} if confidence is None else {"confidence": confidence})


FOX, LYNX, BOAR = "Vulpes vulpes", "Lynx pardinus", "Sus scrofa"


def score(report, species):
    return next(s for s in report.by_species if s.species == species)


def test_a_hit_a_miss_and_a_false_positive():
    report = evaluate(
        truth={1: [animal(FOX)], 2: [animal(LYNX)], 3: [animal(BOAR)]},
        predictions={1: [animal(FOX, .9)], 2: [animal(FOX, .8)], 3: [animal(BOAR, .7)]},
    )

    assert (score(report, FOX).tp, score(report, FOX).fp, score(report, FOX).fn) == (1, 1, 0)
    assert (score(report, LYNX).tp, score(report, LYNX).fn) == (0, 1)
    assert score(report, FOX).precision == 0.5 and score(report, FOX).recall == 1.0
    assert score(report, BOAR).f1 == 1.0
    assert report.confusion == {(FOX, FOX): 1, (BOAR, BOAR): 1, (LYNX, FOX): 1}  # one wrong label each side: paired


def test_a_resource_the_model_did_not_classify_counts_against_recall_and_is_listed():
    report = evaluate(truth={1: [animal(FOX)], 2: [animal(FOX)]}, predictions={1: [animal(FOX)]})

    assert report.not_predicted == [2] and score(report, FOX).recall == 0.5
    assert report.confusion[(FOX, NO_PREDICTION)] == 1


def test_a_prediction_of_a_resource_without_a_truth_is_left_out_and_listed():
    report = evaluate(truth={1: [animal(FOX)]}, predictions={1: [animal(FOX)], 9: [animal(LYNX)]})

    assert report.no_truth == [9] and report.resources == 1
    assert all(s.species != LYNX for s in report.by_species)


def test_it_is_scored_by_species_not_by_count_nor_animal():
    two = [animal(FOX), animal(FOX)]
    report = evaluate(truth={1: two}, predictions={1: [animal(FOX)]})

    assert (score(report, FOX).tp, score(report, FOX).fp, score(report, FOX).fn) == (1, 0, 0)


def test_blank_human_and_a_resource_without_observations():
    report = evaluate(
        truth={1: [], 2: [{"observation_type": "blank"}], 3: [{"observation_type": "human"}]},
        predictions={1: [], 2: [animal(FOX)], 3: [{"observation_type": "human"}]},
    )

    assert score(report, BLANK).support == 2 and score(report, BLANK).tp == 1
    assert score(report, "human").tp == 1 and score(report, FOX).fp == 1
    assert report.confusion[(BLANK, FOX)] == 1


def test_several_wrong_labels_are_not_paired_by_guessing():
    report = evaluate(truth={1: [animal(FOX), animal(LYNX)]}, predictions={1: [animal(BOAR)]})

    assert report.confusion == {(FOX, NO_PREDICTION): 1, (LYNX, NO_PREDICTION): 1, (NOT_IN_TRUTH, BOAR): 1}
    assert score(report, BOAR).fp == 1 and score(report, FOX).fn == 1


def test_the_threshold_turns_a_prediction_into_no_prediction():
    data = dict(truth={1: [animal(FOX)], 2: [animal(FOX)]},
                predictions={1: [animal(FOX, .9)], 2: [animal(FOX, .4)]})

    assert score(evaluate(**data), FOX).recall == 1.0
    assert score(evaluate(**data, threshold=.5), FOX).recall == 0.5
    assert evaluate(**data, threshold=.5).threshold == .5


def test_an_observation_without_a_confidence_always_passes_the_threshold():
    report = evaluate(truth={1: [animal(FOX)]}, predictions={1: [animal(FOX)]}, threshold=.99)

    assert score(report, FOX).tp == 1


def test_sweep_has_a_row_per_threshold_and_label_with_a_total():
    report = evaluate(truth={1: [animal(FOX)], 2: [animal(FOX)]},
                      predictions={1: [animal(FOX, .9)], 2: [animal(FOX, .4)]})

    rows = report.sweep([0.0, 0.5, 0.95])
    by = {(r["threshold"], r["species"]): r for r in rows}

    assert by[(0.0, "<all>")]["recall"] == 1.0 and by[(0.5, "<all>")]["recall"] == 0.5
    assert by[(0.95, FOX)]["precision"] is None and by[(0.95, FOX)]["recall"] == 0.0
    assert len(rows) == 6


def test_normalize_compares_at_a_higher_rank():
    genus = lambda name: name.split()[0]  # noqa: E731
    data = dict(truth={1: [animal("Lynx pardinus")]}, predictions={1: [animal("Lynx lynx")]})

    assert score(evaluate(**data), "Lynx pardinus").recall == 0.0
    assert score(evaluate(**data, normalize=genus), "Lynx").recall == 1.0


def test_metrics_of_a_label_never_seen_are_none_not_a_division_error():
    report = evaluate(truth={1: [animal(FOX)]}, predictions={1: [animal(LYNX)]})

    assert score(report, LYNX).recall is None and score(report, LYNX).precision == 0.0
    assert score(report, FOX).precision is None and score(report, FOX).f1 is None


def test_it_reads_the_models_of_the_sdk_in_both_shapes():
    people = [DynamicAttr.model_validate({"observation_type": "animal", "species": {"latin_name": FOX, "id": 1}})]
    model = [UserObservationAttr(observation_type="animal", species=FOX, classification_confidence="0.93", confidence=0.93)]

    report = evaluate(truth={1: people}, predictions={1: model}, threshold=.9)

    assert score(report, FOX).tp == 1


def test_the_matrix_and_the_table_need_pandas_and_have_the_labels():
    pytest.importorskip("pandas")
    report = evaluate(truth={1: [animal(FOX)], 2: [animal(LYNX)]}, predictions={1: [animal(FOX)]})

    matrix = report.matrix
    assert matrix.loc[FOX, FOX] == 1 and matrix.loc[LYNX, NO_PREDICTION] == 1
    assert list(report.to_dataframe()["species"]) == sorted(["Lynx pardinus", FOX])
    assert NO_PREDICTION not in matrix.index and NOT_IN_TRUTH not in matrix.columns


def test_str_summarises_and_lists_the_total_first():
    text = str(evaluate(truth={1: [animal(FOX)]}, predictions={}))

    assert "1 resources scored, 1 not predicted" in text and text.splitlines()[2].startswith("<all>")


class TestEvaluateAI:
    @staticmethod
    def _client(final, ais, flavor="ninja"):
        client = MagicMock(api_flavor=flavor)
        client.classification_results.where.return_value = final
        client.ai_classifications.where.return_value = ais
        return client

    def test_it_reads_approved_results_and_one_model_and_takes_the_latest_run(self):
        final = [NS(pk=1, dynamic_attrs=[animal(FOX)]), NS(pk=2, dynamic_attrs=[animal(LYNX)])]
        ais = [NS(pk=10, final_classification=1, dynamic_attrs=[animal(LYNX)]),
               NS(pk=11, final_classification=1, dynamic_attrs=[animal(FOX)]),  # the later run wins
               NS(pk=12, final_classification=None, dynamic_attrs=[animal(BOAR)])]
        client = self._client(final, ais)

        report = evaluate_ai(client, 7, ai_provider=3)

        client.classification_results.where.assert_called_once_with(project=7, approved=True)
        client.ai_classifications.where.assert_called_once_with(project=7, ai_provider=3)
        assert score(report, FOX).tp == 1 and report.not_predicted == [2]

    def test_a_run_can_be_given_instead_of_a_provider(self):
        client = self._client([], [])

        evaluate_ai(client, 7, ai_run="abc")

        client.ai_classifications.where.assert_called_once_with(project=7, ai_run="abc")

    def test_a_model_is_needed_and_v1_is_refused(self):
        with pytest.raises(ValueError, match="ai_provider or ai_run"):
            evaluate_ai(self._client([], []), 7)
        with pytest.raises(err.UnsupportedVersionError):
            evaluate_ai(self._client([], [], flavor="legacy"), 7, ai_provider=1)
