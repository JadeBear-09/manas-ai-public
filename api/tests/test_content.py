from manas_ai.content.validate import validate
from manas_ai.scoring.identifiability import identifiability_report


def test_content_is_valid(content):
    assert validate(content) == []


def test_every_type_is_recovered_from_its_own_profile(content):
    report = identifiability_report(content)
    assert report.confusions == {}
    assert report.recovered == report.total == 16


def test_sixteen_types_in_classical_split(content):
    by_guna = {}
    for t in content.types.types:
        by_guna.setdefault(t.guna, []).append(t.id)
    assert {g: len(v) for g, v in by_guna.items()} == {"sattva": 7, "rajas": 6, "tamas": 3}
