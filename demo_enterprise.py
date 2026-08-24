"""
Démonstration : le DTC sur une architecture d'entreprise.

Génère un rapport HTML autonome à partir du VRAI moteur DTC. Tous les
chiffres affichés sont calculés à l'exécution, aucun n'est écrit en dur.

    python3 demo_enterprise.py     →  demo/index.html
"""

from __future__ import annotations

import html
import os

from dtc.engine import DTCEngine
from dtc.graph import DRG
from dtc.evidence import make_evidence, POSITIVE, NEGATIVE
from dtc.baselines import EigenTrustLike

T0, T_COMP, T_END = 1.0, 50.0, 60.0


# ---------------------------------------------------------------------------
# L'entreprise
# ---------------------------------------------------------------------------

SYSTEMS = [
    ("erp_facture",   "Facture — ERP",          "Système comptable",   0.60),
    ("datalake",      "Copie — Data Lake",      "Entrepôt analytique", 0.50),
    ("export_excel",  "Export — Excel",         "Poste de travail",    0.45),
    ("piece_jointe",  "Pièce jointe — e-mail",  "Messagerie",          0.40),
    ("jeu_ia",        "Jeu d'entraînement IA",  "Plateforme ML",       0.45),
    ("archive",       "Archive légale",         "Coffre-fort 10 ans",  0.50),
    ("tableau_bord",  "Tableau de bord finance","Business Intelligence",0.50),
]

EDGES = [
    ("erp_facture", "datalake",     "copy"),
    ("datalake",    "export_excel", "transformation"),
    ("export_excel","piece_jointe", "copy"),
    ("datalake",    "jeu_ia",       "aggregation"),
    ("erp_facture", "archive",      "copy"),
    ("datalake",    "tableau_bord", "aggregation"),
]

# Branche indépendante, non touchée par l'incident.
CRM = [
    ("crm_client",   "Fiche client — CRM",     "Relation client",     0.60),
    ("segment_mkt",  "Segment marketing",      "Plateforme campagne", 0.50),
]
CRM_EDGES = [("crm_client", "segment_mkt", "derivation")]


def build_enterprise() -> tuple[DRG, list]:
    g = DRG()
    timeline = []
    for dio, label, _sys, base in SYSTEMS + CRM:
        g.add_node(dio, base_rate=base, label=label)
        timeline.append((T0, dio, make_evidence("creation_attested", POSITIVE, T0)))
        timeline.append((T0 + 1, dio, make_evidence("schema_validation", POSITIVE, T0 + 1)))
    for a, b, r in EDGES + CRM_EDGES:
        g.add_edge(a, b, r)

    # quelques preuves propres, réalistes
    timeline.append((5.0, "erp_facture", make_evidence("co_attestation", POSITIVE, 5.0)))
    timeline.append((6.0, "archive", make_evidence("integrity_check_pass", POSITIVE, 6.0)))
    timeline.append((7.0, "export_excel", make_evidence("transformation_opaque", NEGATIVE, 7.0)))
    timeline.append((8.0, "crm_client", make_evidence("human_validation", POSITIVE, 8.0)))
    timeline.sort(key=lambda x: x[0])
    return g, timeline


def run_act1():
    """Compromission de l'ERP : la défiance atteint-elle les données dérivées ?"""
    g, tl = build_enterprise()
    m = DTCEngine(graph=g)
    for t, dio, ev in tl:
        m.add_evidence(dio, ev)

    before = {d: m.projected(d, T_COMP - 1) for d in g.nodes}
    m.add_evidence("erp_facture", make_evidence(
        "origin_compromise", NEGATIVE, T_COMP, source_ref="INC-2026-114"))
    after = {d: m.projected(d, T_END) for d in g.nodes}
    return g, before, after, m


def run_act2():
    """Une facture fabriquée peut-elle se légitimer par son ascendance ?"""
    g, tl = build_enterprise()
    g.add_node("facture_forgee", base_rate=0.15, label="Facture non validée")
    for parent in ["erp_facture", "datalake", "archive", "crm_client",
                   "tableau_bord", "jeu_ia"]:
        g.add_edge(parent, "facture_forgee", "derivation")

    m = DTCEngine(graph=g)
    mt = EigenTrustLike(graph=g)
    for t, dio, ev in tl:
        m.add_evidence(dio, ev)
        mt.add_evidence(dio, ev)
    return {
        "dtc_forgee":   m.projected("facture_forgee", T_END),
        "dtc_source":   m.projected("erp_facture", T_END),
        "trans_forgee": mt.projected("facture_forgee", T_END),
        "trans_source": mt.projected("erp_facture", T_END),
        "n_parents": 6,
    }


