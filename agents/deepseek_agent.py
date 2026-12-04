import json
import os
import re
from typing import Any, Dict, List, Optional

from openai import OpenAI

from agents.base import BaseAgent
from config.prompts import SYSTEM_PROMPTS


class DeepSeekAgent(BaseAgent):
    def __init__(
        self,
        seat: int,
        role: str,
        strategy: str = "S1_cot",
        model: str = "deepseek-chat",
        api_key: Optional[str] = None,
        base_url: str = "https://api.deepseek.com",
    ):
        super().__init__(seat=seat, role=role, strategy=strategy)
        resolved_key = api_key or os.getenv("DEEPSEEK_API_KEY")
        if not resolved_key:
            raise ValueError("未检测到 DEEPSEEK_API_KEY 环境变量，请先设置后再运行 DeepSeekAgent。")
        self.model = model
        self.client = OpenAI(api_key=resolved_key, base_url=base_url)
        self.token_usage = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "api_calls": 0,
        }

    def _extract_json(self, text: str) -> Dict[str, Any]:
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.MULTILINE)
        try:
            data = json.loads(cleaned)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            match = re.search(r"\{[\s\S]*\}", cleaned)
            if match:
                try:
                    data = json.loads(match.group(0))
                    return data if isinstance(data, dict) else {}
                except json.JSONDecodeError:
                    pass
        return {}

    def _chat_json(self, task_prompt: str, observation: Dict[str, Any]) -> Dict[str, Any]:
        sys_prompt = SYSTEM_PROMPTS.get(self.strategy, SYSTEM_PROMPTS["S0_base"])
        user_payload = {
            "your_seat": self.seat,
            "your_role": self.role,
            "strategy": self.strategy,
            "task": task_prompt,
            "observation": observation,
        }
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
                ],
                temperature=0.4,
            )
            self.token_usage["api_calls"] += 1
            usage = getattr(resp, "usage", None)
            p_tok = getattr(usage, "prompt_tokens", 0) or 0 if usage else 0
            c_tok = getattr(usage, "completion_tokens", 0) or 0 if usage else 0
            t_tok = (getattr(usage, "total_tokens", 0) or (p_tok + c_tok)) if usage else 0
            self.token_usage["prompt_tokens"] += p_tok
            self.token_usage["completion_tokens"] += c_tok
            self.token_usage["total_tokens"] += t_tok

            content = resp.choices[0].message.content or ""
            parsed = self._extract_json(content)
            parsed["_usage"] = {
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
            }
            return parsed
        except Exception as exc:
            return {"_error": str(exc)}

    def _valid_seats(self, observation: Dict[str, Any], exclude_self: bool = True) -> List[int]:
        alive = observation.get("alive_players", [])
        seats = [int(p["seat"]) for p in alive if "seat" in p]
        if exclude_self:
            seats = [s for s in seats if s != self.seat]
        return seats

    def act_night(self, observation: Dict) -> Dict:
        fallback = super().act_night(observation)
        if self.role not in {"werewolf", "seer"}:
            return fallback

        task = (
            "现在是夜晚行动阶段。请仅输出一个 JSON 对象，格式为："
            '{"thought": "推理过程", "action": "kill" 或 "check", "target": 目标座位号整数}'
        )
        parsed = self._chat_json(task, observation)
        target = parsed.get("target")
        valid = self._valid_seats(observation, exclude_self=True)
        if self.role == "werewolf":
            teammates = set(observation.get("teammate_seats", []))
            non_wolves = [s for s in valid if s not in teammates]
            pool = non_wolves or valid
            if isinstance(target, int) and target in pool:
                return {"action": "kill", "target": target, "thought": str(parsed.get("thought", ""))}
            return fallback

        if isinstance(target, int) and target in valid:
            return {"action": "check", "target": target, "thought": str(parsed.get("thought", ""))}
        return fallback

    def speak(self, observation: Dict) -> Dict:
        fallback = super().speak(observation)
        task = (
            "现在是白天发言阶段。请仅输出一个 JSON 对象，格式为："
            '{"thought": "内部推理", "speech": "对场上所有玩家公开发言的一段话"}'
        )
        parsed = self._chat_json(task, observation)
        speech = parsed.get("speech")
        if isinstance(speech, str) and speech.strip():
            return {"speech": speech.strip(), "thought": str(parsed.get("thought", ""))}
        return fallback

    def vote(self, observation: Dict) -> Dict:
        fallback = super().vote(observation)
        task = (
            "现在是白天投票放逐阶段。请仅输出一个 JSON 对象，格式为："
            '{"thought": "投票理由", "target": 被放逐目标座位号整数}'
        )
        parsed = self._chat_json(task, observation)
        target = parsed.get("target")
        valid = self._valid_seats(observation, exclude_self=True)
        if isinstance(target, int) and target in valid:
            return {"target": target, "thought": str(parsed.get("thought", ""))}
        return fallback

    def shoot(self, observation: Dict) -> Dict:
        fallback = super().shoot(observation)
        task = (
            "你是猎人且当前出局，可选择是否开枪带走一名存活玩家。请仅输出一个 JSON 对象，格式为："
            '{"thought": "开枪决策理由", "target": 目标座位号整数或null}'
        )
        parsed = self._chat_json(task, observation)
        target = parsed.get("target")
        valid = self._valid_seats(observation, exclude_self=True)
        if target is None:
            return {"target": None, "thought": str(parsed.get("thought", ""))}
        if isinstance(target, int) and target in valid:
            return {"target": target, "thought": str(parsed.get("thought", ""))}
        return fallback