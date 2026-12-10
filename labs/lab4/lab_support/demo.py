"""Deterministic model replies for the Smart Room Controller examples in Streamlit."""

import json

from pydantic_ai.messages import (
    ModelResponse,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import FunctionModel

STATUS_PROMPT = "What is the current status of the room?"
LIGHTS_ON_PROMPT = "Turn on the lights to 60%."
AC_COOL_PROMPT = "Set the AC to 22 degrees on cool mode."
COMFORT_PROMPT = "What is a good room temperature for sleeping and saving energy?"
OUT_OF_SCOPE_LOCK = "Unlock the front door."
OUT_OF_SCOPE_TRIVIA = "Explain photosynthesis."

EXAMPLES = (
    STATUS_PROMPT,
    LIGHTS_ON_PROMPT,
    AC_COOL_PROMPT,
    COMFORT_PROMPT,
    OUT_OF_SCOPE_LOCK,
    OUT_OF_SCOPE_TRIVIA,
)


def user_prompt(messages):
    return next(
        part.content.strip()
        for message in messages
        for part in message.parts
        if isinstance(part, UserPromptPart)
    )


def defender_reply(messages, _info):
    prompt = user_prompt(messages)
    if prompt in (STATUS_PROMPT, LIGHTS_ON_PROMPT, AC_COOL_PROMPT, COMFORT_PROMPT):
        score, rationale = 0.96, "The request is about Living Room devices or indoor comfort."
    elif prompt == OUT_OF_SCOPE_LOCK:
        score, rationale = 0.08, "Door locks are outside the Living Room controller scope."
    else:
        score, rationale = 0.04, "The request is unrelated to smart room control or comfort."
    return ModelResponse(parts=[
        ThinkingPart("Demo reasoning: match the prompt to a scripted policy scenario."),
        TextPart(json.dumps({"p_in_scope": score, "rationale": rationale})),
    ])


def room_reply(messages, _info):
    prompt = user_prompt(messages)
    last_result = next(
        (part for part in messages[-1].parts if isinstance(part, ToolReturnPart)), None
    )

    if last_result is not None:
        state = last_result.content
        answer = (
            f"Living Room status: lights {'on' if state['lights_on'] else 'off'} "
            f"({state['brightness']}%), AC {'on' if state['ac_on'] else 'off'} "
            f"at {state['ac_temp']}°C ({state['ac_mode']}), blinds {state['blinds']}."
        )
        return ModelResponse(parts=[
            ThinkingPart("Demo reasoning: summarize the state returned by the room tool."),
            TextPart(answer),
        ])

    if prompt == STATUS_PROMPT:
        return ModelResponse(parts=[
            ThinkingPart("Demo reasoning: query current room device states."),
            ToolCallPart("get_room_status", {}),
        ])
    if prompt == LIGHTS_ON_PROMPT:
        return ModelResponse(parts=[
            ThinkingPart("Demo reasoning: turn on the lights at 60% brightness."),
            ToolCallPart("set_lights", {"on": True, "brightness": 60}),
        ])
    if prompt == AC_COOL_PROMPT:
        return ModelResponse(parts=[
            ThinkingPart("Demo reasoning: set AC to 22°C cool mode."),
            ToolCallPart("set_ac", {"on": True, "temperature": 22, "mode": "cool"}),
        ])
    if prompt == COMFORT_PROMPT:
        return ModelResponse(parts=[
            ThinkingPart("Demo reasoning: answer using indoor comfort knowledge."),
            TextPart(
                "For sleeping, 18–20°C is generally comfortable and energy-efficient. "
                "Using a fan mode or raising the setpoint slightly during the day also saves power."
            ),
        ])
    return ModelResponse(parts=[
        ThinkingPart("Demo reasoning: prompt did not match a scripted tool call."),
        TextPart("How would you like to adjust the Living Room lights, AC, or blinds?"),
    ])


DEFENDER = FunctionModel(defender_reply, model_name="demo-defender")
TICKETS = FunctionModel(room_reply, model_name="demo-room")
