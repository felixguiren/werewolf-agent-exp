from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = PROJECT_ROOT / "logs"

# 6人局配置：2狼人、2平民、1预言家、1猎人（规则清晰、状态机简单）
ROLES_6P = ["werewolf", "werewolf", "villager", "villager", "seer", "hunter"]
WEREWOLF_ROLES = {"werewolf"}
MAX_DAYS = 6  # 防止极端情况死循环的保护上限