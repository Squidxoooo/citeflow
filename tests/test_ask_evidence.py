"""Regression examples use different names and numbers from the reader evaluation."""

from types import SimpleNamespace

import numpy as np
import pytest

from citeflow.chat import _constraints, _terms, answer_document, normalize
from citeflow.conversation import compose, direct_reply
from citeflow.paper_text import sentences
from citeflow.retrieval import Index


def ask(question, text):
    pages = [{"page_number": 1, "text": text}]
    # Deliberately force a strong semantic match for every sentence.
    encoder = SimpleNamespace(encode=lambda inputs: np.ones((len(inputs), 2)))
    idx = Index([], encoder, embed_passages=False)
    reader = SimpleNamespace(generate=lambda q, t: "CPU")
    return compose(answer_document(idx, reader, pages, question), normalize(question))


def test_only_report_explicit_expansions():
    prompt = "what does arc stand for"
    for text in [
        "We introduced ARC, which stands for Adaptive Routing Control.",
        "We use Adaptive Routing Control (ARC) for this problem.",
    ]:
        result = direct_reply([{"page_number": 2, "text": text}], prompt, [])
        assert result[0]["text"] == "ARC stands for Adaptive Routing Control."
        assert result[0]["source"]["text"] == text
    for text in ("ARC is fast and powerful.", "We used a tracking method (ARC) for both trials."):
        assert direct_reply([{"page_number": 2, "text": text}], prompt, []) == []


@pytest.mark.parametrize(
    "question, unrelated",
    [
        ("How long did training take?", "Training finished in second place by 6 points."),
        ("How much water did the center consume?", "The center consumed 300 kWh of electricity."),
        (
            "What error rate did the model achieve on aerial images?",
            "The model has a 4% error rate on underwater images.",
        ),
        ("How many sensors were installed?", "We installed our system on seven trains."),
        ("When did the event occur?", "The event was observed with 32 instruments."),
        ("What was the temperature of the star?", "The star has a mass of 20 solar masses."),
        (
            "What were the emissions for generating images with ACE-4?",
            "The emissions for generating images with ACE-3 were 400 tons.",
        ),
    ],
)
def test_unsupported_quantity_or_scope(question, unrelated):
    assert not ask(question, unrelated)


def test_numeric_evidence_must_match_the_property_before_ranking():
    text = "The simulation placed second by 50 points. The simulation took 2.5 hours on a CPU."
    result = ask("How long did the simulation take?", text)
    assert result[0]["text"] == "The simulation took 2.5 hours on a CPU."
    assert result[0]["source"]["char_end"] == len(text)


def test_keep_the_evidence_even_if_the_model_picks_an_unrelated_acronym():
    text = "The researchers used a CPU to analyze traffic recordings."
    assert "traffic recordings" in ask("What did the researchers analyze?", text)[0]["text"]


def test_footnote_boundary_and_section_heading_preserve_citations():
    text = "II. DATA\nA trial ran on sixteen devices (two racks).12 A second trial ran on four."
    first, second = sentences([{"text": text, "page_number": 3}])
    assert first.text == "A trial ran on sixteen devices (two racks)."
    assert text[second.char_start : second.char_end] == second.text == "A second trial ran on four."


def test_match_measurement_in_context():
    _, check = _constraints(
        "what was the error rate on outdoor images", "What was the error rate on outdoor images?"
    )
    answer = "We report an error rate of 3.2%."
    assert check(answer, _terms(answer), "Results on outdoor images")
    assert not check(answer, _terms(answer), "Results on indoor images")


def test_compound_initials_must_match_the_word_prefixes():
    question = "what does afima stand for"
    for noun in ("Field", "Remote"):
        text = f"We use Adaptive {noun} Mapping (AFiMa) in our tests."
        result = direct_reply([{"page_number": 1, "text": text}], question, [])
        if noun == "Field":
            assert result[0]["text"] == "AFiMa stands for Adaptive Field Mapping."
        else:
            assert result == []


@pytest.mark.parametrize(
    "question,text",
    [
        ("How many rings does the planet have?", "The planet has visible rings and 4 moons."),
        ("How did road traffic change during the flood?", "Road traffic increased on weekdays."),
        ("What was the accuracy of ACE-4?", "The accuracy of ACE-40 was 93%."),
        ("What was the lead concentration?", "The measured salt concentration was 2%."),
    ],
)
def test_unsupported_specifics(question, text):
    assert not ask(question, text)


def test_preserve_explanation_after_abbreviation():
    text = "The first reading was biased, i.e. it consistently overstated the value."
    assert next(sentences([{"text": text, "page_number": 1}])).text == text


def test_rate_as_a_verb_is_not_a_measurement_qualifier():
    text = "Participants gave each painting a score from one to five."
    _, check = _constraints("what scale did workers use to rate each painting", "")
    assert check(text, _terms(text), "")


def test_pdf_can_join_two_parts_of_a_name():
    text = "In this experiment ArcMax ran for 34 hours."
    assert ask("How long did Arc Max run?", text)
    assert not ask("How long did Arc Pro run?", text)


def test_conditional_when_is_not_a_date():
    text = "A track is considered complete if every waypoint has a timestamp."
    assert ask("When is a track considered complete?", text)
    assert not ask("What years did the track survey cover?", text)


def test_do_not_report_elapsed_time_for_another_input_size():
    text = "It took an hour to process 8 million rows."
    assert ask("How long did it take to process 8 million rows?", text)
    assert not ask("How long did it take to process 3 million rows?", text)


def test_types_are_not_observation_counts():
    text = "The survey included four types of acoustic recordings."
    assert not ask("How many acoustic recordings were included?", text)
    assert ask("How many types of acoustic recordings were included?", text)


def test_counts_with_no_auxiliary_verb():
    text = "The survey reached 800 students in 2020."
    assert not ask("How many graduates actually found jobs after the survey?", text)
    assert ask("How many students participated?", "In all, 800 students participated.")


def test_relation_requires_both_subjects():
    q = "What relationship was found between rainfall and yield?"
    assert not ask(q, "The relationship between sunlight and yield was weak.")
    assert ask(q, "There was a positive relationship between rainfall and yield.")


def test_duration_question_cannot_be_answered_with_distance():
    assert not ask("What is the orbital period of Y-15?", "Y-15 traveled 10 million miles.")


def test_keep_negated_distinction_intact():
    text = "The survey measures travel without distinguishing between commuting and shopping."
    assert "without" in ask("Does the survey distinguish commuting from shopping?", text)[0]["text"]


def test_generic_list_and_size_mentions_are_insufficient():
    assert not ask("Which classifiers did they use?", "We used several classifiers in the study.")
    assert not ask("How big is the dataset?", "The dataset was too big to fit in memory.")
    assert ask("Which classifiers did they use?", "We used two classifiers, SVM and KNN.")
    assert ask("How big is the dataset?", "The dataset contains 2,500 recordings.")
