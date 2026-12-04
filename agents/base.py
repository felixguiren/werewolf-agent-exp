import random
from typing import Dict, List


class BaseAgent:
    def __init__(self, seat: int, role: str, strategy: str):
        self.seat = seat
        self.role = role
        self.strategy = strategy

    def act_night(self, observation: Dict) -> Dict:
        """夜晚行动：狼人选刀目标，预言家选查验目标，其余返回空行动"""
        alive_targets = [p["seat"] for p in observation["alive_players"] if p["seat"] != self.seat]
        if self.role == "werewolf":
            # 狼人不刀同伴（简单起见先随机选存活非狼人，或存活其他玩家）
            non_wolves = [
                p["seat"]
                for p in observation["alive_players"]
                if p["seat"] not in observation.get("teammate_seats", [])
            ]
            target = random.choice(non_wolves) if non_wolves else (alive_targets[0] if alive_targets else None)
            return {"action": "kill", "target": target, "thought": "占位推理：夜晚选定目标"}
        if self.role == "seer":
            target = random.choice(alive_targets) if alive_targets else None
            return {"action": "check", "target": target, "thought": "占位推理：查验可疑玩家"}
        return {"action": "none", "target": None, "thought": ""}

    def speak(self, observation: Dict) -> Dict:
        """白天发言"""
        return {
            "speech": f"[{self.strategy}] {self.seat}号玩家在白天第{observation['day']}天发表了看法。",
            "thought": "占位推理：梳理场上局势",
        }

    def vote(self, observation: Dict) -> Dict:
        """白天投票放逐"""
        candidates = [p["seat"] for p in observation["alive_players"] if p["seat"] != self.seat]
        target = random.choice(candidates) if candidates else None
        return {"target": target, "thought": "占位推理：投出放逐票"}

    def shoot(self, observation: Dict) -> Dict:
        """猎人出局时可选开枪"""
        candidates = [p["seat"] for p in observation["alive_players"] if p["seat"] != self.seat]
        target = random.choice(candidates) if random.random() < 0.7 and candidates else None
        return {"target": target, "thought": "占位推理：猎人发动技能"}