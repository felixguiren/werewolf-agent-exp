from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Player:
    seat: int
    name: str
    role: str
    strategy: str
    alive: bool = True

    @property
    def camp(self) -> str:
        return "werewolf" if self.role in {"werewolf"} else "village"


@dataclass
class GameLog:
    game_id: str
    players: List[Dict[str, Any]]
    events: List[Dict[str, Any]] = field(default_factory=list)
    winner: Optional[str] = None
    rounds: int = 0