'use strict';
/* Kandof_Bl — Plateforme VAD — administration (§4) : membres, AG, finances, sandbox, anomalies, audit */

window.ADMIN_NAV=[
  ['/admin','Tableau de bord','tableau'],['/admin/membres','Membres','membres'],['/admin/ag','Paramètres AG','ag'],
  ['/admin/finances','Finances','finances'],['/admin/grandlivre','Grand livre','audit'],
  ['/admin/paiements','Sandbox paiements','sandbox'],['/admin/retraits','Sandbox retraits','sandbox'],
  ['/admin/prelevement','Prélèvement du 25','prelevement'],['/admin/rapprochement','Rapprochement','finances'],
  ['/admin/anomalies','Anomalies','anomalies'],['/admin/sms','SMS','sms'],['/admin/audit','Audit','audit'],
  ['/admin/systeme','Paramètres système','reglages'],['/admin/exports','Exports','exports'],
];

const PRESTA={airtel:'Airtel Money', orange:'Orange Money', mpesa:'M-Pesa'};

/* ---------------- Tableau de bord ---------------- */
async function admTableau(el){
  const d=await api('/api/admin/overview');
  el.innerHTML='<h1>Tableau de bord VAD</h1>'+
   '<div class="petit" style="margin-bottom:12px">Période courante : <b>'+fperiode(d.periode_courante)+'</b> — paramètres AG v'+d.params.version+
   ' : '+usd(d.params.montant_cents)+' / AIP '+pct(d.params.taux_aip_bp)+' ('+esc(d.params.decision)+')</div>'+
   '<div class="grille">'+
   '<div class="kpi vert"><div class="val">'+d.membres.actifs+'/'+d.membres.total+'</div><div class="lbl">Membres actifs</div></div>'+
   '<div class="kpi vert"><div class="val">'+d.cotisations_mois.nb+'</div><div class="lbl">Cotisations du mois — '+usd(d.cotisations_mois.total_cents)+'</div></div>'+
   '<div class="kpi bleu"><div class="val">'+usd(d.fonds.fonds_vad)+'</div><div class="lbl">Fonds nets VAD</div></div>'+
   '<div class="kpi or"><div class="val">'+usd(d.fonds.aip_attente_total)+'</div><div class="lbl">AIP en attente (dette membres)</div></div>'+
   '<div class="kpi"><div class="val">'+usd(d.fonds.dispo_membres_total)+'</div><div class="lbl">Disponibles membres (dette)</div></div>'+
   '<div class="kpi '+(d.anomalies_ouvertes?'rouge':'vert')+'"><div class="val">'+d.anomalies_ouvertes+'</div><div class="lbl">Anomalies ouvertes</div></div>'+
   '<div class="kpi '+(d.fonds.equilibre?'vert':'rouge')+'"><div class="val">'+(d.fonds.equilibre?'Équilibré':'ÉCART')+'</div><div class="lbl">Grand livre (débits = crédits)</div></div>'+
   '<div class="kpi bleu"><div class="val">'+d.sms_aujourdhui+'</div><div class="lbl">SMS aujourd\u2019hui (simulés)</div></div>'+
   '</div>'+
   '<div class="carte"><h2>'+ico('prelevement')+' Prélèvement du 25 — prochain : '+esc(d.prochain_25)+'</h2>'+
   (d.dernier_prelevement? '<div class="petit">Dernière exécution : '+horo(d.dernier_prelevement.execute_le)+' — '+esc(d.dernier_prelevement.resume).slice(0,220)+'…</div><a href="#/admin/prelevement">Voir les exécutions</a>'
     : '<div class="petit">Aucune exécution enregistrée. <a href="#/admin/prelevement">Exécuter (simulation)</a></div>')+'</div>'+
   '<div class="carte"><h2>Accès directs</h2><div class="actions">'+
   [['#/admin/membres','Gestion des membres'],['#/admin/paiements','Sandbox paiements'],['#/admin/retraits','Sandbox retraits'],
    ['#','Rapprochement'],['#/admin/anomalies','File d\u2019anomalies'],['#/admin/exports','Exports']]
   .map(x=>'<a class="btn ghost sm" href="'+(x[0]==='#'?'#/admin/rapprochement':x[0])+'">'+x[1]+'</a>').join('')+'</div></div>';
}

