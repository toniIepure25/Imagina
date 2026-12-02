"""Workflow definitions for the unified IMAGINA platform.

A workflow is an ordered set of phases with an owning engine. The flagship workflow is a public
speaking rehearsal that uses all three engines in one persisted session.
"""
from __future__ import annotations

from app.core.platform.contracts import EngineId, SessionPhase, Workflow, WorkflowPhase

WORKFLOWS: dict[str, Workflow] = {
    "public_speaking_rehearsal": Workflow(
        workflow_id="public_speaking_rehearsal",
        title="Presentation rehearsal",
        summary=(
            "Baseline reconstruction, expert-governed mental preparation, a scripted presentation "
            "scenario, an independent imagery task, reflection, and a delayed follow-up."
        ),
        phases=(
            WorkflowPhase(
                phase=SessionPhase.BASELINE,
                engine=EngineId.HYPERION,
                title="Baseline reconstruction",
                instructions="Complete one short reconstruction trial before any preparation.",
                config={"mode": "baseline", "exercise_id": "scene-recall-v1", "trials": 1},
            ),
            WorkflowPhase(
                phase=SessionPhase.PREPARATION,
                engine=EngineId.HYPNOS,
                title="Guided mental preparation",
                instructions=(
                    "Choose a non-clinical preparation protocol. You can pause or stop at any "
                    "time; stopping is a valid completion of this phase."
                ),
                config={"protocol_id": "rehearsal-v1", "content_class": "mental_rehearsal"},
            ),
            WorkflowPhase(
                phase=SessionPhase.EXPERIENCE,
                engine=EngineId.EIDOLON,
                title="Presentation simulation",
                instructions="Walk through the scripted simulation stage by stage.",
                config={"scenario_id": "public_speaking", "world_template": "presentation_hall"},
            ),
            WorkflowPhase(
                phase=SessionPhase.TRAINING,
                engine=EngineId.HYPERION,
                title="Imagery practice",
                instructions="Complete at least one adaptive, independently scored imagery trial.",
                config={"mode": "adaptive", "trials": 2},
            ),
            WorkflowPhase(
                phase=SessionPhase.REFLECTION,
                engine=EngineId.CORE,
                title="Reflection",
                instructions="Report vividness, control, comfort, and agency separately.",
                config={},
            ),
            WorkflowPhase(
                phase=SessionPhase.FOLLOWUP,
                engine=EngineId.CORE,
                title="Delayed follow-up",
                instructions="Return after the delay for an unpractised retention check.",
                config={"delay_hours": 48},
            ),
        ),
        goal_dimensions=("scene_reconstruction", "spatial_navigation", "temporal_stability"),
        flagship=True,
        followup_hours=48,
    ),
    "imagination_training": Workflow(
        workflow_id="imagination_training",
        title="Imagination training",
        summary="Baseline, adaptive multi-dimension practice, reflection, and a retention check.",
        phases=(
            WorkflowPhase(
                phase=SessionPhase.BASELINE,
                engine=EngineId.HYPERION,
                title="Baseline",
                instructions="Complete one baseline trial.",
                config={"mode": "baseline", "exercise_id": "rotation-v1", "trials": 1},
            ),
            WorkflowPhase(
                phase=SessionPhase.TRAINING,
                engine=EngineId.HYPERION,
                title="Adaptive practice",
                instructions="Complete at least two adaptive trials across dimensions.",
                config={"mode": "adaptive", "trials": 3},
            ),
            WorkflowPhase(
                phase=SessionPhase.REFLECTION,
                engine=EngineId.CORE,
                title="Reflection",
                instructions="Report each experience dimension separately.",
                config={},
            ),
            WorkflowPhase(
                phase=SessionPhase.FOLLOWUP,
                engine=EngineId.CORE,
                title="Delayed follow-up",
                instructions="Return after the delay for a retention check.",
                config={"delay_hours": 72},
            ),
        ),
        goal_dimensions=("mental_rotation", "scene_reconstruction", "source_attribution"),
        followup_hours=72,
    ),
    "guided_preparation": Workflow(
        workflow_id="guided_preparation",
        title="Guided preparation",
        summary="A short, non-clinical guided session with consent, comfort checks, and reflection.",
        phases=(
            WorkflowPhase(
                phase=SessionPhase.PREPARATION,
                engine=EngineId.HYPNOS,
                title="Guided preparation",
                instructions="Choose an enabled non-clinical protocol and complete or stop it.",
                config={"protocol_id": "calm-baseline-v1", "content_class": "general_relaxation"},
            ),
            WorkflowPhase(
                phase=SessionPhase.REFLECTION,
                engine=EngineId.CORE,
                title="Reflection",
                instructions="Report comfort, vividness, control, and agency separately.",
                config={},
            ),
        ),
        goal_dimensions=(),
        followup_hours=24,
    ),
    "world_exploration": Workflow(
        workflow_id="world_exploration",
        title="World exploration",
        summary="A deterministic procedural world and a scripted scenario, followed by reflection.",
        phases=(
            WorkflowPhase(
                phase=SessionPhase.EXPERIENCE,
                engine=EngineId.EIDOLON,
                title="Immersive scenario",
                instructions="Choose a world and complete the stages in order.",
                config={"scenario_id": "spatial_practice", "world_template": "gallery"},
            ),
            WorkflowPhase(
                phase=SessionPhase.REFLECTION,
                engine=EngineId.CORE,
                title="Reflection",
                instructions="Report presence, comfort, and control separately.",
                config={},
            ),
        ),
        goal_dimensions=(),
        followup_hours=0,
    ),
}

DEFAULT_WORKFLOW = "public_speaking_rehearsal"


def get_workflow(workflow_id: str) -> Workflow:
    workflow = WORKFLOWS.get(workflow_id)
    if workflow is None:
        raise KeyError(workflow_id)
    return workflow


def workflow_public(workflow: Workflow) -> dict:
    return {
        "workflow_id": workflow.workflow_id,
        "title": workflow.title,
        "summary": workflow.summary,
        "flagship": workflow.flagship,
        "followup_hours": workflow.followup_hours,
        "goal_dimensions": list(workflow.goal_dimensions),
        "phases": [
            {
                "phase": phase.phase.value,
                "engine": phase.engine.value,
                "title": phase.title,
                "instructions": phase.instructions,
                "config": phase.config,
            }
            for phase in workflow.phases
        ],
    }
