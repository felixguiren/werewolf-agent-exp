import json
from pathlib import Path

from config.settings import LOGS_DIR
from engine.game import WerewolfGame


def main() -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    strategies = ["S0_base", "S1_cot", "S2_belief"]
    out_file: Path = LOGS_DIR / "mock_20_games.jsonl"

    with out_file.open("w", encoding="utf-8") as f:
        for i in range(1, 21):
            game = WerewolfGame(game_id=f"mock_{i:03d}", strategies=strategies, seed=100 + i)
            result = game.run()
            f.write(json.dumps(result.__dict__, ensure_ascii=False) + "\n")

    print(f"完成 20 局本地模拟，日志已保存至：{out_file}")


if __name__ == "__main__":
    main()