"""LaTeX tables and figure for the learning / CNP scenarios (E6-E8), generated from results/*.csv.
Output: ../paper_final/tables/*.tex and experiments/figures/f8_scenarios.{pdf,png}"""
import os
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

here = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(here, "results"); FIG = os.path.join(here, "figures")
OUT = os.path.join(here, "..", "paper_final", "tables"); os.makedirs(OUT, exist_ok=True)
ci = lambda x: float(stats.t.ppf(0.975, len(x) - 1) * np.std(x, ddof=1) / np.sqrt(len(x))) if len(x) > 1 else 0.0
e1 = pd.read_csv(f"{RES}/e1_scenarios.csv"); e6 = pd.read_csv(f"{RES}/e6_learning_cnp.csv")
e7 = pd.read_csv(f"{RES}/e7_dql_ablation.csv"); e8 = pd.read_csv(f"{RES}/e8_cnp_phi.csv")
NAME = {"selfish": "Selfish", "nash": "Nash", "consensus": "Consensus", "centralized": "Centralised", "ql": "Q-Learning", "dql": "Double-Q (async)", "cnp": "CNP"}
ORDER = ["selfish", "nash", "consensus", "centralized", "ql", "dql", "cnp"]

# common frame: E1 rows for selfish/nash/consensus/centralised (same seeds, same populations), E6 rows for the new ones
cols = ["n", "seed", "level", "scenario", "pdr_pkt", "pdr_crit", "energy_per_rx_mJ", "jain_pdr", "publishes", "downlinks", "iterations"]
old = e1[e1.scenario.isin(["selfish", "nash", "consensus", "centralized"])][cols]
new = e6[e6.scenario.isin(["ql", "dql", "cnp"])][cols]
allr = pd.concat([old, new])
allr.to_csv(f"{RES}/final_scenarios_merged.csv", index=False)

def cell(d, c, f="{:.3f}"):
    return (f + r"{{\scriptsize$\pm$" + f + "}}").format(d[c].mean(), ci(d[c].values)) if False else f.format(d[c].mean())

