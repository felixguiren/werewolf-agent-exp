import json
from pathlib import Path

from config.settings import LOGS_DIR
from engine.game import WerewolfGame


def main() -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    strategies = ["S0_base", "S1_cot", "S2_belief"]
    out_file: Path = LOGS_DIR / "deepseek_pilot_2_games.jsonl"

    with out_file.open("w", encoding="utf-8") as f:
        for i in range(1, 3):
            print(f"\n=== 开始第 {i} 局 DeepSeek 真实对局 ===")
            game = WerewolfGame(
                game_id=f"ds_pilot_{i:03d}",
                strategies=strategies,
                seed=200 + i,
                use_llm=True,
                model="deepseek-chat",
            )
            result = game.run()
            f.write(json.dumps(result.__dict__, ensure_ascii=False) + "\n")
            print(f"第 {i} 局结束 | 胜者: {result.winner} | 总天数: {result.rounds}")
            for ev in result.events:
                if ev.get("phase") == "day_speech":
                    print(f"  [Day {ev['day']}] P{ev['seat']}({ev['strategy']}): {ev['speech']}")

    print(f"\n试点对局完成，完整日志（含内心 thought）已保存至：{out_file}")


if __name__ == "__main__":
    main()