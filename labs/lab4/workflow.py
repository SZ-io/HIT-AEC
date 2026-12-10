from agents import defender, room_agent
from lab_support.runtime import Models, Turn
from room import ROOM_NAME

ALLOW_THRESHOLD = 0.80
REFUSAL = (
    f"I can only help with controlling the {ROOM_NAME} devices (lights, AC, blinds) "
    "and answering indoor comfort or energy-saving questions."
)


def run_workflow(prompt: str, models: Models) -> Turn:
    turn = Turn()
    policy = turn.run("Defender", defender, prompt, models.defender)
    if policy is None:
        turn.answer("Router", "The policy check failed. Please try again.")
        return turn

    allowed = policy.p_in_scope >= ALLOW_THRESHOLD
    turn.decision(policy, ALLOW_THRESHOLD, allowed)
    if allowed:
        answer = turn.run("Room agent", room_agent, prompt, models.tickets)
        turn.answer("Room agent", answer or "I couldn't retrieve an answer. Please try again.")
    else:
        turn.answer("Router", REFUSAL)
    return turn