def tab_main(level, ns, label, caption):
    rows = []
    for n in ns:
        for s in ORDER:
            d = allr[(allr.level == level) & (allr.n == n) & (allr.scenario == s)]
            if d.empty: continue
            pub = d.publishes.mean()
            pubs = "--" if np.isnan(pub) or pub == 0 else (f"{pub:,.0f}".replace(",", r"\,"))
            dl = "--" if np.isnan(d.downlinks.mean()) else f"{d.downlinks.mean():.0f}"
            rows.append(f"{n} & {NAME[s]} & {d.pdr_pkt.mean():.3f} $\\pm${ci(d.pdr_pkt.values):.3f} & {d.pdr_crit.mean():.3f} & {d.energy_per_rx_mJ.mean():.1f} & {d.jain_pdr.mean():.3f} & {dl} & {pubs}\\\\")
        rows.append("\\midrule")
    rows = rows[:-1]
    t = ("\\begin{table*}[t]\n\\caption{" + caption + "}\n\\label{" + label + "}\n\\centering\\small\n"
         "\\begin{tabular}{rlccccrr}\n\\toprule\n$N$ & scenario & PDR (packets) & PDR alarms & E/rx [mJ] & Jain & DL & Pub.\\\\\n\\midrule\n"
         + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n\\end{table*}\n")
    open(f"{OUT}/{label.split(':')[1]}.tex", "w").write(t)

tab_main("stress", [500, 1000], "tab:e6stress",
         "All seven coordination scenarios, stress load, analytic PDR (the packet-level simulation agrees within 0.002--0.004; 10 seeds, mean $\\pm$ 95\\,\\% CI for the packet PDR). DL: downlinks to reconfigure devices at the end; Pub.: control-plane MQTT publishes (for Q-learning: load reports of the training epochs; the online learning phase additionally causes the reconfigurations of Table~\\ref{tab:switches}).")
tab_main("nominal", [1000], "tab:e6nominal", "Nominal load, $N{=}1000$ (10 seeds): learning does not help when the channel is not congested.")

# ablation
v = e7.copy(); v["share"] = (v.welfare - v.welfare_selfish) / (v.welfare_nash - v.welfare_selfish)
rows = []
for var in e7.variant.unique():
    r = []
    for n in (500, 1000):
        d = v[(v.n == n) & (v.variant == var)]
        r += [f"{d.share.mean():.2f} $\\pm${ci(d.share.values):.2f}", f"{d.max_regret.mean():.2f}", f"{d.switches.mean():,.0f}".replace(",", r"\,")]
    rows.append(f"{var} & " + " & ".join(r) + "\\\\")
t = ("\\begin{table}[t]\n\\caption{Ablation of the Q-learning agent, stress load. Share: fraction of the welfare gain of Nash over selfish that is recovered (1 = Nash); regret: largest unilateral gain left to a device; Sw.: number of resource changes during training (each needs a downlink online).}\n"
     "\\label{tab:ablation}\n\\centering\\footnotesize\\setlength{\\tabcolsep}{2.5pt}\n\\begin{tabular}{@{}lcccccc@{}}\n\\toprule\n& \\multicolumn{3}{c}{$N{=}500$} & \\multicolumn{3}{c}{$N{=}1000$}\\\\\n"
     "\\cmidrule(lr){2-4}\\cmidrule(lr){5-7}\nvariant & share & regret & Sw. & share & regret & Sw.\\\\\n\\midrule\n" + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n\\end{table}\n")
open(f"{OUT}/ablation.tex", "w").write(t)

# CNP phi
f = e8.copy(); f["ratio"] = f.welfare / f.welfare_nash
rows = []
for phi in list(map(str, [0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 1.0])) + ["auto"]:
    r = []
    for n in (500, 1000):
        d = f[(f.level == "stress") & (f.n == n) & (f.phi == phi)]
        r += [f"{d.ratio.mean():.3f}", f"{d.forced.mean():.0f}", f"{d.msgs.mean():,.0f}".replace(",", r"\,")]
    rows.append(f"{phi} & " + " & ".join(r) + "\\\\")
t = ("\\begin{table}[t]\n\\caption{Contract Net Protocol: admission level $\\varphi$ (stress load). Ratio: welfare relative to Nash; Forced: devices placed beyond the admission level when no capacity is left; Msg.: CFP, bid and award messages (``auto'' pays for all trials).}\n"
     "\\label{tab:cnpphi}\n\\centering\\footnotesize\\setlength{\\tabcolsep}{2.5pt}\n\\begin{tabular}{@{}lcccccc@{}}\n\\toprule\n& \\multicolumn{3}{c}{$N{=}500$} & \\multicolumn{3}{c}{$N{=}1000$}\\\\\n"
     "\\cmidrule(lr){2-4}\\cmidrule(lr){5-7}\n$\\varphi$ & ratio & forced & msg. & ratio & forced & msg.\\\\\n\\midrule\n" + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n\\end{table}\n")
open(f"{OUT}/cnpphi.tex", "w").write(t)

# switches table (online learning cost)
sw = e6[(e6.scenario.isin(["ql", "dql"])) & (e6.level == "stress")].groupby(["n", "scenario"]).switches.mean().unstack()
rows = [f"{n} & {sw.loc[n,'ql']:,.0f} & {sw.loc[n,'dql']:,.0f}\\\\".replace(",", r"\,") for n in (100, 250, 500, 750, 1000)]
open(f"{OUT}/switches.tex", "w").write("\\begin{table}[t]\n\\caption{Resource changes during the 400 training epochs (stress load); each would be a downlink in a deployment that learns online.}\n\\label{tab:switches}\n\\centering\\small\n\\begin{tabular}{rcc}\n\\toprule\n$N$ & Q-Learning & Double-Q\\\\\n\\midrule\n" + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n\\end{table}\n")

# figure f8: PDR and message cost by scenario, stress N=1000
COL = {"selfish": "#D55E00", "nash": "#0072B2", "consensus": "#009E73", "centralized": "#000000", "ql": "#CC79A7", "dql": "#E69F00", "cnp": "#56B4E9"}
plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.alpha": .25, "figure.dpi": 150, "savefig.bbox": "tight"})
fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.7))
d0 = allr[(allr.level == "stress") & (allr.n == 1000)]
x = np.arange(len(ORDER))
for k, (col, lab, off) in enumerate((("pdr_pkt", "all packets", -0.2), ("pdr_crit", "alarms", 0.2))):
    m = [d0[d0.scenario == s][col].mean() for s in ORDER]; e = [ci(d0[d0.scenario == s][col].values) for s in ORDER]
    axs[0].bar(x + off, m, 0.4, yerr=e, capsize=2, color=[COL[s] for s in ORDER], alpha=0.95 if k == 0 else 0.45, label=lab)
axs[0].set_xticks(x); axs[0].set_xticklabels([NAME[s].replace(" (async)", "\n(async)") for s in ORDER], rotation=30, ha="right")
axs[0].set_ylim(0.4, 0.8); axs[0].set_ylabel("PDR, stress, $N$=1000"); axs[0].legend(frameon=False, fontsize=7)
for s in ["nash", "consensus", "centralized", "ql", "dql", "cnp"]:
    d = d0[d0.scenario == s]
    pub = d.publishes.mean()
    if np.isnan(pub) or pub == 0: continue
    axs[1].scatter(pub, d.pdr_pkt.mean(), color=COL[s], s=40, label=NAME[s], zorder=3)
axs[1].scatter([d0[d0.scenario == "selfish"].publishes.fillna(0).mean() + 1], [d0[d0.scenario == "selfish"].pdr_pkt.mean()], color=COL["selfish"], s=40, label="Selfish (0 msg)")
axs[1].set_xscale("log"); axs[1].set_xlabel("control-plane MQTT publishes"); axs[1].set_ylabel("PDR (packets)"); axs[1].legend(frameon=False, fontsize=6, ncol=2)
fig.savefig(f"{FIG}/f8_scenarios.pdf"); fig.savefig(f"{FIG}/f8_scenarios.png"); plt.close(fig)
print(open(f"{OUT}/tab_e6stress.tex").read() if False else "ok")

# LaTeX-safe labels for p_act in the ablation table
import re as _re
_p = f"{OUT}/ablation.tex"
_s = open(_p).read()
_s = _re.sub(r"p_act=([0-9.]+)", lambda m: "$p_\\text{act}{=}" + m.group(1) + "$", _s)
open(_p, "w").write(_s)
