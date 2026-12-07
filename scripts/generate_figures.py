#!/usr/bin/env python3
"""
Generates 300-DPI publication figures for paper/main.tex and README.md
directly from SHA-256 verified sessions in data/raw/.
"""

from pathlib import Path
import lightgbm as lgb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedGroupKFold

from src.feature_pipeline import build_features
from src.neurosymbolic_detector import apply_symbolic_guardrails, compute_human_h0_threshold
from src.run_benchmark import cartea_optimal_threshold, delong_roc_test, load_verified_raw_sessions
from src.static_toxicity import attach_static_features

plt.rcParams.update({
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.labelsize": 10,
    "legend.fontsize": 8.5,
    "figure.dpi": 300,
})


def main():
    raw_dir = Path("data/raw")
    game_df, kernel_df, session_binaries = load_verified_raw_sessions(raw_dir)
    game_df["os_tag"] = np.where(game_df["session_id"] < 200, "linux", "win10")
    df = attach_static_features(
        build_features(game_df, kernel_df),
        session_binaries=session_binaries,
        is_real_data=True,
    )

    kernel_cols = [
        "net_jitter_ms", "last_hw_irq", "hw_irq_ratio_500ms",
        "input_events_500ms", "mem_read_vol_500ms", "mem_syscall_cnt_500ms",
        "syscall_jitter_500ms", "sched_imbalance_500ms", "event_burst_500ms",
        "kernel_to_action_lag_ms",
    ]
    tda_cols = kernel_cols + ["tda_h0_persistence", "tda_h1_loop_persistence"]
    irq_cols = ["last_hw_irq", "hw_irq_ratio_500ms", "input_events_500ms", "net_jitter_ms"]

    sgkf = StratifiedGroupKFold(n_splits=3)
    fpr_grid = np.linspace(0, 1, 200)
    stages = {
        "IRQ Only": (irq_cols, "#7f8c8d", "--"),
        "Kernel Microstructure": (kernel_cols, "#2980b9", "-."),
        "Kernel + TDA (H0+H1)": (tda_cols, "#27ae60", "-"),
        "Full Neuro-Symbolic": (tda_cols, "#8e44ad", "-"),
    }

    tprs_by_stage = {k: [] for k in stages}
    aucs_by_stage = {k: [] for k in stages}
    oof_y, oof_kern, oof_tda, oof_grd = [], [], [], []

    for fold, (tr_idx, te_idx) in enumerate(sgkf.split(df, df["is_toxic"], groups=df["session_id"])):
        tr_df, te_df = df.iloc[tr_idx].copy(), df.iloc[te_idx].copy()
        norm_cols = ["input_events_500ms", "event_burst_500ms", "syscall_jitter_500ms", "sched_imbalance_500ms", "kernel_to_action_lag_ms"]
        for os_name in tr_df["os_tag"].unique():
            m_tr = tr_df["os_tag"] == os_name
            m_te = te_df["os_tag"] == os_name
            if m_tr.sum() > 5 and m_te.sum() > 0:
                mu = tr_df.loc[m_tr, norm_cols].mean()
                sd = tr_df.loc[m_tr, norm_cols].std().replace(0, 1.0).fillna(1.0)
                tr_df.loc[m_tr, norm_cols] = (tr_df.loc[m_tr, norm_cols] - mu) / sd
                te_df.loc[m_te, norm_cols] = (te_df.loc[m_te, norm_cols] - mu) / sd

        y_tr, y_te = tr_df["is_toxic"].to_numpy(), te_df["is_toxic"].to_numpy()
        oof_y.append(y_te)

        for label, (cols, _, _) in stages.items():
            clf = lgb.LGBMClassifier(
                n_estimators=120, learning_rate=0.05, num_leaves=15,
                class_weight="balanced", random_state=42 + fold, verbose=-1
            )
            clf.fit(tr_df[cols], y_tr)
            preds = clf.predict_proba(te_df[cols])[:, 1]
            if label == "Full Neuro-Symbolic":
                h0_th = compute_human_h0_threshold(tr_df)
                preds = apply_symbolic_guardrails(te_df, preds, h0_human_threshold=h0_th)
                oof_grd.append(preds)
            elif label == "Kernel Microstructure":
                oof_kern.append(preds)
            elif label == "Kernel + TDA (H0+H1)":
                oof_tda.append(preds)

            fpr, tpr, _ = roc_curve(y_te, preds)
            interp_tpr = np.interp(fpr_grid, fpr, tpr)
            interp_tpr[0] = 0.0
            tprs_by_stage[label].append(interp_tpr)
            aucs_by_stage[label].append(roc_auc_score(y_te, preds))

    z_tda, p_tda = delong_roc_test(np.concatenate(oof_y), np.concatenate(oof_kern), np.concatenate(oof_tda))

    # --- FIGURE 1: ROC Curves with Cross-Session Variance Bands ---
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    for label, (_, color, ls) in stages.items():
        mean_tpr = np.mean(tprs_by_stage[label], axis=0)
        std_tpr = np.std(tprs_by_stage[label], axis=0)
        mean_auc = np.mean(aucs_by_stage[label])
        std_auc = np.std(aucs_by_stage[label])
        ax.plot(fpr_grid, mean_tpr, color=color, linestyle=ls, lw=2.0,
                label=f"{label} (AUC = {mean_auc:.3f} ± {std_auc:.3f})")
        ax.fill_between(fpr_grid, np.maximum(0, mean_tpr - std_tpr), np.minimum(1, mean_tpr + std_tpr),
                        color=color, alpha=0.12)

    ax.plot([0, 1], [0, 1], "k:", lw=1.0, label="Random Baseline (AUC = 0.500)")
    ax.set_title(f"Cross-Session ROC Ablation (DeLong Kernel vs. +TDA: z={z_tda:.2f}, p={p_tda:.2e})")
    ax.set_xlabel("False Positive Rate (Human Actions Flagged)")
    ax.set_ylabel("True Positive Rate (Bot Recall)")
    ax.legend(loc="lower right", frameon=True)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    for out in (Path("paper/figures/fig1_roc_delong_ablation.png"), Path("docs/figures/fig1_roc_delong_ablation.png")):
        fig.savefig(out, dpi=300)
    plt.close(fig)

    # --- FIGURE 2: TDA H0 & H1 Topological Persistence Across Regimes ---
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.8))
    regimes = ["human", "bot_mem", "bot_uinput", "bot_stealth_jitter", "bot_throttled_burst"]
    short_names = ["Human", "Bot\n(Mem)", "Bot\n(uinput)", "Bot\n(Jitter)", "Bot\n(Burst)"]
    palette = ["#2ecc71", "#e74c3c", "#e67e22", "#9b59b6", "#34495e"]

    for ax, col, title in [
        (axes[0], "tda_h0_persistence", "0D Persistence ($H_0$ MST Length)"),
        (axes[1], "tda_h1_loop_persistence", "1D Loop Persistence ($H_1$ Cycle Score)"),
    ]:
        data = [df[df["regime"] == r][col].to_numpy() for r in regimes]
        bp = ax.boxplot(data, tick_labels=short_names, patch_artist=True, showfliers=False)
        for patch, color in zip(bp["boxes"], palette):
            patch.set_facecolor(color)
            patch.set_alpha(0.75)
        ax.set_title(title)
        ax.grid(axis="y", alpha=0.25)

    fig.suptitle("Topological Persistence Across Human and Adversarial Bot Regimes", y=1.02)
    fig.tight_layout()
    for out in (Path("paper/figures/fig2_tda_phase_space.png"), Path("docs/figures/fig2_tda_phase_space.png")):
        fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)

    print("[DONE] Saved 300-DPI publication figures to paper/figures/ and docs/figures/")


if __name__ == "__main__":
    main()
