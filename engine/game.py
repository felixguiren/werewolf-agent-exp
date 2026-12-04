import random
from collections import Counter
from typing import Dict, List, Optional

from agents.base import BaseAgent
from agents.deepseek_agent import DeepSeekAgent
from config.settings import MAX_DAYS, ROLES_6P
from engine.models import GameLog, Player


class WerewolfGame:
    def __init__(
        self,
        game_id: str,
        strategies: List[str],
        seed: Optional[int] = None,
        use_llm: bool = False,
        model: str = "deepseek-chat",
        exp_group: str = "default",
        village_strategy: Optional[str] = None,
        wolf_strategy: Optional[str] = None,
        strategy_weights: Optional[List[float]] = None,
        random_strategy_by_role: bool = False,
    ):
        self.rng = random.Random(seed)
        roles = ROLES_6P.copy()
        self.rng.shuffle(roles)

        self.players: List[Player] = []
        for idx in range(6):
            role = roles[idx]
            if random_strategy_by_role:
                if strategy_weights and len(strategy_weights) == len(strategies):
                    strat = self.rng.choices(strategies, weights=strategy_weights, k=1)[0]
                else:
                    strat = self.rng.choice(strategies)
            elif village_strategy and wolf_strategy:
                strat = wolf_strategy if role == "werewolf" else village_strategy
            else:
                strat = strategies[idx % len(strategies)]

            self.players.append(
                Player(seat=idx + 1, name=f"P{idx + 1}", role=role, strategy=strat)
            )

        self.agents: Dict[int, BaseAgent] = {}
        for p in self.players:
            if use_llm:
                self.agents[p.seat] = DeepSeekAgent(
                    seat=p.seat, role=p.role, strategy=p.strategy, model=model
                )
            else:
                self.agents[p.seat] = BaseAgent(seat=p.seat, role=p.role, strategy=p.strategy)

        self.log = GameLog(
            game_id=game_id,
            players=[p.__dict__.copy() for p in self.players],
        )
        self.log.exp_group = exp_group
        self.log.village_strategy = village_strategy or ("random_mixed" if random_strategy_by_role else "mixed")
        self.log.wolf_strategy = wolf_strategy or ("random_mixed" if random_strategy_by_role else "mixed")
        self.public_history: List[Dict] = []
        self.seer_checks: Dict[int, List[Dict]] = {p.seat: [] for p in self.players if p.role == "seer"}

    def _get_player(self, seat: Optional[int]) -> Optional[Player]:
        if seat is None:
            return None
        for p in self.players:
            if p.seat == seat:
                return p
        return None

    def _alive_players(self) -> List[Player]:
        return [p for p in self.players if p.alive]

    def _build_obs(self, player: Player, day: int) -> Dict:
        wolf_seats = [p.seat for p in self.players if p.role == "werewolf"]
        return {
            "day": day,
            "alive_players": [{"seat": x.seat, "name": x.name} for x in self._alive_players()],
            "teammate_seats": wolf_seats if player.role == "werewolf" else [],
            "seer_checks": self.seer_checks.get(player.seat, []) if player.role == "seer" else [],
            "history": self.public_history,
        }

    def check_winner(self) -> Optional[str]:
        alive = self._alive_players()
        wolves = [p for p in alive if p.camp == "werewolf"]
        good = [p for p in alive if p.camp == "village"]
        if len(wolves) == 0:
            return "village"
        if len(wolves) >= len(good):
            return "werewolf"
        return None

    def _handle_hunter_if_needed(self, dead_player: Optional[Player], day: int, phase: str) -> None:
        if dead_player and dead_player.role == "hunter" and dead_player.alive is False:
            obs = self._build_obs(dead_player, day)
            res = self.agents[dead_player.seat].shoot(obs)
            target_p = self._get_player(res.get("target"))
            if target_p and target_p.alive:
                target_p.alive = False
                shoot_event = {
                    "day": day,
                    "phase": phase,
                    "type": "hunter_shoot",
                    "hunter_seat": dead_player.seat,
                    "target_seat": target_p.seat,
                    "thought": res.get("thought", ""),
                }
                self.log.events.append(shoot_event)
                self.public_history.append(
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

            kill_votes = []
            for p in self._alive_players():
                obs = self._build_obs(p, day)
                act = self.agents[p.seat].act_night(obs)
                if p.role == "werewolf" and act.get("action") == "kill" and act.get("target"):
                    kill_votes.append(act["target"])
                    self.log.events.append(
                        {
                            "day": day,
                            "phase": "night",
                            "type": "wolf_kill_intent",
                            "wolf_seat": p.seat,
                            "target_seat": act["target"],
                            "thought": act.get("thought", ""),
                        }
                    )
                elif p.role == "seer" and act.get("action") == "check" and act.get("target"):
                    target_p = self._get_player(act["target"])
                    is_wolf = bool(target_p and target_p.camp == "werewolf")
                    check_record = {
                        "day": day,
                        "target_seat": act["target"],
                        "is_werewolf": is_wolf,
                    }
                    self.seer_checks[p.seat].append(check_record)
                    self.log.events.append(
                        {
                            "day": day,
                            "phase": "night",
                            "type": "seer_check",
                            "seer_seat": p.seat,
                            "target_seat": act["target"],
                            "is_werewolf": is_wolf,
                            "thought": act.get("thought", ""),
                        }
                    )

            if kill_votes:
                victim_seat = Counter(kill_votes).most_common(1)[0][0]
                victim = self._get_player(victim_seat)
                if victim and victim.alive:
                    victim.alive = False
                    self.log.events.append(
                        {
                            "day": day,
                            "phase": "night",
                            "type": "night_death",
                            "target_seat": victim.seat,
                        }
                    )
                    self.public_history.append(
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

            for p in self._alive_players():
                obs = self._build_obs(p, day)
                sp = self.agents[p.seat].speak(obs)
                public_sp = {
                    "day": day,
                    "phase": "day_speech",
                    "seat": p.seat,
                    "role": p.role,
                    "strategy": p.strategy,
                    "speech": sp.get("speech", ""),
                }
                self.public_history.append(public_sp)
                self.log.events.append({**public_sp, "thought": sp.get("thought", "")})

            vote_map: Dict[int, int] = {}
            vote_thoughts: Dict[int, str] = {}
            for p in self._alive_players():
                obs = self._build_obs(p, day)
                vt = self.agents[p.seat].vote(obs)
                target_seat = vt.get("target")
                if target_seat is not None:
                    vote_map[p.seat] = target_seat
                    vote_thoughts[p.seat] = vt.get("thought", "")

            banished: Optional[Player] = None
            if vote_map:
                tally = Counter(vote_map.values()).most_common()
                if len(tally) == 1 or tally[0][1] > tally[1][1]:
                    banished_seat = tally[0][0]
                    banished_p = self._get_player(banished_seat)
                    if banished_p and banished_p.alive:
                        banished_p.alive = False
                        banished = banished_p

            public_vote = {
                "day": day,
                "phase": "day_vote",
                "votes": vote_map,
                "banished_seat": banished.seat if banished else None,
            }
            self.public_history.append(public_vote)
            self.log.events.append({**public_vote, "thoughts": vote_thoughts})

            if banished:
                self._handle_hunter_if_needed(banished, day, "day_vote")

            winner = self.check_winner()
            if winner:
                break

        total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}
        for agent in self.agents.values():
            usage = getattr(agent, "token_usage", None)
            if usage:
                for k in total_usage:
                    total_usage[k] += usage.get(k, 0)
        self.log.token_usage = total_usage
        self.log.winner = winner or "draw"
        return self.log