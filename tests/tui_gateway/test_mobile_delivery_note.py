from types import SimpleNamespace

from tui_gateway.prompt_turn import _mobile_delivery_note


def test_mobile_delivery_note_is_scoped_to_ethos_mobile_and_covers_file_delivery():
    mobile = {"transport": SimpleNamespace(wire_mode="ethos-manus-v1")}
    note = _mobile_delivery_note(mobile)

    assert note is not None
    assert "opening sentence" in note
    assert "write_file" in note
    assert "do not paste the file's contents" in note
    assert "clear Arabic" in note
    assert _mobile_delivery_note({"transport": SimpleNamespace(wire_mode=None)}) is None
    assert _mobile_delivery_note({}) is None
