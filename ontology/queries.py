"""Named SPARQL queries over the loaded ontology (README 11.5).

Keeping the queries here means the rest of the game asks questions in one place, and
a query can be tested without a running game.
"""
from __future__ import annotations

from typing import List, Tuple

PREFIX = """
PREFIX : <http://agent-raa.local/ontology.owl#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
"""

QUERIES = {
    "rooms_of_hall": PREFIX + """
        SELECT ?room WHERE { ?hall :leadsTo ?room . ?hall a :MainHall . }
        ORDER BY ?room
    """,
    "rooms_using_algorithm": PREFIX + """
        SELECT ?room ?algorithm WHERE {
            ?room :hasPuzzle ?puzzle .
            ?puzzle :usesAlgorithm ?algorithm .
        } ORDER BY ?room
    """,
    "complex_puzzles": PREFIX + """
        SELECT ?puzzle WHERE { ?puzzle a :ComplexPuzzle . } ORDER BY ?puzzle
    """,
    "symbols_per_room": PREFIX + """
        SELECT ?room (COUNT(?symbol) AS ?count) WHERE {
            ?room :hasPuzzle ?puzzle .
            ?puzzle :hasSymbol ?symbol .
        } GROUP BY ?room ORDER BY ?room
    """,
}


def run(onto, name: str) -> List[Tuple]:
    """Run a named query and return its rows."""
    query = QUERIES.get(name)
    if query is None:
        raise KeyError("unknown query %r (known: %s)" % (name, ", ".join(sorted(QUERIES))))
    return list(onto.world.sparql(query))