/* ---------------- Membres ---------------- */
async function admMembres(el){
  const input0=document.getElementById('rech-membre');
  const focus0=!!(input0&&document.activeElement===input0);
  const d=await api('/api/admin/membres?q='+encodeURIComponent(window._recherche||''));
  el.innerHTML='<h1>Gestion des membres</h1>'+
   '<div class="actions-barre"><input id="rech-membre" placeholder="Rechercher (matricule, nom, téléphone…)" value="'+esc(window._recherche||'')+'" style="flex:1;min-width:200px;border:1px solid var(--ligne);border-radius:11px;padding:9px 12px">'+
   '<button class="btn" data-act="nouveau-membre">Nouveau membre</button></div>'+
   '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Matricule</th><th>Nom</th><th>Parrain</th><th>Régularité</th><th>Disponible</th><th>AIP attente</th><th>Statut</th><th></th></tr></thead><tbody>'+
   d.membres.map(m=>'<tr><td><b>'+esc(m.matricule)+'</b> <span class="chip neutre">'+esc(m.role)+'</span></td>'+
     '<td>'+esc(m.prenom+' '+m.nom)+'<div class="mini">'+esc(m.telephone)+'</div></td>'+
     '<td>'+(m.parrain? esc(m.parrain.prenom+' '+m.parrain.nom)+' <span class="mini">'+esc(m.parrain.matricule)+'</span>' : '<span class="chip attente">sans parrain</span>')+'</td>'+
     '<td>'+chip('aj', m.a_jour?'oui':'non')+'</td>'+
     '<td class="num">'+usd(m.disponible)+'</td><td class="num">'+usd(m.aip_attente)+'</td>'+
     '<td>'+chip('mem', m.statut)+'</td>'+
     '<td><button class="btn sm ghost" data-act="detail-membre" data-id="'+m.id+'">Détail</button></td></tr>').join('')+
   '</tbody></table></div>'+
   '<div class="petit" style="margin-top:8px">Adhésion sans parrain et changement de parrain : décisions VAD (§3, décision ouverte n°3) — autorisés ici sous audit.</div>';

  const input=document.getElementById('rech-membre');
  input.addEventListener('input', ()=>{ window._recherche=input.value; clearTimeout(window._rechT); window._rechT=setTimeout(()=>admMembres(el), 350); }, {once:false});
  if(focus0){ input.focus(); input.setSelectionRange(input.value.length, input.value.length); }
}
async function detailMembre(id){
  const d=await api('/api/admin/membres/'+id);
  dlgOuvrir('<h2>'+esc(d.membre.prenom+' '+d.membre.nom)+' ('+esc(d.membre.matricule)+')</h2>'+
   '<div class="grille"><div class="kpi vert"><div class="val">'+usd(d.portefeuille.disponible)+'</div><div class="lbl">Disponible</div></div>'+
   '<div class="kpi bleu"><div class="val">'+usd(d.portefeuille.reserve)+'</div><div class="lbl">Réservé</div></div>'+
   '<div class="kpi or"><div class="val">'+usd(d.portefeuille.aip_attente)+'</div><div class="lbl">AIP attente</div></div></div>'+
   '<h3>Affiliations</h3>'+d.affiliations.map(a=>'<div class="petit">Parrain : '+esc(a.parrain_prenom+' '+a.parrain_nom)+' ('+esc(a.parrain_matricule)+') — depuis '+horo(a.debut)+(a.fin?' → '+horo(a.fin):' (actuel)')+' ['+esc(a.source)+']</div>').join('')||'<div class="petit">Sans parrain (décision ouverte n°3).</div>'+
   '<h3>Cotisations</h3><div class="tbl-wrap"><table class="tbl" style="min-width:420px"><thead><tr><th>Période</th><th>Montant</th><th>Source</th><th>Statut</th><th></th></tr></thead><tbody>'+
   d.cotisations.map(c=>'<tr><td>'+fperiode(c.periode)+'</td><td class="num">'+usd(c.montant_cents)+'</td><td>'+c.source+'</td><td>'+chip('cot',c.statut)+'</td>'+
     '<td>'+(c.statut==='reglee'? '<button class="btn sm dgr" data-act="annuler-cotisation" data-id="'+c.id+'">Annuler (contrepassation)</button>':'')+'</td></tr>').join('')+
   '</tbody></table></div>'+
   '<h3>Droits AIP (en tant que parrain)</h3>'+(d.droits_aip.map(x=>'<div class="rang"><div class="principal">'+fperiode(x.periode)+'</div><div class="fin">'+usd(x.montant_cents)+' '+chip('dro',x.statut)+'</div></div>').join('')||'<div class="petit">Aucun.</div>')+
   '<h3>Actions</h3><div class="actions">'+
   '<button class="btn '+(d.membre.statut==='actif'?'dgr':'')+' sm" data-act="basculer-statut" data-id="'+d.membre.id+'" data-statut="'+(d.membre.statut==='actif'?'suspendu':'actif')+'">'+(d.membre.statut==='actif'?'Suspendre':'Réactiver')+'</button>'+
   '<button class="btn ghost sm" data-act="changer-parrain" data-id="'+d.membre.id+'">Changer le parrain</button>'+
   '</div><p class="mini">Consentements : '+d.consentements.length+' version(s) — retraits : '+d.retraits.length+' — paiements : '+d.paiements.length+'</p>'+
   '<div class="actions"><button class="btn ghost sm" data-act="fermer-dlg">Fermer</button></div>');
}

/* ---------------- Paramètres AG ---------------- */
async function admAG(el){
  const d=await api('/api/admin/parametres-ag');
  el.innerHTML='<h1>Décisions d\u2019assemblée générale (R05)</h1>'+
   '<div class="alerte info">Une nouvelle décision <b>crée une version</b> avec date d\u2019effet — l\u2019historique n\u2019est jamais écrasé. Les AIP historiques conservent le taux appliqué à leur cotisation (T11).</div>'+
   '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Version</th><th>Montant</th><th>Taux AIP</th><th>Date d\u2019effet</th><th>Décision</th><th>État</th></tr></thead><tbody>'+
   d.versions.map(v=>'<tr><td><b>v'+v.version+'</b></td><td class="num">'+usd(v.montant_cents)+'</td><td class="num">'+pct(v.taux_aip_bp)+'</td><td>'+esc(v.date_effet)+'</td>'+
     '<td>'+esc(v.decision)+(v.note? '<div class="mini">'+esc(v.note)+'</div>':'')+'</td><td>'+
     (v.version===d.actuelle_version? '<span class="chip ok">Actuelle</span>' : (v.date_effet>d.date_du_jour? '<span class="chip info">À venir</span>':'<span class="chip neutre">Historique</span>'))+'</td></tr>').join('')+
   '</tbody></table></div>'+
   '<div class="carte" style="margin-top:12px"><h2>Enregistrer une nouvelle décision</h2><form data-form="decision-ag">'+
   '<div class="grille"><div class="champ"><label>Montant cotisation (USD)</label><input name="montant" required placeholder="10.00"></div>'+
   '<div class="champ"><label>Taux AIP (%)</label><input name="taux" required placeholder="10"></div>'+
   '<div class="champ"><label>Date d\u2019effet</label><input name="date_effet" type="date" required min="'+esc(d.date_du_jour)+'"></div>'+
   '<div class="champ"><label>Référence décision</label><input name="decision" required placeholder="AG annuelle — 2026"></div></div>'+
   '<div class="champ"><label>Note / justificatif</label><textarea name="note" rows="2"></textarea></div>'+
   '<button class="btn">Enregistrer la version</button></form></div>';
}

