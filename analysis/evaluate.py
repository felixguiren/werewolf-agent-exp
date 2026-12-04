import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

import matplotlib.pyplot as plt
import numpy as np

from config.settings import LOGS_DIR

plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False


def load_logs(path: Path) -> List[Dict]:
    records = []
    if not path.exists():
        return records
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def is_player_winner(player: Dict, winner: str) -> bool:
    role = player.get("role", "")
    camp = "werewolf" if role == "werewolf" else "village"
    return camp == winner


def main() -> None:
    project_root = LOGS_DIR.resolve().parent
    out_dir = project_root / "analysis"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 合并消融对照日志与混合角色日志（共60局）
    ablation_games = load_logs(LOGS_DIR / "ablation_30_games.jsonl")
    mixed_games = load_logs(LOGS_DIR / "mixed_role_30_games.jsonl")
    games = ablation_games + mixed_games

    if not games:
        games = load_logs(LOGS_DIR / "deepseek_pilot_2_games.jsonl")
    if not games:
        print("未找到任何对局日志。")
        return

    print(f"已加载对局日志：共 {len(games)} 局（消融对照 {len(ablation_games)} 局 + 混合角色 {len(mixed_games)} 局）\n")

    # 1. 按实验组汇总指标
    group_order = [
        "G0_V_base_W_base",
        "G1_V_cot_W_base",
        "G2_V_belief_W_base",
        "RandomRole_MixedStrategy",
    ]
    grouped: Dict[str, List[Dict]] = defaultdict(list)
    for g in games:
        grouped[g.get("exp_group") or "pilot"].append(g)

    ordered_groups = [k for k in group_order if k in grouped] + [
        k for k in grouped.keys() if k not in group_order
    ]

    print(
        f"{'实验组':<24} {'局数':>4} {'好人胜率':>8} {'狼人胜率':>8} "
        f"{'平均天数':>8} {'放逐狼准确率':>13} {'均局Tokens':>11}"
    )
    print("-" * 90)

    village_win_rates: List[float] = []
    avg_tokens_list: List[float] = []
    convergence_data: Dict[str, List[float]] = {}

    for g_name in ordered_groups:
        g_list = grouped[g_name]
        n = len(g_list)
        v_wins = sum(1 for g in g_list if g.get("winner") == "village")
        w_wins = sum(1 for g in g_list if g.get("winner") == "werewolf")
        avg_rounds = sum(g.get("rounds", 0) for g in g_list) / n
        avg_tokens = sum(g.get("token_usage", {}).get("total_tokens", 0) for g in g_list) / n

        banish_total = 0
        banish_wolf = 0
        cum_v_wins: List[float] = []
        running_v = 0

        for idx, g in enumerate(g_list, start=1):
            if g.get("winner") == "village":
                running_v += 1
            cum_v_wins.append(running_v / idx)

            seat_role = {p["seat"]: p["role"] for p in g.get("players", [])}
            for ev in g.get("events", []):
                if ev.get("phase") == "day_vote" and ev.get("banished_seat") is not None:
                    banish_total += 1
                    if seat_role.get(ev["banished_seat"]) == "werewolf":
                        banish_wolf += 1

        acc_str = f"{banish_wolf}/{banish_total} ({banish_wolf/banish_total:.0%})" if banish_total else "N/A"
        print(
            f"{g_name:<24} {n:>4} {v_wins/n:>7.0%} {w_wins/n:>7.0%} "
            f"{avg_rounds:>8.2f} {acc_str:>13} {avg_tokens:>11.0f}"
        )

        village_win_rates.append(v_wins / n)
        avg_tokens_list.append(avg_tokens)
        convergence_data[g_name] = cum_v_wins

    # 2. 统计各策略综合胜率 & 角色 x 策略明细
    role_strat_counts: Dict[tuple, int] = defaultdict(int)
    role_strat_wins: Dict[tuple, int] = defaultdict(int)
    strat_counts: Dict[str, int] = defaultdict(int)
    strat_wins: Dict[str, int] = defaultdict(int)

    for g in games:
        winner = g.get("winner", "")
        for p in g.get("players", []):
            role = p.get("role", "unknown")
            strat = p.get("strategy", "unknown")
            won = is_player_winner(p, winner)
            role_strat_counts[(role, strat)] += 1
            strat_counts[strat] += 1
            if won:
                role_strat_wins[(role, strat)] += 1
                strat_wins[strat] += 1

    print("\n【全样本各策略综合胜率（按所属阵营胜负计）】")
    for strat in sorted(strat_counts.keys()):
        c = strat_counts[strat]
        w = strat_wins[strat]
        print(f"  {strat:<12}: {w:>3}/{c:<3} ({w/c:.0%})")

    print("\n【全样本 角色 × 策略 胜率明细】")
    print(f"{'角色':<12} {'策略':<12} {'样本数':>6} {'获胜数':>6} {'胜率':>8}")
    print("-" * 48)
    for (role, strat) in sorted(role_strat_counts.keys()):
        c = role_strat_counts[(role, strat)]
        w = role_strat_wins[(role, strat)]
        print(f"{role:<12} {strat:<12} {c:>6} {w:>6} {w/c:>7.0%}")

    # 图1：4组好人胜率 + 均局 Token 消耗双视角对比图
    fig, ax1 = plt.subplots(figsize=(9.5, 5))
    x = np.arange(len(ordered_groups))
    width = 0.42

    bars = ax1.bar(
        x - width / 2,
        [r * 100 for r in village_win_rates],
        width=width,
        label="好人胜率 (%)",
    )
    for bar, rate in zip(bars, village_win_rates):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.5,
            f"{rate:.0%}",
            ha="center",
            va="bottom",
            fontsize=9.5,
        )

    ax1.set_ylim(0, 108)
    ax1.set_ylabel("好人阵营胜率 (%)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(ordered_groups, rotation=12, ha="right")
    ax1.set_title("各实验组好人胜率与平均 Token 开销对比（共 60 局）")

    ax2 = ax1.twinx()
    tok_bars = ax2.bar(
        x + width / 2,
        [t / 1000 for t in avg_tokens_list],
        width=width,
        color="#F28E2B",
        alpha=0.85,
        label="均局 Tokens (k)",
    )
    for bar, tok in zip(tok_bars, avg_tokens_list):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.5,
            f"{tok/1000:.1f}k",
            ha="center",
            va="bottom",
            fontsize=9,
            color="#B85D00",
        )
    max_tok_k = max(avg_tokens_list) / 1000 if avg_tokens_list else 30
    ax2.set_ylim(0, max_tok_k * 1.25)
    ax2.set_ylabel("平均单局 Token 消耗 (千 Tokens)", color="#B85D00")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left")

    fig.tight_layout()
    bar_path = out_dir / "win_rate_comparison.png"
    fig.savefig(bar_path, dpi=200)
    plt.close(fig)

    # 图2：多组好人胜率随对局数收敛曲线对比
    plt.figure(figsize=(9, 4.8))
    for g_name in ordered_groups:
        curve = convergence_data[g_name]
        xs = list(range(1, len(curve) + 1))
        plt.plot(xs, [c * 100 for c in curve], marker="o", markersize=4, label=g_name)
    plt.ylim(0, 105)
    plt.xlabel("组内累计对局数")
    plt.ylabel("累计好人胜率 (%)")
    plt.title("各实验组好人胜率随对局数的收敛曲线对比")
    plt.legend()
    plt.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout()
    line_path = out_dir / "win_rate_convergence.png"
    plt.savefig(line_path, dpi=200)
    plt.close()

    # 图3：角色 x 策略 胜率热力图
    roles = ["seer", "hunter", "villager", "werewolf"]
    strats = ["S0_base", "S1_cot", "S2_belief"]
    matrix = np.zeros((len(roles), len(strats)))
    annot_texts = [["" for _ in strats] for _ in roles]

    for i, r in enumerate(roles):
        for j, s in enumerate(strats):
            c = role_strat_counts.get((r, s), 0)
            w = role_strat_wins.get((r, s), 0)
            rate = (w / c * 100) if c > 0 else 0.0
            matrix[i, j] = rate
            annot_texts[i][j] = f"{rate:.0f}%\n({w}/{c})" if c > 0 else "N/A"

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    im = ax.imshow(matrix, cmap="YlGnBu", vmin=0, vmax=100)
    ax.set_xticks(np.arange(len(strats)))
    ax.set_yticks(np.arange(len(roles)))
    ax.set_xticklabels(strats)
    ax.set_yticklabels(roles)
    ax.set_title("角色 × 策略胜率矩阵（含样本量 n，共 60 局）")

    for i in range(len(roles)):
        for j in range(len(strats)):
            val = matrix[i, j]
            text_color = "white" if val >= 65 else "#111111"
            ax.text(j, i, annot_texts[i][j], ha="center", va="center", color=text_color, fontsize=9.5)

    cbar = fig.colorbar(im, ax=ax)
    cbar.set_label("所属阵营胜率 (%)")
    fig.tight_layout()
    heatmap_path = out_dir / "role_strategy_heatmap.png"
    fig.savefig(heatmap_path, dpi=200)
    plt.close(fig)

    print(f"\n对比图表已保存至：\n  - {bar_path}\n  - {line_path}\n  - {heatmap_path}")


if __name__ == "__main__":
    main()