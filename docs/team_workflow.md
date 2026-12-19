# Team workflow (3 members) — evidence of individual contribution on GitHub

The assignment requires the commit history to show each member's contribution. The code base is organised so that each member
owns a coherent part and reviews another's:

| Member | Owns | Reviews |
|---|---|---|
| A | `src/lorawan_ma/game.py`, `radio.py`, `consensus.py`, `strategies.py`, `analysis/`, `docs/design/mathematical_model.md` | `live.py` |
| B | `src/lorawan_ma/mqtt_client.py`, `messages.py`, `topics.py`, `agents.py`, `live.py`, `docs/design/mqtt_spec.md`, `uml/` | `kb.py` |
| C | `src/lorawan_ma/kb.py`, `kb/`, `experiments/`, `paper/`, `slides/` | `game.py` |

Suggested practice: one branch per task, pull requests reviewed by the "reviews" member, commit messages in English, no squash
of the whole project into a single commit. The initial import of this archive should be split into several commits by owner.