/* ---------------- Finances ---------------- */
async function admFinances(el){
  const d=await api('/api/admin/finances');
  el.innerHTML='<h1>Finances — soldes et comptabilité (§6)</h1>'+
   '<div class="grille">'+
   '<div class="kpi bleu"><div class="val">'+usd(d.fonds_vad)+'</div><div class="lbl">Fonds nets VAD</div></div>'+
   '<div class="kpi"><div class="val">'+usd(d.dispo_membres_total)+'</div><div class="lbl">Disponibles membres (dette)</div></div>'+
   '<div class="kpi"><div class="val">'+usd(d.reserve_total)+'</div><div class="lbl">Réserves pour opérations</div></div>'+
   '<div class="kpi or"><div class="val">'+usd(d.aip_attente_total)+'</div><div class="lbl">AIP en attente (dette)</div></div>'+
   '<div class="kpi or"><div class="val">'+usd(d.aip_sans_parrain)+'</div><div class="lbl">AIP sans parrain (compte d\u2019attente)</div></div>'+
   '<div class="kpi or"><div class="val">'+usd(d.attente_paiements)+'</div><div class="lbl">Paiements à traiter (compte d\u2019attente)</div></div>'+
   '</div>'+
   '<div class="carte"><h2>Trésorerie par prestataire</h2>'+Object.entries(d.tresorerie).map(([p,v])=>
     '<div class="rang"><div class="principal">'+PRESTA[p]+'</div><div class="fin"><b>'+usd(v)+'</b></div></div>').join('')+
   '<div class="alerte info" style="margin-top:10px">Le solde brut chez un prestataire <b>n\u2019est pas</b> un fonds net VAD : il comprend les dettes membres (disponibles, réserves, AIP en attente) et les comptes d\u2019attente.</div></div>'+
   '<div class="carte"><h2>Contrôle du grand livre</h2>'+
   '<div class="rang"><div class="principal">Total débits</div><div class="fin"><b>'+usd(d.totaux.debits)+'</b></div></div>'+
   '<div class="rang"><div class="principal">Total crédits</div><div class="fin"><b>'+usd(d.totaux.credits)+'</b></div></div>'+
   '<div class="rang"><div class="principal">Écritures</div><div class="fin">'+d.totaux.ecritures+' ('+d.totaux.lignes+' lignes)</div></div>'+
   '<div class="rang"><div class="principal">Plus petit disponible membre</div><div class="fin"><b>'+(d.min_dispo_membre<0? '<span class="chip danger">'+usd(d.min_dispo_membre)+'</span>' : '<span class="chip ok">'+usd(d.min_dispo_membre)+'</span>')+'</b> — jamais négatif (T12)</div></div>'+
   (d.equilibre? '<div class="alerte ok" style="margin-top:8px">Chaque écriture est équilibrée (débits = crédits).</div>' : '<div class="alerte danger">Écart détecté dans le grand livre !</div>')+
   '</div><a class="btn ghost sm" href="#/admin/grandlivre">Ouvrir le grand livre</a>';
}

/* ---------------- Grand livre ---------------- */
async function admGrandLivre(el, chemin){
  const qs=parseHash().qs;
  const page=Number(qs.get('page')||1);
  const ref=qs.get('ref_type')||'';
  const d=await api('/api/admin/grand-livre?page='+page+(ref? '&ref_type='+ref:''), undefined);
  const refs=['','cotisation','depot','paiement_en_suspense','aip_deblocage','retrait_reservation','retrait_confirmation','retrait_restitution','annulation_cotisation','remboursement','conversion_depot'];
  el.innerHTML='<h1>Grand livre en partie double</h1>'+
   '<div class="liste-filtre">'+refs.map(r=>'<button data-act="filtre-livre" data-ref="'+r+'" class="'+(ref===r?'actif':'')+'">'+(r||'tous')+'</button>').join('')+'</div>'+
   '<div class="petit" style="margin-bottom:10px">Total : '+usd(d.totaux.debits)+' débits = '+usd(d.totaux.credits)+' crédits — '+(d.equilibre_globale?'<span class="chip ok">équilibre global vérifié</span>':'<span class="chip danger">ÉCART</span>')+'</div>'+
   d.entrees.map(e=>'<div class="carte" style="padding:10px 14px"><details><summary>#'+e.id+' <span class="chip neutre">'+esc(e.ref_type)+'</span> '+horo(e.cree_le)+
     (e.annule_id? ' <span class="chip danger">contrepassation de #'+e.annule_id+'</span>':'')+
     ' <span style="font-weight:400">'+esc(e.memo||'')+'</span></summary>'+
     '<div class="tbl-wrap" style="margin-top:8px"><table class="tbl" style="min-width:420px"><thead><tr><th>Compte</th><th>Nature</th><th>Débit</th><th>Crédit</th></tr></thead><tbody>'+
     e.lignes.map(l=>'<tr><td>'+esc(l.libelle)+'</td><td class="mini">'+esc(l.nature)+'</td><td class="num">'+(l.debit?usd(l.debit):'')+'</td><td class="num">'+(l.credit?usd(l.credit):'')+'</td></tr>').join('')+
     '</tbody></table></div></details></div>').join('')+
   '<div class="actions-barre" style="margin-top:12px">'+
   (page>1? '<a class="btn ghost sm" href="#/admin/grandlivre?page='+(page-1)+(ref?'&ref_type='+ref:'')+'">Précédent</a>':'')+
   (page<d.pages? '<a class="btn ghost sm" href="#/admin/grandlivre?page='+(page+1)+(ref?'&ref_type='+ref:'')+'">Suivant ('+d.pages+' pages, '+d.total+' écritures)</a>':'')+
   '</div>';
}

