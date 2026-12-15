"""A.I.R.I.S. voice: what the agent actually says (README 9).

The voice layer owns wording only. It never decides anything: every hint it frames
comes from a real SearchResult, every refusal it jokes about carries the puzzle's own
reason, and every number it quotes is passed in from the puzzle or the ontology. Lines
are picked deterministically from the caller's seed, so a room says the same thing at
the same moment twice and the tests can assert on it.
"""
from __future__ import annotations

from typing import Sequence

# ---------------------------------------------------------------------- room quips
# One line per chamber, keyed by room id. A.I.R.I.S. teases the temple.
ROOM_QUIPS = {
    "era1_awakening_hall": "The hall wakes up. I have been awake since boot.",
    "era1_sunken_entrance": "An indoor moat. Finally, a temple that respects a cat's need for dry paws.",
    "era1_sun_clock_chamber": "A sun clock, indoors. Nobody consulted the sun.",
    "era1_rotating_obelisks": "The obelisks rotate. They could simply point at the door. They were built by committee.",
    "era1_guardian_statues": "Four thousand years on guard and neither statue has blinked. The staring contest is a tie.",
    "era1_first_light_vault": "First light, first vault. Whoever named this room was not paid by the syllable.",
    "era2_geometry_atrium": "The architect drew one triangle and then got really excited.",
    "era2_hexagonal_chamber": "Six walls, six good sides. The seventh side has never forgiven anyone.",
    "era2_floating_platforms": "Platforms that float. Nothing underneath them. I checked twice.",
    "era2_celestial_map": "A star map, indoors, on the ceiling. Bold, wrong, and rather beautiful.",
    "era2_infinite_mirrors_hall": "Every mirror has a cat in it. This might be my favorite room.",
    "era2_suspended_garden": "A garden hanging in the air. The plants are dead. The idea is thriving.",
    "era3_black_obsidian_chamber": "Black obsidian, no furniture: the look of a budget that ran out dramatically.",
    "era3_eternal_flame_chamber": "An eternal flame. Eternal is a strong word for something that needs a mirror aimed at it.",
    "era3_hall_of_colossal_faces": "I waved at the giant faces. Three thousand years later, still no reply.",
    "era3_mechanical_sanctum": "Machines with no instructions. My favourite kind, said nobody who survived one.",
    "era3_pharaohs_secret": "The pharaoh's secret is that the tomb is mostly corridor. Every royal family has this problem.",
    "era3_royal_nexus": "Five doors. One of them leads somewhere good. Statistically.",
}

GREETINGS = {
    1: ["A.I.R.I.S. online. Cat form, pharaonic, slightly out of warranty.",
        "Systems up. I have read the room. It is a room.",
        "Ready to help. I brought a flashlight and absolutely no thumbs."],
    2: ["Back again. I counted the mirrors so you would not have to. Small kindness.",
        "Era two. The geometry has opinions now.",
        "I packed extra paws for the platforms. There may have been a counting error."],
    3: ["Era three. The pharaoh had secrets. I have a battery meter.",
        "Final era. If there is a throne, I am sitting on it.",
        "I was promised a cat flap. This is a suspicious number of doors."],
}

HINT_LEADS = [
    "My paw is pointing here.",
    "The temple buried its instructions. I found a move.",
    "After %s states, my whiskers suggest this.",
    "First move, fresh from the catulator.",
    "I put a tiny paw print on this step.",
]

INVALID_LEADS = [
    "The temple just made a tiny error noise.",
    "Physics has filed a complaint.",
    "The stone tablet says oops.",
    "A small hiccup from a very large temple.",
    "The pharaoh left a note about this.",
    "My whiskers detected a snag.",
]

GAIN_LINES = [
    "Noted, banked, appreciated.",
    "That is one more shard for the temple fund.",
    "One step closer to a ceremonial nap.",
    "Every move counts. Literally: there is a counter.",
    "Light gathered. The room pretends not to notice.",
]

SYMBOL_LINES = [
    "Symbol lit. The room approves, quietly.",
    "That is one awake. It has been asleep for centuries and is now awake and annoyed.",
    "Symbol online. Somewhere a priest is very smug.",
]

SOLVED_LINES = [
    "Room clear. Please imagine nine cats applauding.",
    "The door is open. It rehearsed that dramatic entrance for centuries.",
    "The shadow made it. Someone get it a tiny medal.",
    "Official temple verdict: paws up.",
]

EXPLORE_LINES = [
    "New ground. Worth a shard, apparently.",
    "You walked somewhere new. The floor is thrilled.",
    "That corner had never seen a player. It has now.",
]


def pick(bank: Sequence[str], seed) -> str:
    """Pick a line deterministically from the seed, so a moment reads the same twice."""
    if not bank:
        return ""
    text = str(seed)
    total = sum((i + 1) * ord(ch) for i, ch in enumerate(text))
    return bank[total % len(bank)]


def room_quip(room_id: str) -> str:
    return ROOM_QUIPS.get(room_id, "A room. It has walls and an opinion.")


def greeting(era: int, room_id: str, seed=0) -> str:
    """The line A.I.R.I.S. opens a room with: era greeting, then the room's own joke."""
    return "%s %s" % (pick(GREETINGS.get(int(era), GREETINGS[1]), seed), room_quip(room_id))


def hint_line(step_text: str, nodes: int, seed=0) -> str:
    if not step_text:
        return "Nothing to do: the room is already solved."
    lead = pick(HINT_LEADS, seed)
    if "%s" in lead:
        lead = lead % nodes
    return "%s %s" % (lead, step_text)


def invalid_line(reason: str, seed=0) -> str:
    """A refusal keeps the puzzle's own reason, with the joke in front of it."""
    reason = (reason or "That will not work").strip().rstrip(".")
    return "%s %s." % (pick(INVALID_LEADS, seed), reason)


def gain_line(amount: int, seed=0) -> str:
    return "+%d light. %s" % (amount, pick(GAIN_LINES, seed))


def symbol_line(seed=0) -> str:
    return pick(SYMBOL_LINES, seed)


def solved_line(seed=0) -> str:
    return pick(SOLVED_LINES, seed)


def explore_line(seed=0) -> str:
    return pick(EXPLORE_LINES, seed)


def blocked_exit_line(remaining: int, seed=0) -> str:
    if remaining:
        return "%d symbol%s still asleep. Shine the beam on them for a wake-up call." % (
            remaining, "" if remaining == 1 else "s")
    return "All symbols awake, but the shadow stops short of the door. Aim the light again."


def no_target_line(seed=0) -> str:
    return pick(["Nothing within paw's reach. Move closer and try E again.",
                 "You have discovered the floor. Try E next to a mirror or symbol.",
                 "The air declines to be pressed. Move closer to an object."], seed)
