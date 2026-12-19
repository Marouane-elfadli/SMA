"""Build kb/lorawan_kb.owl and kb/lorawan_rules.pl from the default parameters."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lorawan_ma.kb import KnowledgeBase
from lorawan_ma.scenario import default_gateways

here = os.path.dirname(os.path.abspath(__file__))
kb = KnowledgeBase(gateways=[tuple(map(float, g)) for g in default_gateways(3)])
kb.save(os.path.join(here, "lorawan_kb.owl"))
kb.export_prolog(os.path.join(here, "lorawan_rules.pl"))
try:
    print("HermiT consistency:", kb.check_consistency())
except Exception as e:  # Java/HermiT optional
    print("HermiT not run:", type(e).__name__, e)
print("written:", sorted(os.listdir(here)))