/* ---------------- Sandbox paiements ---------------- */
async function admPaiements(el){
  const qs=parseHash().qs;
  const statut=qs.get('statut')||'';
  const d=await api('/api/admin/paiements'+(statut?'?statut='+statut:''));
  el.innerHTML='<h1>Sandbox prestataires — paiements</h1>'+
   '<div class="alerte info">Simulateur du prestataire mobile money (aucun encaissement réel). Confirmer exécute la <b>ventilation complète</b> ; « Rejouer » renvoie la même notification pour vérifier l\u2019idempotence (T07).</div>'+
   '<div class="liste-filtre">'+['','en_cours','confirme','echoue','a_rapprocher'].map(s=>'<button data-act="filtre-paiements" data-statut="'+s+'" class="'+(statut===s?'actif':'')+'">'+(s||'tous')+'</button>').join('')+'</div>'+
   '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Réf.</th><th>Membre</th><th>Objet</th><th>Prestataire</th><th>Montant</th><th>Statut</th><th>Actions</th></tr></thead><tbody>'+
   d.paiements.map(p=>'<tr><td class="mini">'+esc(p.reference)+'<br>'+horo(p.cree_le)+'</td>'+
     '<td>'+esc(p.prenom+' '+p.nom)+'<div class="mini">'+esc(p.matricule)+'</div></td>'+
     '<td>'+(p.genre==='depot'?'<span class="chip neutre">dépôt</span>':'cotisation '+fperiode(p.periode))+'</td>'+
     '<td>'+PRESTA[p.prestataire]+'</td><td class="num">'+usd(p.montant_cents)+'</td><td>'+chip('pai',p.statut)+'</td>'+
     '<td><div class="actions">'+
     (p.statut==='en_cours'||p.statut==='a_rapprocher'? '<button class="btn sm" data-act="sandbox-paiement" data-id="'+p.id+'" data-action="confirmer">Confirmer</button>'+
       (p.statut==='en_cours'? '<button class="btn sm dgr" data-act="sandbox-paiement" data-id="'+p.id+'" data-action="echouer">Échouer</button>':'')+
       '<button class="btn sm ghost" data-act="sandbox-paiement" data-id="'+p.id+'" data-action="doublon">Rejouer</button>':'—')+
     '</div></td></tr>').join('')+
   '</tbody></table></div>';
}

/* ---------------- Sandbox retraits ---------------- */
async function admRetraitsSandbox(el){
  const qs=parseHash().qs;
  const statut=qs.get('statut')||'';
  const d=await api('/api/admin/retraits'+(statut?'?statut='+statut:''));
  el.innerHTML='<h1>Sandbox prestataires — retraits</h1>'+
   '<div class="alerte info">Résolution du décaissement simulé : succès (réserve soldée), échec définitif (réserve restituée une seule fois), résultat inconnu (réserve conservée + anomalie, T09), succès tardif après échec (anomalie, T10).</div>'+
   '<div class="liste-filtre">'+['','soumis','confirme','echoue','a_rapprocher'].map(s=>'<button data-act="filtre-retraits" data-statut="'+s+'" class="'+(statut===s?'actif':'')+'">'+(s||'tous')+'</button>').join('')+'</div>'+
   '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Réf.</th><th>Membre</th><th>Montant</th><th>Destinataire</th><th>Statut</th><th>Actions</th></tr></thead><tbody>'+
   d.retraits.map(r=>'<tr><td class="mini">'+esc(r.reference_prestataire||'—')+'<br>'+horo(r.cree_le)+'</td>'+
     '<td>'+esc(r.prenom+' '+r.nom)+'<div class="mini">'+esc(r.matricule)+'</div></td>'+
     '<td class="num">'+usd(r.montant_cents)+(r.frais_cents? '<div class="mini">frais '+usd(r.frais_cents)+'</div>':'')+'</td>'+
     '<td class="mini">'+PRESTA[r.prestataire]+'<br>'+esc(r.destinataire)+'</td><td>'+chip('ret',r.statut)+'</td>'+
     '<td><div class="actions">'+
     (r.statut==='soumis'? '<button class="btn sm" data-act="sandbox-retrait" data-id="'+r.id+'" data-action="confirmer">Succès</button>'+
       '<button class="btn sm dgr" data-act="sandbox-retrait" data-id="'+r.id+'" data-action="echec">Échec définitif</button>'+
       '<button class="btn sm ghost" data-act="sandbox-retrait" data-id="'+r.id+'" data-action="inconnu">Inconnu</button>':'')+
     (r.statut==='a_rapprocher'? '<button class="btn sm" data-act="sandbox-retrait" data-id="'+r.id+'" data-action="confirmer">Confirmer (rapproché)</button>'+
       '<button class="btn sm dgr" data-act="sandbox-retrait" data-id="'+r.id+'" data-action="echec">Échec (rapproché)</button>':'')+
     (r.statut==='echoue'? '<button class="btn sm ghost" data-act="sandbox-retrait" data-id="'+r.id+'" data-action="succes_tardif">Succès tardif</button>':'')+
     (r.statut==='confirme'? '—':'')+
     '</div></td></tr>').join('')+
   '</tbody></table></div>';
}

