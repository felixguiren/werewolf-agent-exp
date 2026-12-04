import json
from pathlib import Path

from config.settings import LOGS_DIR
from engine.game import WerewolfGame


def main() -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    out_file: Path = LOGS_DIR / "mixed_role_30_games.jsonl"

    strategies = ["S0_base", "S1_cot", "S2_belief"]
    # 按比例随机分配到各角色（可按需修改权重，例如 [0.34, 0.33, 0.33]）
    strategy_weights = [0.34, 0.33, 0.33]
    total_games = 30

    with out_file.open("w", encoding="utf-8") as f:
        for i in range(1, total_games + 1):
            seed = 2000 + i
            game = WerewolfGame(
                game_id=f"mixed_role_{i:02d}",
                strategies=strategies,
                strategy_weights=strategy_weights,
                random_strategy_by_role=True,
                seed=seed,
                use_llm=True,
                model="deepseek-chat",
                exp_group="RandomRole_MixedStrategy",
            )
            result = game.run()
            f.write(json.dumps(result.__dict__, ensure_ascii=False) + "\n")
            f.flush()

            role_map_str = ", ".join(
                f"P{p['seat']}({p['role']}:{p['strategy']})" for p in result.players
            )
            print(
                f"[{i:02d}/{total_games}] 胜者: {result.winner:<8} | 天数: {result.rounds} | "
                f"Tokens: {getattr(result, 'token_usage', {}).get('total_tokens', 0)} | {role_map_str}"
            )

    print(f"\n混合角色随机策略实验完成，日志已保存至：{out_file}")


if __name__ == "__main__":
    main()