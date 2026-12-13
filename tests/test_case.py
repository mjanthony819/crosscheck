import copy
import json
import os

import pytest

from engine.case import CaseError, case_from_dict, load_case

HERE = os.path.dirname(os.path.abspath(__file__))
CASE_PATH = os.path.join(HERE, "..", "data", "bramwell.json")


def raw_case() -> dict:
    with open(CASE_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def test_bundled_case_loads_and_validates():
    case = load_case()
    assert case.id == "bramwell"
    assert case.culprit == "mara"
    assert len(case.suspects) == 5
    assert len(case.proof_links) == 3
    assert case.suspect("mara").name == "Mara Voss"


def test_every_fact_has_a_holder_and_every_link_is_reachable():
    case = load_case()
    for fact in case.facts:
        holders = [s.id for s in case.suspects if s.knowledge(fact.id)]
        assert holders, f"{fact.id} cannot be revealed by anyone"
    for link in case.proof_links:
        for fid in link.facts:
            assert any(s.knowledge(fid) for s in case.suspects)


def test_culprit_must_be_a_suspect():
    raw = raw_case()
    raw["culprit"] = "the butler"
    with pytest.raises(CaseError):
        case_from_dict(raw)


def test_link_may_not_cite_an_unknown_fact():
    raw = raw_case()
    raw["proof_links"][0]["facts"].append("F99")
    with pytest.raises(CaseError):
        case_from_dict(raw)


def test_unknown_gate_is_rejected():
    raw = raw_case()
    raw["suspects"][0]["knows"][0]["gate"] = "trust9"
    with pytest.raises(CaseError):
        case_from_dict(raw)


def test_topic_lie_must_be_one_of_its_values():
    raw = raw_case()
    raw["suspects"][0]["topics"][0]["lie"] = "the moon"
    with pytest.raises(CaseError):
        case_from_dict(raw)


def test_needed_may_not_exceed_available_facts():
    raw = raw_case()
    raw["proof_links"][0]["needed"] = 9
    with pytest.raises(CaseError):
        case_from_dict(raw)


def test_duplicate_suspect_ids_rejected():
    raw = copy.deepcopy(raw_case())
    raw["suspects"].append(copy.deepcopy(raw["suspects"][0]))
    with pytest.raises(CaseError):
        case_from_dict(raw)