/* ---------------- Prélèvement du 25 ---------------- */
async function admPrelevement(el){
  const d=await api('/api/admin/prelevement');
  const me=await api('/api/me');
  el.innerHTML='<h1>Prélèvement du 25 (R07)</h1>'+
   '<div class="carte"><h2>Exécution (simulation)</h2>'+
   '<div class="petit" style="margin-bottom:10px">Revérifie pour chaque membre actif : consentement actif, mois non payé, fonds suffisants. '+
   'Unicité garantie même en relance ; échec d\u2019insuffisance → SMS approuvé, sans débit partiel (T04–T06). Les comptes administratifs sont exclus (choix de démonstration).</div>'+
   '<div class="actions"><button class="btn" data-act="executer-prelevement" data-periode="'+me.periode_courante+'">Exécuter pour '+fperiode(me.periode_courante)+'</button></div></div>'+
   '<div class="carte"><h2>Exécutions enregistrées</h2>'+(d.executions.length? d.executions.map(x=>{
     let r={}; try{ r=JSON.parse(x.resume); }catch(_){}
     return '<div class="rang"><div><div class="principal">'+fperiode(x.periode)+' — '+horo(x.execute_le)+'</div>'+
     '<div class="secondaire">évalués : '+r.evalues+' · débits : '+(r.debits||[]).length+' · échecs : '+(r.echecs||[]).length+' · déjà payés : '+r.deja_payes+' · sans consentement : '+r.sans_consentement+' · SMS : '+r.sms_crees+'</div>'+
     '<details class="petit"><summary>détail</summary><pre>'+esc(JSON.stringify(r,null,2))+'</pre></details></div></div>'; }).join('') : '<div class="vide">Aucune exécution.</div>')+'</div>';
}

/* ---------------- Rapprochement ---------------- */
async function admRapprochement(el){
  const d=await api('/api/admin/rapprochements');
  el.innerHTML='<h1>Rapprochement des comptes prestataires (§4)</h1>'+
   '<div class="alerte info">Saisissez le solde du relevé du prestataire ; tout écart ouvre automatiquement une anomalie. Un paiement « en cours » sans réponse depuis 30 min peut être mis à rapprocher.</div>'+
   '<div class="carte"><h2>Soldes selon le grand livre</h2>'+Object.entries(d.soldes).map(([p,v])=>
     '<div class="rang"><div class="principal">'+PRESTA[p]+'</div><div class="fin"><b>'+usd(v)+'</b></div></div>').join('')+
   '<div class="actions" style="margin-top:10px"><button class="btn ghost sm" data-act="analyse-souffrance">Analyser les paiements en souffrance</button></div></div>'+
   '<div class="carte"><h2>Enregistrer un relevé</h2><form data-form="rapprochement">'+
   '<div class="grille"><div class="champ"><label>Prestataire</label><select name="prestataire">'+Object.keys(PRESTA).map(p=>'<option value="'+p+'">'+PRESTA[p]+'</option>').join('')+'</select></div>'+
   '<div class="champ"><label>Solde du relevé (USD)</label><input name="releve" required placeholder="0.00"></div></div>'+
   '<button class="btn">Comparer au grand livre</button></form></div>'+
   '<div class="carte"><h2>Historique des rapprochements</h2>'+(d.rapprochements.length? '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Date</th><th>Prestataire</th><th>Livre</th><th>Relevé</th><th>Écart</th><th>État</th></tr></thead><tbody>'+
     d.rapprochements.map(r=>'<tr><td class="mini">'+horo(r.cree_le)+'</td><td>'+PRESTA[r.prestataire]+'</td><td class="num">'+usd(r.solde_livre_cents)+'</td><td class="num">'+usd(r.releve_cents)+'</td>'+
     '<td class="num" style="color:'+(r.ecart_cents?'var(--danger)':'inherit')+'">'+usd(r.ecart_cents)+'</td><td>'+(r.conforme?'<span class="chip ok">Conforme</span>':'<span class="chip danger">Écart</span>')+'</td></tr>').join('')+
     '</tbody></table></div>' : '<div class="vide">Aucun rapprochement enregistré.</div>')+'</div>';
}

