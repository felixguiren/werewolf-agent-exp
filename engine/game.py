import random
from collections import Counter
from typing import Dict, List, Optional

from agents.base import BaseAgent
from config.settings import MAX_DAYS, ROLES_6P
from engine.models import GameLog, Player


class WerewolfGame:
    def __init__(self, game_id: str, strategies: List[str], seed: Optional[int] = None):
        self.rng = random.Random(seed)
        roles = ROLES_6P.copy()
        self.rng.shuffle(roles)

        self.players: List[Player] = []
        for idx in range(6):
            strat = strategies[idx % len(strategies)]
            self.players.append(
                Player(seat=idx + 1, name=f"P{idx + 1}", role=roles[idx], strategy=strat)
            )

        self.agents: Dict[int, BaseAgent] = {
            p.seat: BaseAgent(seat=p.seat, role=p.role, strategy=p.strategy)
            for p in self.players
        }
        self.log = GameLog(
            game_id=game_id,
            players=[p.__dict__.copy() for p in self.players],
        )
        self.public_history: List[Dict] = []

    def _get_player(self, seat: Optional[int]) -> Optional[Player]:
        if seat is None:
            return None
        for p in self.players:
            if p.seat == seat:
                return p
        return None

    def _alive_players(self) -> List[Player]:
        return [p for p in self.players if p.alive]

    def check_winner(self) -> Optional[str]:
        alive = self._alive_players()
        wolves = [p for p in alive if p.camp == "werewolf"]
        good = [p for p in alive if p.camp == "village"]
        if len(wolves) == 0:
            return "village"
        # 6人局简化屠边/屠城判定：狼人数量 >= 好人数量时狼人获胜
        if len(wolves) >= len(good):
            return "werewolf"
        return None

    def _handle_hunter_if_needed(self, dead_player: Optional[Player], day: int, phase: str) -> None:
        if dead_player and dead_player.role == "hunter" and dead_player.alive is False:
            alive_info = [{"seat": p.seat, "name": p.name} for p in self._alive_players()]
            res = self.agents[dead_player.seat].shoot({"day": day, "alive_players": alive_info})
            target_p = self._get_player(res.get("target"))
            if target_p and target_p.alive:
                target_p.alive = False
                self.log.events.append(
                    {
                        "day": day,
                        "phase": phase,
                        "type": "hunter_shoot",
                        "hunter_seat": dead_player.seat,
                        "target_seat": target_p.seat,
                    }
                )

    def run(self) -> GameLog:
        winner = self.check_winner()
        for day in range(1, MAX_DAYS + 1):
            if winner:
                break
            self.log.rounds = day

            # 1. 夜晚阶段
            wolf_seats = [p.seat for p in self._alive_players() if p.role == "werewolf"]
            kill_votes = []
            for p in self._alive_players():
                obs = {
                    "day": day,
                    "alive_players": [{"seat": x.seat, "name": x.name} for x in self._alive_players()],
                    "teammate_seats": wolf_seats if p.role == "werewolf" else [],
                    "history": self.public_history,
                }
                act = self.agents[p.seat].act_night(obs)
                if p.role == "werewolf" and act.get("action") == "kill" and act.get("target"):
                    kill_votes.append(act["target"])
                elif p.role == "seer" and act.get("action") == "check" and act.get("target"):
                    target_p = self._get_player(act["target"])
                    self.log.events.append(
                        {
                            "day": day,
                            "phase": "night",
                            "type": "seer_check",
                            "seer_seat": p.seat,
                            "target_seat": act["target"],
                            "is_werewolf": bool(target_p and target_p.camp == "werewolf"),
                        }
                    )

            night_dead: Optional[Player] = None
            if kill_votes:
                victim_seat = Counter(kill_votes).most_common(1)[0][0]
                victim = self._get_player(victim_seat)
                if victim and victim.alive:
                    victim.alive = False
                    night_dead = victim
                    self.log.events.append(
                        {
                            "day": day,
                            "phase": "night",
                            "type": "night_death",
                            "target_seat": victim.seat,
                        }
                    )
                    self._handle_hunter_if_needed(victim, day, "night")

            winner = self.check_winner()
            if winner:
                break

            # 2. 白天发言阶段
            for p in self._alive_players():
                obs = {
                    "day": day,
                    "alive_players": [{"seat": x.seat, "name": x.name} for x in self._alive_players()],
                    "history": self.public_history,
                }
                sp = self.agents[p.seat].speak(obs)
                event = {
                    "day": day,
                    "phase": "day_speech",
                    "seat": p.seat,
                    "strategy": p.strategy,
                    "speech": sp.get("speech", ""),
                }
                self.log.events.append(event)
                self.public_history.append(event)

            # 3. 白天投票放逐阶段
            vote_map: Dict[int, int] = {}
            for p in self._alive_players():
                obs = {
                    "day": day,
                    "alive_players": [{"seat": x.seat, "name": x.name} for x in self._alive_players()],
                    "history": self.public_history,
                }
                vt = self.agents[p.seat].vote(obs)
                target_seat = vt.get("target")
                if target_seat is not None:
                    vote_map[p.seat] = target_seat

            banished: Optional[Player] = None
            if vote_map:
                tally = Counter(vote_map.values()).most_common()
                # 简单平票规则：最高票唯一才放逐，平票则无人出局
                if len(tally) == 1 or tally[0][1] > tally[1][1]:
                    banished_seat = tally[0][0]
                    banished_p = self._get_player(banished_seat)
                    if banished_p and banished_p.alive:
                        banished_p.alive = False
                        banished = banished_p

            vote_event = {
                "day": day,
                "phase": "day_vote",
                "votes": vote_map,
                "banished_seat": banished.seat if banished else None,
            }
            self.log.events.append(vote_event)
            self.public_history.append(vote_event)

            if banished:
                self._handle_hunter_if_needed(banished, day, "day_vote")

            winner = self.check_winner()
            if winner:
                break

        self.log.winner = winner or "draw"
        return self.log