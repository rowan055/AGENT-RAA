"""Mirror behaviour: what a rotation does to a beam, and what a rotation costs.

Pure geometry, no engine dependency. The four orientation states are described in
puzzle/state.py; this module is the single place that knows the reflection table.
"""
from __future__ import annotations

from typing import Optional

from .state import (FACE_BACKSLASH, FACE_EDGE_H, FACE_EDGE_V, FACE_SLASH, MIRROR_FACES,
                    MIRROR_FACE_LABELS, MIRROR_FACE_NAMES, EAST, NORTH, SOUTH, WEST)

# Beam direction in, beam direction out. None means the beam is absorbed.
_REFLECTION = {
    FACE_SLASH: {NORTH: EAST, EAST: NORTH, SOUTH: WEST, WEST: SOUTH},
    FACE_BACKSLASH: {NORTH: WEST, WEST: NORTH, SOUTH: EAST, EAST: SOUTH},
    FACE_EDGE_H: {NORTH: None, SOUTH: None, EAST: EAST, WEST: WEST},
    FACE_EDGE_V: {EAST: None, WEST: None, NORTH: NORTH, SOUTH: SOUTH},
}


def reflect(direction: int, face: int) -> Optional[int]:
    """Return the outgoing direction, or None when the mirror absorbs the beam."""
    table = _REFLECTION.get(face)
    if table is None:
        raise ValueError("unknown mirror face %r" % (face,))
    return table[direction]


def rotate(face: int, steps: int = 1) -> int:
    """Rotate one step (45 degrees) in the mirror's rotation order."""
    return MIRROR_FACES[(MIRROR_FACES.index(face) + steps) % len(MIRROR_FACES)]


def face_label(face: int) -> str:
    return MIRROR_FACE_LABELS[face]


def face_name(face: int) -> str:
    return MIRROR_FACE_NAMES[face]


def valid_face(face: int) -> bool:
    return face in MIRROR_FACES