/* ---------------- Anomalies ---------------- */
async function admAnomalies(el){
  const qs=parseHash().qs;
  const statut=qs.get('statut')||'ouverte';
  const d=await api('/api/admin/anomalies'+(statut?'?statut='+statut:''));
  const ACTIONS={
    paiement_mois_deja_paye:['rembourser','convertir_depot'],
    aip_sans_parrain:['transferer_fonds_vad'],
  };
  el.innerHTML='<h1>File d\u2019anomalies (§4)</h1>'+
   '<div class="petit" style="margin-bottom:10px">Paiements non rapprochés, cas sans règle définie, résultats inconnus — chaque résolution est journalisée. '+
   'Les actions marquées « provisoire » attendent la décision VAD correspondante (§11).</div>'+
   '<div class="liste-filtre">'+['ouverte','resolue'].map(s=>'<button data-act="filtre-anomalies" data-statut="'+s+'" class="'+(statut===s?'actif':'')+'">'+s+'</button>').join('')+'</div>'+
   d.anomalies.map(a=>'<div class="carte" style="padding:12px 14px"><div class="rang" style="border:none"><div>'+
     '<div class="principal"><span class="chip '+(a.statut==='ouverte'?'danger':'ok')+'">'+esc(a.type)+'</span> #'+a.id+'</div>'+
     '<div class="secondaire">'+esc(a.description)+'</div>'+
     '<div class="mini">créée '+horo(a.cree_le)+(a.resolue_le? ' — résolue '+horo(a.resolue_le)+' ('+esc(a.resolution||'')+')':'')+'</div></div></div>'+
     (a.statut==='ouverte'? '<div class="actions">'+(ACTIONS[a.type]||[]).map(x=>
       '<button class="btn sm '+(x==='rembourser'?'dgr':'')+'" data-act="action-anomalie" data-id="'+a.id+'" data-action="'+x+'">'+
       ({rembourser:'Rembourser le prestataire',convertir_depot:'Convertir en dépôt',transferer_fonds_vad:'Transférer aux fonds VAD (provisoire)'})[x]+'</button>').join('')+
       '<button class="btn sm ghost" data-act="resoudre-anomalie" data-id="'+a.id+'">Résoudre (note manuelle)</button></div>':'')+
     '</div>').join('')||'<div class="vide">Aucune anomalie '+esc(statut)+'.</div>';
}

/* ---------------- SMS ---------------- */
async function admSms(el){
  const d=await api('/api/admin/sms');
  const lignes=d.sms.map(s=>'<tr><td class="mini">'+horo(s.cree_le)+'</td><td>'+esc(s.prenom+' '+s.nom)+'<div class="mini">'+esc(s.matricule)+'</div></td>'+
     '<td style="max-width:420px">'+esc(s.message)+'</td><td>'+chip('sms',s.statut)+'</td></tr>').join('');
  el.innerHTML='<h1>Notifications SMS (§9)</h1>'+
   '<div class="alerte info">Envoi <b>simulé</b> — aucun SMS réel. Anti-doublon par clé (membre, type, période) ; l\u2019échec de livraison ne sera jamais confondu avec un échec de paiement. Modèle approuvé : insuffisance du solde au prélèvement du 25.</div>'+
   '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Date</th><th>Membre</th><th>Message</th><th>Statut</th></tr></thead><tbody>'+
   lignes+'</tbody></table></div>'+(d.sms.length?'':'<div class="vide">Aucun SMS.</div>');
}

/* ---------------- Audit ---------------- */
async function admAudit(el){
  const qs=parseHash().qs;
  const q=qs.get('q')||'';
  const d=await api('/api/admin/audit?q='+encodeURIComponent(q));
  el.innerHTML='<h1>Journal d\u2019audit (§8)</h1>'+
   '<div class="actions-barre"><input id="rech-audit" placeholder="Filtrer par action, objet…" value="'+esc(q)+'" style="flex:1;min-width:200px;border:1px solid var(--ligne);border-radius:11px;padding:9px 12px"></div>'+
   '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Date</th><th>Acteur</th><th>Action</th><th>Objet</th><th>Détails</th></tr></thead><tbody>'+
   d.journal.map(a=>'<tr><td class="mini">'+horo(a.cree_le)+'</td><td>'+esc(a.matricule||'système')+'</td>'+
     '<td><span class="chip neutre">'+esc(a.action)+'</span></td><td class="mini">'+esc(a.objet_type||'')+' '+(a.objet_id||'')+'</td>'+
     '<td class="mini" style="max-width:340px;word-break:break-all">'+esc(a.details||'')+'</td></tr>').join('')+
   '</tbody></table></div>';
  const input=document.getElementById('rech-audit');
  input.addEventListener('input', ()=>{ clearTimeout(window._audT); window._audT=setTimeout(()=>{ location.hash='#/admin/audit?q='+encodeURIComponent(input.value); admAudit(el); }, 400); });
}

/* ---------------- Paramètres système ---------------- */
async function admSysteme(el){
  const d=await api('/api/admin/parametres-systeme');
  const LIB={
    regle_a_jour:'Définition de « à jour » (R04 — décision ouverte n°2 : mois_courant = toutes les périodes dues jusqu\u2019au mois en cours réglées)',
    depot_autorise:'Dépôts autonomes autorisés (§5 — à approuver)',
    depot_min_cents:'Dépôt minimum (cents)', depot_max_cents:'Dépôt maximum (cents)',
    retrait_min_cents:'Retrait minimum (cents)', retrait_max_cents:'Retrait maximum (cents)',
    retrait_plafond_jour_cents:'Plafond journalier de retraits (cents)',
    retrait_frais_bp:'Frais de retrait (points de base)',
    invitation_validite_jours:'Validité des invitations (jours)',
    mode_demo:'Mode démonstration (sandbox accessible côté membre)',
    mfa_demo_assistance:'Affichage des codes MFA démo (JAMAIS en production)',
  };
  el.innerHTML='<h1>Paramètres système — valeurs provisoires (§11)</h1>'+
   '<div class="alerte warn">Ces valeurs remplacent temporairement des décisions ouvertes de VAD. Chaque changement est horodaté et journalisé. Ne jamais laisser ces valeurs en production sans validation.</div>'+
   '<div class="carte"><form data-form="param-sys">'+
   d.params.map(p=>'<div class="champ"><label>'+esc(LIB[p.cle]||p.cle)+' <code>'+esc(p.cle)+'</code></label>'+
     (p.definition.type==='enum'? '<select name="'+esc(p.cle)+'">'+p.definition.valeurs.map(v=>'<option '+(p.valeur===v?'selected':'')+'>'+v+'</option>').join('')+'</select>'
       : '<input name="'+esc(p.cle)+'" value="'+esc(p.valeur)+'" inputmode="numeric">')+'</div>').join('')+
   '<button class="btn">Enregistrer ce paramètre</button><div class="mini">Un seul paramètre à la fois (celui sélectionné/saisi dans le formulaire entier est envoyé par le bouton actif ci-dessous).</div></form>'+
   '<div class="sep"></div><div class="actions">'+d.params.map(p=>'<button class="btn sm ghost" data-act="set-param" data-cle="'+esc(p.cle)+'">Appliquer « '+esc(p.cle)+' »</button>').join('')+'</div></div>';
}

