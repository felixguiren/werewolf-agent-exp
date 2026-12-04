import json
from pathlib import Path

from config.settings import LOGS_DIR
from engine.game import WerewolfGame


def main() -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    out_file: Path = LOGS_DIR / "ablation_30_games.jsonl"

    groups = [
        ("G0_V_base_W_base", "S0_base", "S0_base"),
        ("G1_V_cot_W_base", "S1_cot", "S0_base"),
        ("G2_V_belief_W_base", "S2_belief", "S0_base"),
    ]
    games_per_group = 10

    with out_file.open("w", encoding="utf-8") as f:
        for group_name, v_strat, w_strat in groups:
            v_wins = 0
            group_tokens = 0
            for i in range(1, games_per_group + 1):
                seed = 1000 + i
                game_id = f"{group_name}_{i:02d}"
                game = WerewolfGame(
                    game_id=game_id,
                    strategies=[v_strat, w_strat],
                    seed=seed,
                    use_llm=True,
                    model="deepseek-chat",
                    exp_group=group_name,
                    village_strategy=v_strat,
                    wolf_strategy=w_strat,
                )
                result = game.run()
                f.write(json.dumps(result.__dict__, ensure_ascii=False) + "\n")
                f.flush()

                if result.winner == "village":
                    v_wins += 1
                group_tokens += getattr(result, "token_usage", {}).get("total_tokens", 0)
                print(
                    f"[{group_name}] 第 {i:02d}/{games_per_group} 局 | "
                    f"胜者: {result.winner:<8} | 天数: {result.rounds} | "
                    f"Tokens: {getattr(result, 'token_usage', {}).get('total_tokens', 0)}"
                )

            print(
                f"--> {group_name} 小结：好人胜率 {v_wins}/{games_per_group} ({v_wins/games_per_group:.0%})，"
                f"累计 Tokens: {group_tokens}\n"
            )

    print(f"30 局对照实验全部完成，日志已保存至：{out_file}")


if __name__ == "__main__":
    main()