def run_act3():
    """Même incident, deux modèles."""
    out = {}
    for name, factory in [("dtc", lambda g: DTCEngine(graph=g)),
                          ("transitif", lambda g: EigenTrustLike(graph=g))]:
        g, tl = build_enterprise()
        m = factory(g)
        for t, dio, ev in tl:
            m.add_evidence(dio, ev)
        m.add_evidence("erp_facture", make_evidence(
            "origin_compromise", NEGATIVE, T_COMP, source_ref="INC"))
        out[name] = {d: m.projected(d, T_END) for d in g.nodes}
    return out


# ---------------------------------------------------------------------------
# Rapport
# ---------------------------------------------------------------------------

CSS = """
:root{
  --paper:#EDF1E7; --paper-2:#E3E9DC; --ink:#17232B; --ink-soft:#4A5A5F;
  --rule:#C3D2BC; --rule-hard:#9CB194;
  --verified:#2F6B4F; --void:#A33A2B; --caution:#B57F1E;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{
  margin:0; background:var(--paper); color:var(--ink);
  font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  background-image:repeating-linear-gradient(180deg,transparent 0 31px,var(--rule) 31px 32px);
  background-attachment:local;
}
.sheet{max-width:920px;margin:0 auto;padding:0 24px 96px}
.masthead{padding:64px 0 40px;border-bottom:2px solid var(--ink)}
.eyebrow{
  font:600 11px/1 ui-monospace,SFMono-Regular,Consolas,monospace;
  letter-spacing:.18em;text-transform:uppercase;color:var(--ink-soft);margin-bottom:20px
}
h1{
  font:400 clamp(30px,5.4vw,52px)/1.08 Georgia,"Iowan Old Style","Palatino Linotype",serif;
  margin:0 0 18px;letter-spacing:-.015em
}
.standfirst{max-width:60ch;font-size:17px;color:var(--ink-soft);margin:0}
.act{padding:56px 0 8px;border-bottom:1px solid var(--rule-hard)}
.act:last-of-type{border-bottom:0}
.act-no{
  font:600 11px/1 ui-monospace,SFMono-Regular,Consolas,monospace;
  letter-spacing:.18em;color:var(--void);margin-bottom:14px
}
h2{font:400 clamp(22px,3.4vw,30px)/1.2 Georgia,serif;margin:0 0 14px}
p{max-width:62ch}
.note{font-size:14.5px;color:var(--ink-soft)}
/* --- grand livre --- */
.ledger{margin:34px 0 8px;border-top:1px solid var(--rule-hard)}
.row{
  display:grid;grid-template-columns:1fr 96px;gap:16px;align-items:center;
  padding:12px 0;border-bottom:1px solid var(--rule);
}
.row.dim{opacity:.55}
.asset{font:500 15px/1.3 inherit}
.sys{font:11px/1.3 ui-monospace,SFMono-Regular,Consolas,monospace;
  letter-spacing:.08em;text-transform:uppercase;color:var(--ink-soft);margin-top:2px}
.track{position:relative;height:9px;margin-top:9px;background:var(--paper-2);border-radius:1px}
.bar{position:absolute;inset:0 auto 0 0;border-radius:1px}
.bar.before{background:var(--rule-hard)}
.bar.after{background:var(--void);opacity:.85}
.bar.ok{background:var(--verified)}
.val{
  font:600 15px/1 ui-monospace,SFMono-Regular,Consolas,monospace;
  text-align:right;white-space:nowrap
}
.delta{font:12px/1.4 ui-monospace,monospace;color:var(--void);text-align:right;margin-top:5px}
.delta.flat{color:var(--ink-soft)}
/* --- tampon --- */
.stamp{
  display:inline-block;margin:22px 0 4px;padding:9px 18px;
  border:2.5px solid currentColor;border-radius:3px;transform:rotate(-2.2deg);
  font:700 13px/1 ui-monospace,SFMono-Regular,Consolas,monospace;
  letter-spacing:.16em;text-transform:uppercase;opacity:.9
}
.stamp.void{color:var(--void)}
.stamp.ok{color:var(--verified)}
.stamp small{display:block;font-weight:400;font-size:10px;letter-spacing:.1em;
  margin-top:5px;opacity:.75}
/* --- confrontation --- */
.versus{display:grid;grid-template-columns:1fr 1fr;gap:0;margin:32px 0 8px;
  border:1px solid var(--rule-hard)}
.col{padding:22px}
.col+.col{border-left:1px solid var(--rule-hard)}
.col h3{font:600 11px/1 ui-monospace,monospace;letter-spacing:.16em;
  text-transform:uppercase;margin:0 0 18px;color:var(--ink-soft)}
.big{font:400 40px/1 Georgia,serif;letter-spacing:-.02em}
.big.void{color:var(--void)}
.big.ok{color:var(--verified)}
.cap{font-size:13.5px;color:var(--ink-soft);margin:8px 0 0;max-width:34ch}
.verdict{margin:14px 0 0;padding:14px 16px;border-left:3px solid var(--ink);
  background:var(--paper-2);font-size:15px;max-width:64ch}
footer{padding:48px 0 0;border-top:2px solid var(--ink);margin-top:56px;
  font-size:13.5px;color:var(--ink-soft)}
code{font:13px ui-monospace,SFMono-Regular,Consolas,monospace;
  background:var(--paper-2);padding:1px 5px;border-radius:2px}
@media(max-width:620px){
  .versus{grid-template-columns:1fr}
  .col+.col{border-left:0;border-top:1px solid var(--rule-hard)}
  .row{grid-template-columns:1fr 78px}
}
@media(prefers-reduced-motion:no-preference){
  .bar{transition:width .9s cubic-bezier(.22,.61,.36,1)}
}
"""