/* ---------------- Exports ---------------- */
async function admExports(el){
  el.innerHTML='<h1>Exports et rapports (§4)</h1>'+
   '<div class="carte"><div class="actions">'+
   '<a class="btn" href="/api/admin/export/cotisations.csv">Cotisations (CSV)</a>'+
   '<a class="btn ghost" href="/api/admin/export/grand-livre.csv">Grand livre (CSV)</a>'+
   '<a class="btn ghost" href="/api/admin/export/rapprochement.csv">Rapprochement (CSV)</a>'+
   '</div><p class="petit" style="margin-top:10px">Les exports portent la mention « démonstration ». Dans l\u2019aperçu intégré, ouvrez le lien puis enregistrez le fichier.</p></div>';
}

/* ---------------- Registre des vues admin ---------------- */
window.ADMIN_VUES={
  '':admTableau, '/membres':admMembres, '/ag':admAG, '/finances':admFinances, '/grandlivre':admGrandLivre,
  '/paiements':admPaiements, '/retraits':admRetraitsSandbox, '/prelevement':admPrelevement,
  '/rapprochement':admRapprochement, '/anomalies':admAnomalies, '/sms':admSms, '/audit':admAudit,
  '/systeme':admSysteme, '/exports':admExports,
};

/* ---------------- Actions admin ---------------- */
Object.assign(ACT||{}, {
  'detail-membre': el=>detailMembre(Number(el.dataset.id)),
  'nouveau-membre': ()=>dlgOuvrir('<h2>Nouveau membre (création admin)</h2>'+
    '<form data-form="creer-membre">'+
    '<div class="grille"><div class="champ"><label>Prénom</label><input name="prenom" required></div><div class="champ"><label>Nom</label><input name="nom" required></div></div>'+
    '<div class="champ"><label>Téléphone</label><input name="telephone" required placeholder="+243…"></div>'+
    '<div class="champ"><label>Mot de passe initial (8 min.)</label><input name="mot_de_passe" required minlength="8"></div>'+
    '<div class="champ"><label>Parrain (optionnel — sans parrain : décision ouverte n°3)</label><input name="parrain_id" placeholder="id du membre, ex. 10"></div>'+
    '<div class="actions"><button class="btn">Créer</button><button type="button" class="btn ghost" data-act="fermer-dlg">Annuler</button></div></form>'),
  'creer-membre-valide': null,
  'basculer-statut': async el=>{ try{ await api('/api/admin/membres/'+el.dataset.id+'/statut', {statut:el.dataset.statut});
      toast('Statut mis à jour (journalisé).','ok'); dlgFermer(); routeur(); }catch(e){ toast(e.message,'err'); } },
  'changer-parrain': async el=>{
    const id=Number(el.dataset.id);
    try{ const d=await api('/api/admin/membres'); const candidats=d.membres.filter(m=>m.role==='membre'&&m.id!==id&&m.statut==='actif');
      dlgOuvrir('<h2>Changer le parrain (historique conservé)</h2><form data-form="changer-parrain" data-id="'+id+'">'+
      '<div class="champ"><label>Nouveau parrain</label><select name="parrain_id">'+candidats.map(m=>'<option value="'+m.id+'">'+esc(m.matricule+' — '+m.prenom+' '+m.nom)+'</option>').join('')+'</select></div>'+
      '<div class="mini" style="margin-bottom:8px">Auto-parrainage et cycles interdits ; les AIP déjà créées restent liées à leur cotisation d\u2019origine.</div>'+
      '<div class="actions"><button class="btn">Enregistrer</button><button type="button" class="btn ghost" data-act="fermer-dlg">Annuler</button></div></form>');
    }catch(e){ toast(e.message,'err'); }
  },
  'annuler-cotisation': el=>{
    const id=Number(el.dataset.id);
    const motif=prompt('Motif de la contrepassation (traçable, l\u2019original n\u2019est jamais effacé) :','Correction');
    if(motif===null) return;
    api('/api/admin/cotisations/'+id+'/annuler', {motif}).then(()=>{ toast('Contrepassation enregistrée (T14).','ok'); dlgFermer(); routeur(); })
      .catch(e=>toast(e.message,'err'));
  },
  'sandbox-paiement': async el=>{ try{ const r=await api('/api/sandbox/paiements/'+el.dataset.id, {action:el.dataset.action});
      if(r.deja_traite) toast('Rejeu : déjà traité — aucun effet (T07).','ok');
      else if(r.cotisation) toast('Confirmé : ventilation VAD + AIP écrite.','ok');
      else if(r.suspense) toast('Confirmé mais mois déjà réglé → compte d\u2019attente + anomalie.','err');
      else if(r.depot) toast('Dépôt confirmé.','ok');
      else toast('Résultat : '+JSON.stringify(r).slice(0,120));
      routeur(); }catch(e){ toast(e.message,'err'); } },
  'sandbox-retrait': async el=>{ try{ const r=await api('/api/sandbox/retraits/'+el.dataset.id, {action:el.dataset.action});
      if(r.statut==='confirme') toast('Décaissement confirmé — réserve soldée.','ok');
      else if(r.statut==='echoue') toast('Échec définitif — réserve restituée.','ok');
      else if(r.statut==='a_rapprocher') toast('Résultat inconnu — réserve conservée, anomalie ouverte (T09).','err');
      else if(r.anomalie) toast('Succès tardif signalé → anomalie ouverte (T10).','err');
      routeur(); }catch(e){ toast(e.message,'err'); } },
  'executer-prelevement': async el=>{ try{ const r=await api('/api/admin/prelevement', {periode:el.dataset.periode});
      toast('Prélèvement exécuté : '+(r.debits||[]).length+' débit(s), '+(r.echecs||[]).length+' échec(s), '+r.sms_crees+' SMS.','ok'); routeur(); }catch(e){ toast(e.message,'err'); } },
  'action-anomalie': async el=>{ try{ const r=await api('/api/admin/anomalies/'+el.dataset.id+'/action', {action:el.dataset.action});
      toast('Résolu : '+r.action+' ('+(r.resultat||'')+').','ok'); routeur(); }catch(e){ toast(e.message,'err'); } },
  'resoudre-anomalie': async el=>{ const note=prompt('Note de résolution (journalisée) :','Vérifié et traité.');
    if(note===null) return;
    try{ await api('/api/admin/anomalies/'+el.dataset.id+'/resoudre', {note}); toast('Anomalie résolue.','ok'); routeur(); }catch(e){ toast(e.message,'err'); } },
  'filtre-paiements': el=>{ location.hash='#/admin/paiements'+(el.dataset.statut?'?statut='+el.dataset.statut:''); },
  'filtre-retraits': el=>{ location.hash='#/admin/retraits'+(el.dataset.statut?'?statut='+el.dataset.statut:''); },
  'filtre-anomalies': el=>{ location.hash='#/admin/anomalies?statut='+el.dataset.statut; },
  'filtre-livre': el=>{ location.hash='#/admin/grandlivre'+(el.dataset.ref?'?ref_type='+el.dataset.ref:''); },
  'set-param': async el=>{
    const cle=el.dataset.cle;
    const champ=document.querySelector('form[data-form="param-sys"] [name="'+cle+'"]');
    if(!champ){ toast('Champ introuvable.','err'); return; }
    try{ await api('/api/admin/parametres-systeme', {cle, valeur:champ.value}); toast('Paramètre « '+cle+' » enregistré (journalisé).','ok'); routeur(); }
    catch(e){ toast(e.message,'err'); }
  },
  'analyse-souffrance': async ()=>{ try{ const r=await api('/api/admin/paiements/souffrance', {});
      toast(r.mises_a_rapprocher+' paiement(s) mis à rapprocher.','ok'); routeur(); }catch(e){ toast(e.message,'err'); } },
});

