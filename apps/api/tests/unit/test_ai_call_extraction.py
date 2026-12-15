from datetime import UTC, datetime

from app.integrations.ai.sarvam import (
    build_ai_call_prompt,
    extract_fields_from_transcript,
    generate_simulated_transcript,
    map_interest_to_crm,
)


def test_build_prompt_and_simulated_transcript_extraction():
    prompt = build_ai_call_prompt(
        lead_name="Arjun Kumar",
        phone="+919840012345",
        goal="Weight Loss",
        branch_name="SLAM Kilpauk",
    )
    assert "Arjun Kumar" in prompt
    assert "Weight Loss" in prompt
    assert "SLAM Kilpauk" in prompt

    transcript = generate_simulated_transcript(lead_name="Arjun Kumar", goal="Weight Loss")
    assert "Agent: Hi Arjun Kumar, calling about your fitness goal." in transcript
    assert "Satisfaction: 4" in transcript

    ref_dt = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)  # Tuesday
    extracted = extract_fields_from_transcript(
        transcript, default_goal="Weight Loss", reference_dt=ref_dt
    )
    assert extracted["interest_level"] == 4
    assert extracted["lead_status"] == "Interested"
    assert extracted["suggested_disposition"] == "Interested"
    assert "morning batch" in extracted["goal_confirmed"].lower()
    assert extracted["preferred_callback_time"] is not None
    cb = datetime.fromisoformat(extracted["preferred_callback_time"])
    assert cb.weekday() == 0  # Monday
    assert cb.hour == 10
    assert "start next week" in extracted["notes"]


def test_interest_level_to_crm_mapping():
    assert map_interest_to_crm(5) == ("Interested", "Interested")
    assert map_interest_to_crm(4) == ("Interested", "Interested")
    assert map_interest_to_crm(3) == ("Follow-up", "Follow-up Required")
    assert map_interest_to_crm(2) == ("Not Interested", "Not Interested")
    assert map_interest_to_crm(1) == ("Not Interested", "Not Interested")
