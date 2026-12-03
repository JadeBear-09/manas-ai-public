import pytest

from manas_ai.knowledge.retriever import Retriever, stem


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("procrastinating", "procrastination"),
        ("meditating", "meditation"),
        ("doshas", "dosha"),
        ("eating", "eat"),
        ("focuses", "focus"),
    ],
)
def test_word_forms_meet(a, b):
    assert stem(a) == stem(b)


def test_words_ending_in_s_that_are_not_plurals_stay_whole():
    assert stem("stress") == "stress" and stem("anxious") == "anxious" and stem("focus") == "focus"


def test_devanagari_is_never_stemmed():
    assert stem("नींदें") == "नींदें"


def top_ids(content, query, k=2):
    return [h.passage.id for h in Retriever(content).search(query, k=k)]


def test_topic_passage_beats_a_type_that_mentions_it_in_passing(content):
    # Before tags were weighted, the Matsya type description came first for this question.
    assert "CS-SU-21.36" in top_ids(content, "What does Charaka say about sleep?")
    assert top_ids(content, "What does Charaka say about sleep?")[0] != "CS-SHA-4.39.2"


def test_question_filler_does_not_match(content):
    assert top_ids(content, "what does it say about") == []


def test_inflected_question_finds_the_tagged_passage(content):
    assert top_ids(content, "I keep procrastinating and scrolling my phone", k=1) == ["CS-SU-8.27"]
