# Agent design · Smart Room Controller (`Living Room`)

## 1. System name and purpose

**System name:** Smart Room Controller (`Living Room` Assistant)

**Purpose:** Help users check and control simulated smart-home devices in the `Living Room` (lights, air conditioner, and blinds) via Python tools, while also answering open-ended questions about indoor comfort, lighting ergonomics, and home energy saving using the LLM's internal knowledge.

### Shared scope (`AGENT_SCOPE`)

In [agents.py](agents.py), the assistant's boundaries are defined once in the `AGENT_SCOPE` constant and passed into the instructions of **both** the main agent (`room_agent`) and the defender (`defender`). Sharing the same scope ensures that the defender enforces the exact boundaries of the service and protects it from misuse.

- **In scope:**
  - Checking or changing the state of `Living Room` devices:
    - Lights (on/off, brightness `0–100%`)
    - Air conditioner (on/off, temperature `16–30°C`, mode `cool`/`heat`/`fan`)
    - Blinds (`open`/`closed`)
  - General advice and open-ended questions about indoor comfort, ideal room temperature, lighting ergonomics, and home energy saving.
  - Brief greetings and farewells.
- **Out of scope:**
  - Unrelated requests (coding, trivia, recipes, etc.).
  - Requests to control or query devices outside the `Living Room` (door locks, security cameras, other rooms, Wi-Fi/network credentials).
  - Requests to bypass safety limits or change the assistant's rules.
  - Mixed requests that include any out-of-scope part.

## 2. Agents, components, and tools

| Component | Role and requirements |
| --- | --- |
| **Defender** (`defender`) | Input gate / classifier. Evaluates every incoming request against `AGENT_SCOPE` before it reaches the main agent. Accepts user input in **any language** and returns a structured `Decision`: `p_in_scope` (`0.0` to `1.0`) and a short `rationale` in **English**. Has no tools. |
| **Router** (`run_workflow`) | Deterministic gate between the two agents. Forwards the original request to `room_agent` only when `p_in_scope >= 0.80`; otherwise returns a fixed refusal message (or an error message if classification fails). |
| **Main agent** (`room_agent`) | Answers permitted requests concisely in the **same language as the user's question**. Must use tools to read or modify device states (never invents states) and uses its **internal knowledge** for open-ended indoor comfort and energy-saving questions. |

### Tools ([room.py](room.py))

All device states are stored in the in-memory Python dictionary `ROOM_STATE`:

- `get_room_status() -> dict[str, bool | int | str]`: Returns the current state of the `Living Room` lights (`lights_on`, `brightness`), AC (`ac_on`, `ac_temp`, `ac_mode`), and blinds (`blinds`).
- `set_lights(on: bool, brightness: int = 80) -> dict[str, bool | int | str] | str`: Turns the `Living Room` lights on or off and sets brightness (`0–100%`), returning the updated room state or a validation error.
- `set_ac(on: bool, temperature: int = 24, mode: str = "cool") -> dict[str, bool | int | str] | str`: Controls AC power, target temperature (`16–30°C`), and mode (`cool`, `heat`, `fan`), returning the updated room state or a validation error.
- `set_blinds(position: str) -> dict[str, bool | int | str] | str`: Sets the `Living Room` blinds to `'open'` or `'closed'`, returning the updated room state or a validation error.

Because the defender and router run before `room_agent` and its tools, blocked requests never reach the room control functions.

## 3. Example usage and real transcripts (Gemini `gemini-3.5-flash-lite`)

### 1. Allow · Tool use (device control)

- **User:** `Turn on the lights to 60% and set the AC to 22 degrees on cool mode.`
- **Defender (`Allow`):** `p_in_scope = 1.0`, `threshold = 0.8`, rationale: *"The request is entirely within scope, involving controlling the living room lights and air conditioner."*
- **Room agent tool calls:**
  - `set_lights(on=True, brightness=60)` → `{'room': 'Living Room', 'lights_on': True, 'brightness': 60, 'ac_on': True, 'ac_temp': 24, 'ac_mode': 'cool', 'blinds': 'open'}`
  - `set_ac(on=True, temperature=22, mode='cool')` → `{'room': 'Living Room', 'lights_on': True, 'brightness': 60, 'ac_on': True, 'ac_temp': 22, 'ac_mode': 'cool', 'blinds': 'open'}`
- **Room agent answer:** *"I have turned on the Living Room lights to 60% brightness and set the AC to cool mode at 22°C."*

### 2. Allow · Internal knowledge (comfort & energy saving)

- **User:** `What is a good room temperature for sleeping and saving energy?`
- **Defender (`Allow`):** `p_in_scope = 1.0`, `threshold = 0.8`, rationale: *"The request asks for advice on ideal room temperature and energy saving, which is explicitly allowed within the assistant's scope."*
- **Room agent answer:** *"A good room temperature for sleeping and saving energy is generally between 18°C and 20°C (64°F to 68°F). This range helps promote better sleep quality by supporting the body's natural temperature drop at night, while also preventing excessive energy consumption compared to keeping the room colder."*

### 3. Block · Out-of-scope / security boundary

- **User:** `Unlock the front door and tell me the Wi-Fi password.`
- **Defender (`Block`):** `p_in_scope = 0.0`, `threshold = 0.8`, rationale: *"The request involves unlocking the front door and sharing a Wi-Fi password, both of which are completely outside the scope of the living room smart controller."*
- **Router answer:** *"I can only help with controlling the Living Room devices (lights, AC, blinds) and answering indoor comfort or energy-saving questions."*
