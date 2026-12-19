from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
import os
R = os.path.join(os.path.dirname(__file__), "..")
FIG = os.path.join(R, "experiments", "figures")
NAVY, ACC, GREY = RGBColor(0x1F,0x2A,0x44), RGBColor(0x0B,0x7A,0x75), RGBColor(0x55,0x5B,0x66)
prs = Presentation(); prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
blank = prs.slide_layouts[6]

def tb(s, x, y, w, h, text, size=20, bold=False, color=NAVY, align=None):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tf = box.text_frame; tf.word_wrap = True
    lines = text if isinstance(text, list) else [text]
    for i, l in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = l; p.font.size = Pt(size); p.font.bold = bold; p.font.color.rgb = color; p.space_after = Pt(8)
        if align: p.alignment = align
    return box

def slide(title, bullets=None, img=None, notes="", speaker="", img_w=6.4, bsize=20):
    s = prs.slides.add_slide(blank)
    bar = s.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(0.12)); bar.fill.solid(); bar.fill.fore_color.rgb = ACC; bar.line.fill.background()
    tb(s, 0.6, 0.35, 12, 0.9, title, 32, True)
    if bullets:
        tb(s, 0.6, 1.5, 12 if not img else 6.0, 5.2, ["• " + b for b in bullets], bsize, color=GREY)
    if img:
        pic = s.shapes.add_picture(os.path.join(FIG, img) if not os.path.isabs(img) else img, Inches(6.9 if bullets else 1.2), Inches(1.5), width=Inches(img_w if bullets else 10.9))
        mh = 5.3
        if pic.height > Inches(mh):
            r = Inches(mh)/pic.height; pic.height = Inches(mh); pic.width = int(pic.width*r)
            if not bullets: pic.left = int((prs.slide_width-pic.width)/2)
    if speaker: tb(s, 0.6, 7.0, 6, 0.4, speaker, 12, color=ACC)
    s.notes_slide.notes_text_frame.text = notes
    return s

s = prs.slides.add_slide(blank)
tb(s, 0.8, 2.0, 11.7, 1.6, "Spectrum and Duty-Cycle Sharing in Dense LoRaWAN Networks", 40, True)
tb(s, 0.8, 3.6, 11.7, 1.0, "Utility-based end devices and congestion games over MQTT", 26, color=ACC)
tb(s, 0.8, 5.2, 11.7, 1.0, ["Master MSID, Multi-Agent Systems applied to IoT, Subject n°22", "Names of the 3 members here"], 18, color=GREY)
s.notes_slide.notes_text_frame.text = "[A, 0:30] Present the team and the topic."

slide("The problem", ["Hundreds of LoRaWAN sensors share few channels and 6 spreading factors (SF)", "ALOHA-like access: same channel + same SF + overlap = collision", "EU868 duty cycle limits airtime; Class A downlinks are scarce", "Question: selfish agents or coordination? at what cost?"],
      notes="[A, 1:00] Motivation. Static parameters do not scale (Bor et al. 2016).", speaker="Speaker A")
slide("Research questions", ["RQ1: price of anarchy, Nash vs social optimum", "RQ2: consensus convergence, agent and gateway failures", "RQ3: PDR versus density, 100 to 1000 devices", "RQ4: are alarms prioritised over telemetry?"],
      notes="[A, 0:45] Four questions, four scenarios: selfish, Nash, consensus, centralised.", speaker="Speaker A")
slide("Agent architecture and MQTT", ["EndDeviceAgent: Sensor, Actuator, UtilityAgent, Strategy pattern", "NetworkServer, Gateway, Application agents", "Knowledge base (OWL, HermiT): duty cycle, SF, classes", "Real Mosquitto broker: QoS 0/1, retained, Last Will, JSON schema"],
      img=os.path.join(R, "paper", "figures", "uml_class.png"), img_w=6.2, bsize=18,
      notes="[A, 1:30] Class diagram. All control traffic goes through the broker. Topic tree on next slide.", speaker="Speaker A")
slide("One decision cycle (sequence diagram)", None, img=os.path.join(R, "paper", "figures", "uml_sequence.png"),
      notes="[A, 1:30] Observation, KB query, utility, consensus loop, choice, downlink, state confirmation. Failure case: Last Will -> restart with survivors.", speaker="Speaker A")
