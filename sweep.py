"""Balayage : la propagation négative peut-elle être forte sans casser P1 ?"""
from dtc import graph as G
from dtc.graph import RelationPolicy
from dtc.scenarios import lineage_compromise, injection_resistance
from dtc.experiment import run, run_injection

BASE = {"copy":(0.90,0.30),"derivation":(0.70,0.20),"transformation":(0.60,0.18),
        "aggregation":(0.40,0.10),"reference":(0.25,0.05)}

def set_scale(sm, sp):
    for k,(gm,gp) in BASE.items():
        old = G.RELATION_POLICIES[k]
        G.RELATION_POLICIES[k] = RelationPolicy(k, old.theta, gm*sm, gp*sp)

print(f"{'γ⁻ ×':>6}{'γ⁺ ×':>7}{'couverture':>12}{'faux pos.':>11}{'uplift inj.':>13}")
print("-"*49)
for sm in [1,2,4,8,16,32]:
    set_scale(sm, 1.0)
    r = {x.model:x for x in run(lineage_compromise(seed=42), 55.0, 0.45)}["dtc"]
    inj = run_injection(injection_resistance(), 10.0)["dtc"]
    print(f"{sm:>6}{1.0:>7}{r.coverage:>11.1%}{r.false_positive:>11.1%}{inj['uplift']:>13.3f}")

# ---------------------------------------------------------------------------
# Balayage de rho — modulation du poids injecté par la distance au foyer.
# Résultat négatif, reproduit ici sous la configuration PUBLIÉE (avec
# plafonnement), et non plus sous la configuration antérieure.
# ---------------------------------------------------------------------------
import statistics as _st

from dtc.engine import DTCEngine as _Engine
from validate import (CALIB_SEEDS as _CS, auc as _auc, fp_rate as _fp,
                      set_gamma_scale as _sg, varied_scenario as _vs,
                      T_EVAL as _TE)

_sg(48)
print()
print(f"{'ρ':>6}{'AUC calib.':>13}{'faux pos.':>12}")
print("-" * 31)
for _rho in [1.0, 0.8, 0.6, 0.3]:
    _a, _f = [], []
    for _s in _CS:
        _scn = _vs(_s)
        _m = _Engine(graph=_scn.graph, rho=_rho)
        for _t, _d, _ev in _scn.timeline:
            _m.add_evidence(_d, _ev)
        _p = [(_m.projected(_d, _TE), _n.truly_affected)
              for _d, _n in _scn.graph.nodes.items()]
        _a.append(_auc(_p))
        _f.append(_fp(_p, 0.45))
    print(f"{_rho:>6.1f}{_st.mean(_a):>13.3f}{_st.mean(_f):>11.1%}")
print()
print("ρ dégrade la détection et ne réduit pas les faux positifs : le meilleur")
print("point admissible reste ρ = 1.0, sans modulation. Hypothèse réfutée.")
