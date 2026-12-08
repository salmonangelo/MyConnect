from app.integrations.telephony.exotel import ExotelProvider
from app.integrations.telephony.simulator import SimulatedTelephonyProvider
from app.services.telephony_service import ALLOWED_CALL_TRANSITIONS, TERMINAL_CALL_STATES


def test_call_state_machine_terminal_states_cannot_regress():
    for terminal in TERMINAL_CALL_STATES:
        assert ALLOWED_CALL_TRANSITIONS[terminal] == frozenset()
    assert "connected" in ALLOWED_CALL_TRANSITIONS["ringing"]
    assert "completed" in ALLOWED_CALL_TRANSITIONS["connected"]


def test_exotel_and_simulator_status_callback_normalization():
    exotel = ExotelProvider(account_sid="sid", api_key="k", api_token="t", region="in")
    ev = exotel.process_status_callback(
        {
            "CallSid": "exo_123",
            "Status": "in-progress",
            "Direction": "outbound-api",
            "ConversationDuration": "45",
        },
        {},
        {},
    )
    assert ev.normalized_status == "connected"
    assert ev.provider_call_id == "exo_123"
    assert ev.duration_seconds == 45

    sim = SimulatedTelephonyProvider()
    sev = sim.process_status_callback(
        {"CallSid": "sim_999", "Status": "completed", "ConversationDuration": 88},
        {},
        {},
    )
    assert sev.normalized_status == "completed"
    assert sev.recording_source_url == "sim://recording/sim_999"
