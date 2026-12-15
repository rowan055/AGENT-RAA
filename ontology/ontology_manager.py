"""OntologyManager: the game's single door to the ontology (README 11.5).

Two implementations sit behind this facade, and the game never learns which one it has:

* ``ontology/hermit_backend.py`` - owlready2 plus the HermiT reasoner, the full OWL 2
  path. It needs the owlready2 package (published as source only) and a Java runtime.
* ``ontology/rule_engine.py`` - the built-in engine. It parses the same ``agent_raa.owl``
  and applies the classification rule the ontology states, so the answers match the
  reasoner's without Java and without owlready2.

The choice is not silent: ``backend`` names the path in use and ``reasoner_line()``
returns the line the interface shows, so the ontology panel always says which engine
produced the classification it is displaying.

Set ``AGENTRAA_ONTOLOGY_BACKEND=rules`` to force the built-in engine (used by the tests
and by the Windows run that has no Java).
"""
from __future__ import annotations

import os
from typing import Optional

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "ontology", "agent_raa.owl")


class OntologyError(RuntimeError):
    pass


class OntologyManager:
    def __init__(self, path: Optional[str] = None, reason: bool = True,
                 backend: Optional[str] = None):
        self.path = path or DEFAULT_PATH
        if not os.path.exists(self.path):
            raise OntologyError("ontology file not found: %s (run tools/build_ontology.py)"
                                % self.path)
        self.requested_backend = (backend
                                  or os.environ.get("AGENTRAA_ONTOLOGY_BACKEND", "")).strip().lower()
        self.impl = None
        self.backend = ""
        self.hermit_error = ""
        if self.requested_backend != "rules":
            try:
                from .hermit_backend import HermitOntologyManager
                self.impl = HermitOntologyManager(self.path, reason=reason)
                self.backend = "hermit"
            except Exception as exc:              # owlready2 missing, or no Java
                self.hermit_error = str(exc)
                self.impl = None
        if self.impl is None:
            from .rule_engine import RuleOntologyManager
            self.impl = RuleOntologyManager(self.path)
            self.backend = "rules"

    # ------------------------------------------------------------------ delegation
    def __getattr__(self, name):
        # everything else (queries, counts, consistency) is answered by the engine in use
        impl = self.__dict__.get("impl")
        if impl is None:
            raise AttributeError(name)
        return getattr(impl, name)

    def __repr__(self) -> str:
        return "<OntologyManager backend=%s path=%s>" % (self.backend, self.path)

    # ------------------------------------------------------------------ reporting
    @property
    def using_reasoner(self) -> bool:
        return self.backend == "hermit"

    def backend_line(self) -> str:
        return self.impl.reasoner_line()