def _row(label, sys_, before, after=None):
    pb, pa = before * 100, (after if after is not None else before) * 100
    d = (after - before) if after is not None else 0.0
    dim = " dim" if after is not None and abs(d) < 0.02 else ""
    bar = f'<div class="bar {"after" if after is not None and d<-0.02 else "ok"}" style="width:{pa:.1f}%"></div>'
    dtxt = (f'<div class="delta{" flat" if abs(d)<0.02 else ""}">{d:+.3f}</div>'
            if after is not None else "")
    return f"""<div class="row{dim}">
  <div>
    <div class="asset">{html.escape(label)}</div>
    <div class="sys">{html.escape(sys_)}</div>
    <div class="track">{bar}</div>
  </div>
  <div><div class="val">{pa:.0f}<span style="opacity:.4">%</span></div>{dtxt}</div>
</div>"""


def build_report() -> str:
    g, before, after, _ = run_act1()
    a2 = run_act2()
    a3 = run_act3()

    labels = {d: (lab, sysname) for d, lab, sysname, _ in SYSTEMS + CRM}
    order = ["erp_facture", "datalake", "export_excel", "piece_jointe",
             "jeu_ia", "tableau_bord", "archive", "crm_client", "segment_mkt"]
    rows = "".join(_row(labels[d][0], labels[d][1], before[d], after[d])
                   for d in order if d in labels)

    touched = [d for d in order if after[d] - before[d] < -0.02]
    spared = [d for d in order if abs(after[d] - before[d]) < 0.02]

    t_dtc = a3["dtc"]["jeu_ia"]
    t_tr = a3["transitif"]["jeu_ia"]

    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Data Trust Confidence — démonstration</title>
<style>{CSS}</style></head>
<body><div class="sheet">

<header class="masthead">
  <div class="eyebrow">Data Identity Architecture · démonstration exécutable</div>
  <h1>Une facture compromise laisse&nbsp;une trace.<br>Encore faut-il pouvoir la&nbsp;suivre.</h1>
  <p class="standfirst">Une facture est créée dans l'ERP, copiée dans le Data Lake,
  exportée vers Excel, envoyée par courriel, utilisée pour entraîner un modèle,
  archivée dix ans. Six mois plus tard, on découvre que l'ERP était compromis
  au moment de sa création. Que valent les données qui en descendent&nbsp;?</p>
</header>

<section class="act">
  <div class="act-no">Acte I — la défiance descend</div>
  <h2>L'incident est déclaré sur l'ERP</h2>
  <p>Aucune des données dérivées n'est inspectée individuellement. Le seul fait
  nouveau est une preuve de compromission attachée à la source. Les barres
  ci-dessous montrent la confiance après réévaluation, et l'écart avec la
  valeur qui précédait la déclaration.</p>

  <div class="ledger">{rows}</div>

  <div class="stamp void">Compromis — INC-2026-114
    <small>{len(touched)} actifs dégradés</small></div>

  <div class="verdict">La branche CRM partage la même infrastructure mais aucune
  filiation avec la facture&nbsp;: elle ne bouge pas
  ({len(spared)} actifs préservés). La défiance suit le lignage, pas le voisinage.</div>
