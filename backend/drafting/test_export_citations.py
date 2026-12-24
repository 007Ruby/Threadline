"""How citations are written: once per appendix in a sentence, before the closing stop, never for internal facts."""
from types import SimpleNamespace

from drafting.export import _with_citations, citations


def test_each_appendix_is_cited_once_per_sentence_and_internal_facts_never():
    a, b = SimpleNamespace(letter="A"), SimpleNamespace(letter="B")
    facts = {
        "F1": {"item_id": "x", "internal": False}, "F2": {"item_id": "x", "internal": False},
        "F3": {"item_id": "y", "internal": False}, "F4": {"item_id": "z", "internal": True}, "F5": {"item_id": None},
    }
    found = citations({"facts": ["F1", "F4", "F2", "F3", "F5"]}, facts, {"x": a, "y": b, "z": SimpleNamespace(letter="C")})
    assert [(appendix.letter, key) for appendix, key in found] == [("A", "F1"), ("B", "F3")]


def test_citations_go_before_the_closing_stop():
    assert _with_citations("The gearbox failed.", ["(Appendix A, page 3)"]) == "The gearbox failed (Appendix A, page 3)."
    assert _with_citations("Why not?", ["(Appendix A)", "(Appendix B)"]) == "Why not (Appendix A); (Appendix B)?"
    assert _with_citations("No stop", ["(Appendix A)"]) == "No stop (Appendix A)"
    assert _with_citations("Uncited.", []) == "Uncited."
