import pytest

from src.field_contract import WorkOrder


def test_contract_waits_for_completed_dispatch_and_follow_up():
    ready = WorkOrder("WO-1", "Lee", "completed", ("arrival.jpg",), "Explain relay replacement.")
    waiting = WorkOrder("WO-2", "Lee", "en_route", ("arrival.jpg",), "Explain relay replacement.")
    missing_notes = WorkOrder("WO-3", "Lee", "completed", ("arrival.jpg",), " ")

    assert ready.ready_to_sign() is True
    assert waiting.ready_to_sign() is False
    assert missing_notes.ready_to_sign() is False
