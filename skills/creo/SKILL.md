---
name: creo
description: How to work with PTC Creo Parametric through the MCP servers creo-mcp (control Creo) and creo-tutor (teach Creo on screen). Use for any CAD task in Creo - open, build, change, check or export parts, sheet metal, assemblies and drawings, run a simulation - and whenever someone wants to learn Creo, asks where a function is or needs help with a Creo tool.
---

# Working with Creo

Two servers, each may be missing:

| Server | Use it to |
| --- | --- |
| `creo` (creo-mcp) | do the work yourself: models, dimensions, exports, any command |
| `creo-tutor` | show and teach: the user clicks, you point, explain and check |

"Do it for me" means `creo`. "Show me", "where is", "teach me", "help me with" means `creo-tutor`. If only one is installed, say so
instead of forcing it. Both start Creo themselves (about 30 seconds). Never ask the user to start it first.

## Rules for both

- The user sees the same Creo window and may be working in it. Call `status` (creo) or `look` (tutor) first. Never close, overwrite
  or erase a model with unsaved changes without asking.
- **An open tool or dialog blocks Creo.** While Extrude, Round, a sketch or a dialog is open, Creo gives out no model data and most
  tools report an error. Finish it (`finish_tool`, `close_dialogs`) or ask the user to, then go on. Fetch geometry before a tool opens.
- Use the exact names from Creo's English interface. If you are not sure, look them up (`find_command`, `find_function`). Do not guess.
- Lengths are in the model's units, normally mm. New models use the metric templates.
- Creo itself saves versions (`part.prt.1`, `part.prt.2`), the highest number is the newest. Leave them alone.
- A window about a new Creo version or "New to Creo Parametric?" after startup is harmless.
- If Creo does not react to clicks any more, tell the user. Do not kill it, unsaved work would be lost.

## Controlling Creo (creo)

Order that works: `status` > `open_model` or `new_model` > `list_features` / `model_info` > change > `screenshot` > `save_model`.

**Change something:** `model_info` lists dimensions (`d0`, `d1` …). Change them with `set_dimension`, it regenerates the model. If you
do not know which dimension is which, change nothing yet: compare the values with a `screenshot` or ask.

**Pick the way in this order:**
1. A tool made for the job (`set_dimension`, `set_material`, `export_model` …).
2. `call_creoson` for data: parameters, relations, family tables, feature suppression, bill of materials, drawing views, layers.
   `creoson_functions` describes each function. It cannot create features.
3. `run_command` for everything on the ribbon, including new features. Then `click`, `press_keys` and `finish_tool`, with a
   `screenshot` after each step. This is slow and easily picks the wrong thing, so tell the user what you are doing.

**Build a simple part:** `new_model`, `run_command` Extrude, click the sketch plane, draw, type the dimensions, OK in the sketch,
type the depth, `finish_tool`. Check size and volume with `model_info` afterwards.

**Mass, center of gravity, simulation** need a material: `set_material` first. `run_live_simulation` only runs a study that is already
stored in the part and needs the Live Simulation setup.

**Export:** STEP for other CAD programs and manufacturing, STL for 3D printing, PDF or DXF for drawings.

**Always verify.** After every change check the result with `model_info` or `screenshot` before you say it is done, and name the file
you saved.

## Teaching Creo (creo-tutor)

1. `learning_progress`: what does this person already know?
2. `lesson_library` shows 18 lessons in a sensible order. If one fits, use it: `start_lesson(id=…)`. For everything else write your own
   steps with `start_lesson(title=…, steps=[…])`.
3. The lesson runs by itself on the screen. Call `wait_for_learner` again and again until it is finished or cancelled. If the learner
   asks for help, explain in the chat and keep waiting.
4. Let the learner click. `demonstrate` only when they ask or are stuck after several tries.
5. `check_model` compares the result with the goal. Praise what works, explain the gap, let them fix it.
6. Save the progress with `learning_progress`.

**Quick question** ("Where is …?"): `find_function`, then `point_at`. No lesson needed.

**Check understanding:** `ask_to_pick` ("Click the surface the hole should sit on"), or `say` with buttons for a small quiz.

**Good own steps:**
- One action per step, one or two sentences, with the reason: "A round needs an edge. Click the front edge."
- Give every step `show` (what lights up) and `wait` (how the step is recognized). Without `wait` the learner presses Next.
- Get surface and edge ids from `model_geometry` before the step that opens a tool.
- Add a `hint` for the most likely mistake.
- Practise on `practice_part`, never on the user's own models, unless they want help with exactly that model.
- 5 to 12 steps per lesson. Rather two short lessons than one long one.

Example:

```json
{"title": "Round an edge", "steps": [
  {"text": "Click **Round**.", "show": {"command": "ProCmdRound"}, "wait": {"command": "ProCmdRound"}, "hint": "**Model** tab, **Engineering** group."},
  {"text": "Click the marked edge.", "show": {"model": {"edges": [58]}}, "wait": {"picked": {"edges": [58]}}},
  {"text": "Set the **Radius** to `5` and press Enter.", "show": {"field": "Radius:"}, "wait": {"input": 5}},
  {"text": "Confirm with **OK**.", "show": {"text": "OK", "area": "ribbon"}, "wait": {"tool_done": true}}
]}
```

Speak the learner's language in the chat, but keep the names of buttons in English, exactly as on the screen.

## When something goes wrong

| Message or symptom | What to do |
| --- | --- |
| a tool or window "is open" in Creo | `finish_tool` or `close_dialogs`, or ask the user to close it |
| Creo asks to retrieve models after a crash | the user decides: retrieve or continue |
| Creo does not respond, nothing is open on the screen | wait a minute and try again, the link to Creo sometimes needs time after a start |
| a command was not accepted | wrong mode or missing selection: check `status`, open the right model or select something first |
| a label is not found | the tab is not open, the window is minimized or Creo is not running in English |
| mass properties cannot be read | the part has no material |
| Live Simulation reports a missing graphics card | `./install.sh --live-simulation` has not been run |
| nothing helps | `creo-check --quick` in a terminal shows what is broken |
