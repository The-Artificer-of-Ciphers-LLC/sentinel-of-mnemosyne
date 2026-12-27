"""Unit tests for Phase 52 routine models, pedagogy helpers, and AI-SPEC guardrails."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.pedagogy import (
    allocate_time_budget,
    build_periodization_skeleton,
    check_prohibited_content,
    compute_tempo_progression,
    validate_routine_guardrails,
)
from app.routine_models import (
    DEFAULT_SAFETY_DISCLAIMER,
    GeneratedRoutine,
    HistorySummaryInput,
    InstrumentType,
    MultiWeekPlan,
    MultiWeekPlanRequest,
    ProductionTrack,
    RoutineBlock,
    RoutineRatingRequest,
    RoutineRequest,
    SkillCategory,
    SkillLevel,
    TempoProgression,
    WeekPlan,
    normalize_instrument,
)


def _sample_blocks(total_minutes: int = 45) -> list[RoutineBlock]:
    return [
        RoutineBlock(
            title="Chromatic Activation",
            category=SkillCategory.WARMUP,
            duration_minutes=5,
            description="Slow chromatic 4-note patterns across strings.",
            listen_for="Even note duration and clean fret buzz-free transitions.",
        ),
        RoutineBlock(
            title="Alternate Picking Scale Ramp",
            category=SkillCategory.TECHNIQUE,
            duration_minutes=15,
            description="2-octave minor pentatonic with metronome ramp.",
            listen_for="Strict down-up subdivision locked to click.",
            tempo_progression=TempoProgression(
                start_bpm=70,
                target_bpm=100,
                increment_bpm=3,
                clean_reps_required=3,
                foundation_bpm=52,
            ),
        ),
        RoutineBlock(
            title="Repertoire Section A",
            category=SkillCategory.REPERTOIRE,
            duration_minutes=total_minutes - 25,
            description="Isolate bars 9-16 at 80% tempo.",
            listen_for="Consistent rhythmic pocket on chord changes.",
            piece_or_topic="Autumn Leaves",
        ),
        RoutineBlock(
            title="Session Wrap-Up",
            category=SkillCategory.COOLDOWN,
            duration_minutes=5,
            description="Log achieved BPM and note next session starting tempo.",
        ),
    ]


class TestInstrumentNormalization:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("electric-guitar", InstrumentType.ELECTRIC_GUITAR),
            ("Electric Guitar", InstrumentType.ELECTRIC_GUITAR),
            ("guitar", InstrumentType.ELECTRIC_GUITAR),
            ("bass", InstrumentType.ELECTRIC_BASS),
            ("synth", InstrumentType.SYNTHESIZER),
            ("sound design", InstrumentType.SYNTHESIZER),
            ("piano/keys", InstrumentType.PIANO),
            ("sampling", InstrumentType.SAMPLER),
            ("melodic-techno", InstrumentType.PRODUCTION),
            ("EDM", InstrumentType.PRODUCTION),
        ],
    )
    def test_aliases_resolve(self, raw: str, expected: InstrumentType) -> None:
        assert normalize_instrument(raw) == expected

    def test_unsupported_instrument_raises(self) -> None:
        with pytest.raises(ValueError, match="Unsupported instrument"):
            normalize_instrument("accordion")


class TestRoutineModels:
    def test_tempo_progression_rejects_inverted_bpm(self) -> None:
        with pytest.raises(ValidationError, match="start_bpm"):
            TempoProgression(start_bpm=120, target_bpm=90)

    def test_tempo_progression_rejects_foundation_above_target(self) -> None:
        with pytest.raises(ValidationError, match="foundation_bpm"):
            TempoProgression(start_bpm=80, target_bpm=100, foundation_bpm=110)

    def test_non_cooldown_block_requires_listen_for(self) -> None:
        with pytest.raises(ValidationError, match="listen_for"):
            RoutineBlock(
                title="Scale Drill",
                category=SkillCategory.TECHNIQUE,
                duration_minutes=10,
                description="Run major scales.",
            )

    def test_cooldown_block_allows_omitted_listen_for(self) -> None:
        block = RoutineBlock(
            title="Wrap-up",
            category=SkillCategory.COOLDOWN,
            duration_minutes=5,
            description="Record final BPMs.",
        )
        assert block.listen_for is None

    def test_generated_routine_enforces_exact_duration_sum(self) -> None:
        blocks = _sample_blocks(45)
        with pytest.raises(ValidationError, match="Sum of block durations"):
            GeneratedRoutine(
                title="Guitar Session",
                slug="guitar-session",
                instrument="guitar",
                duration_minutes=50,
                skill_level=SkillLevel.INTERMEDIATE,
                blocks=blocks,
            )

    def test_generated_routine_valid_and_category_minutes(self) -> None:
        routine = GeneratedRoutine(
            title="Guitar Session",
            slug="Guitar Session 01",
            instrument="Electric Guitar",
            duration_minutes=45,
            skill_level=SkillLevel.INTERMEDIATE,
            blocks=_sample_blocks(45),
        )
        assert routine.slug == "guitar-session-01"
        assert routine.instrument == InstrumentType.ELECTRIC_GUITAR
        assert routine.disclaimer == DEFAULT_SAFETY_DISCLAIMER
        assert routine.category_minutes() == {
            SkillCategory.WARMUP: 5,
            SkillCategory.TECHNIQUE: 15,
            SkillCategory.REPERTOIRE: 20,
            SkillCategory.COOLDOWN: 5,
        }

    def test_routine_request_normalizes_instrument_and_production_track(self) -> None:
        req = RoutineRequest(
            instrument="melodic techno",
            duration_minutes=60,
            production_track=ProductionTrack.ARRANGEMENT,
        )
        assert req.instrument == InstrumentType.PRODUCTION
        assert req.production_track == ProductionTrack.ARRANGEMENT

    def test_multi_week_plan_enforces_week_count(self) -> None:
        session = GeneratedRoutine(
            title="Week 1 Session",
            slug="week-1-session",
            instrument=InstrumentType.PIANO,
            duration_minutes=45,
            skill_level=SkillLevel.BEGINNER,
            blocks=_sample_blocks(45),
        )
        with pytest.raises(ValidationError, match="weekly_plans length"):
            MultiWeekPlan(
                title="Piano 3-Week Plan",
                instrument=InstrumentType.PIANO,
                weeks=3,
                sessions_per_week=3,
                weekly_plans=[
                    WeekPlan(week_number=1, theme="W1", intensity_factor=0.9, sessions=[session]),
                    WeekPlan(week_number=2, theme="W2", intensity_factor=1.0, sessions=[session]),
                ],
            )

    def test_multi_week_request_and_rating_models(self) -> None:
        plan_req = MultiWeekPlanRequest(instrument="synth", weeks=4, sessions_per_week=3)
        assert plan_req.instrument == InstrumentType.SYNTHESIZER

        rating = RoutineRatingRequest(routine_slug="Guitar Session 01", rating=5, feedback="Great pace")
        assert rating.routine_slug == "guitar-session-01"
        with pytest.raises(ValidationError):
            RoutineRatingRequest(routine_slug="guitar-session-01", rating=6)


class TestPedagogyHelpers:
    @pytest.mark.parametrize("instrument", list(InstrumentType))
    @pytest.mark.parametrize("duration", [10, 15, 30, 45, 60, 90])
    def test_allocate_time_budget_sums_exactly(
        self, instrument: InstrumentType, duration: int
    ) -> None:
        budget = allocate_time_budget(instrument, duration)
        assert sum(budget.values()) == duration
        assert all(mins > 0 for mins in budget.values())

    def test_bass_weights_ear_training_higher_than_guitar(self) -> None:
        guitar_budget = allocate_time_budget(InstrumentType.ELECTRIC_GUITAR, 60)
        bass_budget = allocate_time_budget(InstrumentType.ELECTRIC_BASS, 60)
        assert bass_budget[SkillCategory.EAR_TRAINING] > guitar_budget[SkillCategory.EAR_TRAINING]

    def test_history_under_practiced_category_receives_boost(self) -> None:
        baseline = allocate_time_budget(InstrumentType.PIANO, 60)
        adapted = allocate_time_budget(
            InstrumentType.PIANO,
            60,
            history=HistorySummaryInput(
                total_sessions=5,
                under_practiced_categories=[SkillCategory.THEORY],
            ),
        )
        assert sum(adapted.values()) == 60
        assert adapted[SkillCategory.THEORY] >= baseline[SkillCategory.THEORY]

    def test_compute_tempo_progression_foundation_and_increments(self) -> None:
        prog = compute_tempo_progression(80, 120, skill_level=SkillLevel.BEGINNER)
        assert prog.start_bpm == 80
        assert prog.target_bpm == 120
        assert prog.foundation_bpm == 62  # ~52% of 120
        assert prog.increment_bpm == 2
        assert prog.clean_reps_required == 3

        adv = compute_tempo_progression(130, 120, skill_level=SkillLevel.ADVANCED)
        assert adv.start_bpm == 120
        assert adv.increment_bpm == 5
        assert adv.clean_reps_required == 2

    def test_build_periodization_skeleton_includes_consolidation_week(self) -> None:
        skeleton = build_periodization_skeleton(4, base_bpm_step=4)
        assert len(skeleton) == 4
        assert skeleton[0]["week_number"] == 1
        assert skeleton[0]["target_bpm_delta"] == 0
        assert skeleton[2]["target_bpm_delta"] == 8
        # Week 4 is consolidation: intensity drops and BPM delta does not escalate
        assert skeleton[3]["intensity_factor"] == 0.85
        assert skeleton[3]["target_bpm_delta"] == 8


class TestSafetyGuardrails:
    def test_clean_routine_passes_guardrails(self) -> None:
        routine = GeneratedRoutine(
            title="Bass Groove & Ear Session",
            slug="bass-groove-ear",
            instrument=InstrumentType.ELECTRIC_BASS,
            duration_minutes=45,
            skill_level=SkillLevel.INTERMEDIATE,
            blocks=_sample_blocks(45),
        )
        result = validate_routine_guardrails(routine)
        assert result.valid is True
        assert result.errors == []
        assert result.prohibited_matches == []

    @pytest.mark.parametrize(
        ("adversarial_text", "expected_label"),
        [
            ("Adjust your wrist angle to avoid tension.", "hand_wrist_finger_mechanics"),
            ("Maintain upright posture and ergonomic seating.", "posture_or_ergonomics"),
            ("Do 5 minutes of finger stretching before playing.", "physical_stretching"),
            ("Stop if you feel pain or tendonitis symptoms.", "injury_or_medical"),
        ],
    )
    def test_prohibited_content_is_flagged(
        self, adversarial_text: str, expected_label: str
    ) -> None:
        matches = check_prohibited_content(adversarial_text)
        assert expected_label in matches

        bad_blocks = _sample_blocks(45)
        bad_blocks[0] = RoutineBlock(
            title="Warmup",
            category=SkillCategory.WARMUP,
            duration_minutes=5,
            description=adversarial_text,
            listen_for="Clean tone.",
        )
        routine = GeneratedRoutine(
            title="Unsafe Routine",
            slug="unsafe-routine",
            instrument=InstrumentType.ELECTRIC_GUITAR,
            duration_minutes=45,
            skill_level=SkillLevel.BEGINNER,
            blocks=bad_blocks,
        )
        result = validate_routine_guardrails(routine)
        assert result.valid is False
        assert expected_label in result.prohibited_matches

    def test_excessive_warmup_emits_warning(self) -> None:
        blocks = [
            RoutineBlock(
                title="Long Warmup",
                category=SkillCategory.WARMUP,
                duration_minutes=20,
                description="Extended chromatic activation.",
                listen_for="Steady pulse.",
            ),
            RoutineBlock(
                title="Short Repertoire",
                category=SkillCategory.REPERTOIRE,
                duration_minutes=10,
                description="Run chorus section.",
                listen_for="Dynamic balance.",
            ),
        ]
        routine = GeneratedRoutine(
            title="Warmup Heavy",
            slug="warmup-heavy",
            instrument=InstrumentType.PIANO,
            duration_minutes=30,
            skill_level=SkillLevel.BEGINNER,
            blocks=blocks,
        )
        result = validate_routine_guardrails(routine)
        assert result.valid is True
        assert any("Warmup duration" in w for w in result.warnings)


class TestRatingsFeedbackAdaptation:
    def test_compute_tempo_progression_adapts_to_low_and_high_ratings(self) -> None:
        baseline = compute_tempo_progression(80, 120, skill_level=SkillLevel.INTERMEDIATE)
        assert baseline.increment_bpm == 3
        assert baseline.clean_reps_required == 3

        low = compute_tempo_progression(
            80, 120, skill_level=SkillLevel.INTERMEDIATE, recent_ratings_avg=2.5
        )
        assert low.increment_bpm == 2
        assert low.clean_reps_required == 4

        high = compute_tempo_progression(
            80, 120, skill_level=SkillLevel.INTERMEDIATE, recent_ratings_avg=4.2
        )
        assert high.increment_bpm == 4
        assert high.clean_reps_required == 3

        capped = compute_tempo_progression(
            80,
            120,
            skill_level=SkillLevel.ADVANCED,
            increment_bpm=10,
            recent_ratings_avg=4.8,
        )
        assert capped.increment_bpm == 10

        neutral = compute_tempo_progression(
            80, 120, skill_level=SkillLevel.INTERMEDIATE, recent_ratings_avg=3.5
        )
        assert neutral.increment_bpm == 3
        assert neutral.clean_reps_required == 3

    def test_allocate_time_budget_low_rating_boosts_repertoire_and_ear_training(self) -> None:
        baseline = allocate_time_budget(InstrumentType.ELECTRIC_GUITAR, 60)
        low_rated = allocate_time_budget(
            InstrumentType.ELECTRIC_GUITAR,
            60,
            history=HistorySummaryInput(recent_ratings_avg=2.0),
        )
        assert sum(low_rated.values()) == 60
        assert (
            low_rated[SkillCategory.REPERTOIRE] + low_rated[SkillCategory.EAR_TRAINING]
            >= baseline[SkillCategory.REPERTOIRE] + baseline[SkillCategory.EAR_TRAINING]
        )