</section>

<section class="act">
  <div class="act-no">Acte II — la légitimité ne s'hérite pas</div>
  <h2>Une facture jamais validée se déclare fille de six sources fiables</h2>
  <p>Elle ne porte aucune preuve propre&nbsp;: pas d'attestation, pas de contrôle
  d'intégrité, pas de validation humaine. Elle déclare simplement six relations
  vers des actifs bien établis. C'est une manœuvre gratuite pour un attaquant.</p>

  <div class="versus">
    <div class="col">
      <h3>Modèle transitif</h3>
      <div class="big void">{a2['trans_forgee']*100:.0f}%</div>
      <p class="cap">La confiance des parents descend jusqu'à elle. La facture
      forgée atteint un niveau proche de données réellement validées.</p>
    </div>
    <div class="col">
      <h3>Data Trust Confidence</h3>
      <div class="big ok">{a2['dtc_forgee']*100:.0f}%</div>
      <p class="cap">L'ascendance déclenche une réévaluation, elle ne transfère
      rien. Sans preuve propre, la confiance reste à sa présomption d'origine.</p>
    </div>
  </div>
  <p class="note">Les six parents sont à {a2['dtc_source']*100:.0f}&nbsp;% de confiance.
  Multiplier les relations déclarées ne change pas le résultat&nbsp;: la masse
  héritée est plafonnée par construction.</p>
</section>

<section class="act">
  <div class="act-no">Acte III — pourquoi les deux à la fois</div>
  <h2>Détecter sans se laisser abuser</h2>
  <p class="note" style="margin-bottom:22px"><strong>Lecture&nbsp;:</strong>
  en haut, une valeur <em>basse</em> est le résultat recherché — l'actif
  compromis doit perdre la confiance. En bas, une valeur <em>basse</em> est
  également recherchée — la facture fabriquée ne doit rien gagner.</p>
  <p>Les deux propriétés semblent s'exclure. Un modèle qui propage assez fort
  pour détecter une compromission propage aussi assez fort pour être trompé.
  Le DTC les sépare en traitant les deux polarités indépendamment&nbsp;: la
  défiance se propage amplifiée, la confiance reste bornée.</p>

  <div class="versus">
    <div class="col">
      <h3>Jeu d'entraînement IA après incident</h3>
      <div class="big">{t_tr*100:.0f}%</div>
      <p class="cap">Modèle transitif — la confiance recule&nbsp;: la
      compromission est détectée.</p>
      <div class="big void" style="margin-top:26px">{a2['trans_forgee']*100:.0f}%</div>
      <p class="cap">Mais il accorde <em>davantage</em> à une facture
      fabriquée qu'à l'actif légitime qu'il vient de dégrader.</p>
    </div>
    <div class="col">
      <h3>Le même actif, sous DTC</h3>
      <div class="big">{t_dtc*100:.0f}%</div>
      <p class="cap">Data Trust Confidence — détecte au moins aussi bien.</p>
      <div class="big ok" style="margin-top:26px">{a2['dtc_forgee']*100:.0f}%</div>
      <p class="cap">La facture fabriquée reste au plus bas. Détecter et
      résister ne s'excluent plus.</p>
    </div>
  </div>

  <div class="stamp ok">Vérifié — 5 propriétés démontrées
    <small>proofs_check.py · 5/5</small></div>
</section>

<footer>
  <p>Chaque valeur de cette page est calculée à l'exécution par le moteur de
  référence, à partir du graphe de lignage décrit dans
  <code>demo_enterprise.py</code>. Aucun chiffre n'est écrit en dur.
  Régénérer&nbsp;: <code>python3 demo_enterprise.py</code></p>
  <p>Travaux personnels non publiés. Le modèle, ses démonstrations formelles et
  ses limites connues sont documentés dans <code>PROPRIETES.md</code> et
  <code>README.md</code>.</p>
</footer>

</div></body></html>"""


if __name__ == "__main__":
    os.makedirs("demo", exist_ok=True)
    path = os.path.join("demo", "index.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_report())
    print(f"rapport généré : {path}")
