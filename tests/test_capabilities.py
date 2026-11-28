from securespec.capabilities import extract_capabilities


def test_unknown_tags_rejected():
    fake = lambda *a: '{"capabilities": ["authentication", "make_coffee"], "rationale": ""}'
    ok, bad = extract_capabilities("Users can log in and view invoices by id", call=fake)
    assert ok == ["authentication"] and bad == ["make_coffee"]