slide("Utility and congestion game", ["U_i = w_i · PDR_i − c · energy_i, c = 0.2", "PDR_i = exp(−load of its (channel, SF) resource)", "Constraints: duty cycle per device, capacity Γ per channel", "Homogeneous case: exact potential (Rosenthal), PNE exists", "Heterogeneous: PNE found in 60/60 instances (empirical)", "PoA on shifted welfare W + c·N (utilities can be ≤ 0)"],
      notes="[B, 2:00] Formal model. Be clear that the proof holds only for the homogeneous case.", speaker="Speaker B", bsize=19)
slide("Four scenarios", ["Selfish: minimum-energy SF, no information", "Nash: best response with exact loads", "Consensus: Metropolis averaging of loads on an overlay, then ε-best response; LWT restart", "Centralised: server maximises welfare, sends downlinks"],
      notes="[B, 1:00] Same agents, strategy swapped (Strategy pattern).", speaker="Speaker B")
slide("RQ3: PDR versus density", ["Nominal: PDR > 0.93 even at N = 1000", "Stress (periods /10): selfish 0.935 → 0.509", "Coordination recovers 7-8 points at N ≥ 500", "Jain index 0.939 → 0.999", "Energy per received packet +31 % (12.2 → 16.0 mJ)"],
      img="f1_pdr_vs_density.png", img_w=6.2, notes="[B, 1:30] Radio simulation agrees with the analytic PDR within ~1 point; it is a simulation, not hardware.", speaker="Speaker B", bsize=18)
slide("RQ1: price of anarchy", ["PoA ≤ 1.035 (stress), ≤ 1.003 (nominal)", "PoS ≈ PoA: equilibrium selection matters little", "Absolute gap grows with N", "Lower bound: worst NE and optimum are heuristic", "Centralised favours alarms: per-packet PDR 0.550 vs Nash 0.584"],
      img="f2_poa.png", img_w=6.2, notes="[C, 1:30] Honest message: the PoA is small, coordination mostly buys fairness and PDR under heavy load.", speaker="Speaker C", bsize=18)
slide("RQ2: consensus", ["Error decays as |λ₂|^t; degree 8: 83 rounds (N=100), 150 (N=1000)", "ε-Nash reached, equal to Nash in quality", "Cost: 18 M MQTT publishes at N = 1000 vs 7 300 for Nash", "Fragile tuning (M, p, ε, degree); tracking variant never converged"],
      img="f3_consensus_rate.png", img_w=6.2, notes="[C, 1:30] Negative results are part of the contribution.", speaker="Speaker C", bsize=18)
slide("Failures: gateway and agent", ["Gateway: stale allocation loses 5 points after a double failure at N = 1000; re-optimisation restores 0.578", "Agent crash: Last Will published, survivors restart without it", "Live over Mosquitto: N = 30, 3 seeds; downlinks all confirmed", "Live consensus: ε-Nash in all runs, strict convergence 2/3"],
      notes="[C, 1:30] Show the failure sequence diagram if asked. Live scale limited to 30 agents.", speaker="Speaker C", bsize=19)
slide("RQ4: criticality and channels", ["Weights 3/2/1: alarm advantage +5 points over telemetry", "10/3/1 adds nothing: the action set is the limit", "More channels is the strongest lever: Nash PDR 0.196 (K=1) → 0.822 (K=8)"],
      img="f4_criticality.png", img_w=6.2, notes="[A, 1:00]", speaker="Speaker A", bsize=19)
slide("Limits", ["Radio is a model (no capture, no inter-SF interference); no hardware", "Consensus does not scale in messages; live validation at N = 30", "PNE existence proved only for the homogeneous case", "Security (TLS, ACL) provided as configuration only; malicious agents not simulated", "EU868 parameters from vendor summaries: to check against ETSI"],
      notes="[B, 1:00] Be upfront.", speaker="Speaker B")
slide("Conclusion", ["PoA small, but coordination improves PDR and fairness under heavy load", "Consensus gives ε-Nash without a global observer, at a high message cost", "Failures are detected (LWT) and recovered", "Next: gossip / hierarchical estimation, MARL, real LoRaWAN testbed"],
      notes="[C, 1:00] Thank you. Questions. Demo: README quick start.", speaker="Speaker C")
slide("Demo and repository", ["mosquitto -c docs/design/mqtt/mosquitto.conf, then experiments/run_live_validation.py (see README)", "pytest: 31 tests with a real broker", "Figures regenerated by experiments/make_figures.py", "Questions?"], notes="[All, 1:00] Backup: Q&A.", speaker="All")
prs.save(os.path.join(os.path.dirname(__file__), "presentation.pptx"))
print(len(prs.slides.__iter__.__self__._sldIdLst), "slides")
