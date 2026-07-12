"""Generic soccerdata sources: ESPN, FBref, Understat, Sofascore, WhoScored,
SoFIFA, MatchHistory. Behaviour (readers, fields, throttle, budget, browser)
comes entirely from configs/inventory.yaml; the shared fetch lives in
``SoccerdataAdapter``. Browser sources (FBref, WhoScored, SoFIFA) are
registered and individually startable, their full run is an operations task
after this story.
"""

from __future__ import annotations

from .base import SoccerdataAdapter


class EspnAdapter(SoccerdataAdapter):
    pass


class FBrefAdapter(SoccerdataAdapter):
    pass


class UnderstatAdapter(SoccerdataAdapter):
    pass


class SofascoreAdapter(SoccerdataAdapter):
    pass


class WhoScoredAdapter(SoccerdataAdapter):
    pass


class SoFifaAdapter(SoccerdataAdapter):
    pass


class MatchHistoryAdapter(SoccerdataAdapter):
    pass