const FORMS_ADMIN={
  'creer-membre': async fd=>{
    try{ const r=await api('/api/admin/membres', {nom:fd.get('nom'), prenom:fd.get('prenom'), telephone:fd.get('telephone'),
        mot_de_passe:fd.get('mot_de_passe'), parrain_id: fd.get('parrain_id')? Number(fd.get('parrain_id')):null, role:'membre'});
      toast('Membre '+r.membre.matricule+' créé'+(fd.get('parrain_id')?' avec parrain':' sans parrain (décision ouverte n°3).'),'ok');
      dlgFermer(); routeur();
    }catch(e){ toast(e.message,'err'); }
  },
  'changer-parrain': async fd=>{
    const f=document.querySelector('form[data-form="changer-parrain"]');
    try{ await api('/api/admin/membres/'+f.dataset.id+'/parrain', {parrain_id:Number(fd.get('parrain_id'))});
      toast('Parrain changé — historique conservé.','ok'); dlgFermer(); routeur();
    }catch(e){ toast(e.message,'err'); }
  },
  'decision-ag': async fd=>{
    try{
      const r=await api('/api/admin/parametres-ag', {montant_cents: Math.round(parseFloat(fd.get('montant').replace(',','.'))*100),
        taux_aip_bp: Math.round(parseFloat(fd.get('taux').replace(',','.'))*100), date_effet: fd.get('date_effet'),
        decision: fd.get('decision'), note: fd.get('note')});
      toast('Décision AG enregistrée : version v'+r.version.version+' à effet du '+r.version.date_effet+'.','ok');
      routeur();
    }catch(e){ toast(e.message,'err'); }
  },
  'rapprochement': async fd=>{
    try{
      const r=await api('/api/admin/rapprochement', {prestataire:fd.get('prestataire'), releve_cents: Math.round(parseFloat(fd.get('releve').replace(',','.'))*100)});
      toast(r.conforme? 'Rapprochement conforme (écart nul).':'Écart détecté : '+usd(r.ecart_cents)+' — anomalie ouverte.', r.conforme?'ok':'err');
      routeur();
    }catch(e){ toast(e.message,'err'); }
  },
  'param-sys': ()=>toast('Utilisez les boutons « Appliquer » à côté de chaque paramètre.'),
};
document.addEventListener('submit', e=>{
  const f=e.target.closest('form[data-form]');
  if(!f) return;
  const nom=f.dataset.form;
  if(FORMS_ADMIN[nom]){ e.preventDefault(); FORMS_ADMIN[nom](new FormData(f), f); }
});
