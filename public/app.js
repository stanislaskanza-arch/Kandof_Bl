'use strict';
/* Kandof_Bl — Plateforme VAD — application monopage (membre + coquille commune) */

const S = { token: localStorage.getItem('vad_token') || null, me: null, minuteur: null };

/* ---------------- Utilitaires ---------------- */
function esc(s){ return String(s==null?'':s).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function usd(c){ const v=(Number(c)||0)/100; return v.toLocaleString('fr-FR',{minimumFractionDigits:2,maximumFractionDigits:2})+' USD'; }
function horo(iso){ if(!iso) return '—'; const d=new Date(iso); return d.toLocaleDateString('fr-FR',{day:'2-digit',month:'2-digit',year:'numeric',timeZone:'Africa/Lagos'})+' à '+d.toLocaleTimeString('fr-FR',{hour:'2-digit',minute:'2-digit',timeZone:'Africa/Lagos'}); }
function fperiode(p){ if(!p) return ''; const [a,m]=p.split('-'); return new Date(+a,+m-1,1).toLocaleDateString('fr-FR',{month:'long',year:'numeric'}); }
function pct(bp){ return (bp/100).toLocaleString('fr-FR',{maximumFractionDigits:1})+' %'; }
function ico(n){ const P={
 accueil:'<path d="M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
 cotiser:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
 prelevement:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/>',
 aip:'<path d="M12 21C7 17 3 13.5 3 9.5A4.5 4.5 0 0 1 12 7a4.5 4.5 0 0 1 9 2.5C21 13.5 17 17 12 21z"/>',
 retrait:'<path d="M12 3v12m0 0l-4-4m4 4l4-4M4 21h16"/>',
 inviter:'<circle cx="9" cy="8" r="4"/><path d="M2 21c0-4 3-6 7-6s7 2 7 6M19 8v6M16 11h6"/>',
 historique:'<path d="M3 12a9 9 0 1 0 3-6.7L3 8m0-5v5h5"/><path d="M12 7v5l3 2"/>',
 profil:'<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>',
 tableau:'<rect x="3" y="3" width="8" height="8" rx="1"/><rect x="13" y="3" width="8" height="5" rx="1"/><rect x="13" y="10" width="8" height="11" rx="1"/><rect x="3" y="13" width="8" height="8" rx="1"/>',
 membres:'<circle cx="8" cy="9" r="3.5"/><path d="M2 20c0-3.5 2.7-5 6-5s6 1.5 6 5"/><circle cx="17" cy="10" r="3"/><path d="M15 20c0-3 2-4.5 5-4.5"/>',
 finances:'<circle cx="12" cy="12" r="9"/><path d="M12 6v12M9 9.5c0-1.4 1.3-2 3-2s3 .6 3 2-1.3 2-3 2-3 .6-3 2 1.3 2 3 2 3-.6 3-2"/>',
 sandbox:'<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M9 9h6v6H9zM4 9h5m6 0h5M4 15h5m6 0h5M9 4v5m0 6v5m6-16v5m0 6v5"/>',
 anomalies:'<path d="M12 3l10 18H2z"/><path d="M12 10v4m0 3v.5"/>',
 sms:'<path d="M21 12a8 8 0 0 1-8 8H5l-2 2V12a8 8 0 0 1 8-8h2a8 8 0 0 1 8 8z"/>',
 audit:'<path d="M4 4h12l4 4v12H4z"/><path d="M8 10h8M8 14h8M8 18h5"/>',
 reglages:'<circle cx="12" cy="12" r="3"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10l2 2M5 19l2-2M17 7l2-2"/>',
 exports:'<path d="M12 3v10m0 0l-3-3m3 3l3-3"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
 ag:'<path d="M12 3v2m-4 0h8l-1 3H9z"/><path d="M6 21h12M8 21v-8m4 8v-8m4 8v-8M4 13h16"/>',
};
 return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(P[n]||P.accueil)+'</svg>'; }
function logo(size){ size=size||36; return '<svg class="logo" width="'+size+'" height="'+size+'" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#0b5d3b"/><circle cx="32" cy="25" r="13" fill="none" stroke="#c8922a" stroke-width="3.5"/><text x="32" y="30" font-family="Arial, sans-serif" font-size="17" font-weight="bold" fill="#fff" text-anchor="middle">K</text><path d="M18 41l14 15 14-15" fill="none" stroke="#fff" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/></svg>'; }
function chip(t,v){ const M={
 'cot.reglee':['ok','Payée'],'cot.annulee':['danger','Annulée'],
 'pai.en_cours':['attente','En cours'],'pai.confirme':['ok','Confirmé'],'pai.echoue':['danger','Échoué'],'pai.a_rapprocher':['info','À rapprocher'],
 'ret.soumis':['attente','Soumis au prestataire'],'ret.confirme':['ok','Confirmé'],'ret.echoue':['danger','Échoué'],'ret.a_rapprocher':['info','À rapprocher'],
 'dro.attente':['attente','AIP en attente'],'dro.disponible':['ok','AIP disponible'],'dro.annule':['neutre','AIP annulée'],
 'sms.envoye':['ok','Envoyé (simulé)'],'sms.en_file':['neutre','En file'],'sms.echec_livraison':['danger','Échec livraison'],
 'ano.ouverte':['danger','Ouverte'],'ano.resolue':['ok','Résolue'],
 'mem.actif':['ok','Actif'],'mem.suspendu':['danger','Suspendu'],
 'aj.oui':['ok','À jour'],'aj.non':['attente','Non à jour'],
};
 const m=M[t+'.'+v]||['neutre',v]; return '<span class="chip '+m[0]+'">'+esc(m[1])+'</span>'; }
function toast(msg,type){ const t=document.createElement('div'); t.className='toast '+(type||''); t.textContent=msg; document.getElementById('toasts').appendChild(t); setTimeout(()=>t.remove(),4200); }
function dlgOuvrir(html){ const d=document.getElementById('dlg'); d.innerHTML='<div class="contenu">'+html+'</div>'; d.showModal(); }
function dlgFermer(){ const d=document.getElementById('dlg'); if(d.open) d.close(); }
document.getElementById('dlg').addEventListener('click', e=>{ if(e.target.id==='dlg') dlgFermer(); });

/* ---------------- API ---------------- */
async function api(chemin, corps, methode){
  const opt={ method: methode||(corps?'POST':'GET'),
    headers:{'Content-Type':'application/json'},
    body: corps!==undefined? JSON.stringify(corps):undefined };
  if(S.token) opt.headers['Authorization']='Bearer '+S.token;
  let r;
  try{ r=await fetch(chemin,opt); }catch(e){ throw {status:0, data:{erreur:{code:'RESEAU',message:'Serveur injoignable.'}}}; }
  let d=null; try{ d=await r.json(); }catch(_){}
  if(r.status===401 && S.token){ deconnexionLocale(); routeur(); }
  if(!r.ok){ const e=d&&d.erreur? d.erreur : {code:'ERREUR',message:'Erreur '+r.status}; throw {status:r.status, code:e.code, message:e.message}; }
  return d;
}
function deconnexionLocale(){ S.token=null; S.me=null; localStorage.removeItem('vad_token'); }

/* ---------------- Routeur ---------------- */
function parseHash(){
  const brut=(location.hash||'#/accueil').slice(1);
  const [chemin, qs]=brut.split('?');
  return { chemin: chemin||'/accueil', qs:new URLSearchParams(qs||'') };
}
function estStaff(){ return S.me && S.me.role!=='membre'; }
const NAV_MEMBRE=[
  ['/accueil','Accueil','accueil'],['/cotiser','Cotiser','cotiser'],['/prelevement','Prélèvement','prelevement'],
  ['/aip','Mes AIP','aip'],['/retrait','Retrait','retrait'],['/inviter','Inviter','inviter'],
  ['/historique','Historique','historique'],['/profil','Profil','profil'],
];
async function routeur(){
  if(S.minuteur){ clearInterval(S.minuteur); S.minuteur=null; }
  const {chemin, qs}=parseHash();
  const app=document.getElementById('app');
  if(!S.me){
    if(chemin==='/inscription') return vueInscription(app, qs);
    return vueConnexion(app);
  }
  if(chemin.startsWith('/admin')){
    if(!estStaff()){ location.hash='#/accueil'; return; }
    const vue=(window.ADMIN_VUES||{})[chemin.slice(6)] || window.ADMIN_VUES[''];
    return coquille(app, chemin, vue);
  }
  const vues={ '/accueil':vueAccueil, '/cotiser':vueCotiser, '/prelevement':vuePrelevement, '/aip':vueAip,
               '/retrait':vueRetrait, '/inviter':vueInviter, '/historique':vueHistorique, '/profil':vueProfil };
  const vue=vues[chemin]||vueAccueil;
  return coquille(app, chemin, vue);
}
function coquille(app, chemin, vue){
  const staff=estStaff();
  const liensAdmin=(window.ADMIN_NAV||[]);
  const liens= staff
    ? [['/accueil','Espace membre','accueil']].concat(liensAdmin, [['/profil','Profil','profil']])
    : NAV_MEMBRE;
  app.innerHTML=
    '<header class="appbar no-print"><div class="marque">'+logo(36)+
    '<div><div class="titre">Kandof_Bl</div><div class="sous">Plateforme VAD — '+esc(S.me.matricule)+'</div></div></div>'+
    '<div class="droite"><span class="rolle-chip">'+esc(S.me.role)+'</span><button class="btn sm blanc" data-act="deconnexion">Quitter</button></div></header>'+
    '<div class="bandeau no-print">Environnement de démonstration — mobile money et SMS <b>simulés</b>, aucun argent réel. Prérequis réglementaires non levés (cahier des charges §8 et §12).</div>'+
    '<div class="cadre"><nav class="nav no-print">'+liens.map(l=>
      '<a href="#'+l[0]+'" class="'+(chemin===l[0]?'actif':'')+'">'+ico(l[2])+'<span>'+esc(l[1])+'</span></a>').join('')+'</nav>'+
    '<main class="vue" id="vue"><div class="chargement">Chargement…</div></main></div>'+
    '<footer class="pied">Kandof_Bl × VAD — démonstration v0.1 · lutte contre la pauvreté en Afrique subsaharienne · USD uniquement</footer>';
  const vueEl=document.getElementById('vue');
  Promise.resolve(vue(vueEl, chemin)).catch(e=>{
    vueEl.innerHTML='<div class="carte"><div class="alerte danger">'+esc(e.message||'Erreur inattendue')+'</div>'+
      '<button class="btn ghost" data-act="recharger">Réessayer</button></div>';
  });
}

/* ---------------- Reçu de cotisation ---------------- */
function recuHtml(r){
  return '<h2>Reçu de cotisation</h2><div class="recu">'+
   '<div class="ligne-r"><span>Référence</span><b>COT-#'+r.id+'</b></div>'+
   '<div class="ligne-r"><span>Membre</span><b>'+esc(r.membre.prenom+' '+r.membre.nom)+' ('+esc(r.membre.matricule)+')</b></div>'+
   '<div class="ligne-r"><span>Période</span><b>'+fperiode(r.periode)+'</b></div>'+
   '<div class="ligne-r"><span>Montant payé</span><b>'+usd(r.montant_cents)+'</b></div>'+
   '<div class="ligne-r"><span>Ventilation — fonds VAD</span><b>'+usd(r.ventilation.vad_cents)+'</b></div>'+
   '<div class="ligne-r"><span>Ventilation — droit AIP du parrain</span><b>'+usd(r.ventilation.aip_cents)+' ('+pct(r.taux_aip_bp)+')</b></div>'+
   '<div class="ligne-r"><span>Moyen</span><b>'+({mobile_money:'Mobile money',portefeuille:'Portefeuille interne',prelevement:'Prélèvement du 25'})[r.source]+'</b></div>'+
   (r.paiement? '<div class="ligne-r"><span>Référence paiement</span><b>'+esc(r.paiement.reference)+'</b></div>':'')+
   '<div class="ligne-r"><span>Horodatage</span><b>'+horo(r.cree_le)+'</b></div>'+
   '<div class="ligne-r"><span>Statut</span><b>'+chip('cot',r.statut)+'</b></div>'+
   '</div><p class="mini">'+esc(r.note)+'</p>'+
   '<div class="actions"><button class="btn" onclick="window.print()">Imprimer</button><button class="btn ghost" data-act="fermer-dlg">Fermer</button></div>';
}

/* ---------------- Connexion / inscription ---------------- */
async function vueConnexion(app){
  app.innerHTML='<div class="auth"><div class="hero">'+logo(64)+
   '<h1>Kandof_Bl</h1><div class="petit">Plateforme de gestion VAD — cotisations, AIP, portefeuille</div></div>'+
   '<div class="auth-carte"><form data-form="connexion">'+
   '<div class="champ"><label>Matricule ou téléphone</label><input name="identifiant" required placeholder="VAD-0011 ou +243…"></div>'+
   '<div class="champ"><label>Mot de passe</label><input name="mot_de_passe" type="password" required></div>'+
   '<div class="champ" id="champ-mfa" style="display:none"><label>Code MFA (comptes d\u2019administration)</label><input name="code_mfa" inputmode="numeric" placeholder="6 chiffres"></div>'+
   '<button class="btn" style="width:100%">Se connecter</button></form>'+
   '<div class="sep"></div><div class="actions" style="justify-content:space-between">'+
   '<a href="#/inscription">S\u2019inscrire avec une invitation</a>'+
   '<button class="btn ghost sm" data-act="voir-mfa">Codes MFA démo</button></div>'+
   '<div id="panneau-mfa"></div>'+
   '<div class="comptes-demo"><b>Comptes de démonstration</b> — mot de passe : <code>demo1234</code> — réseau de 50 membres (VAD-0100 à VAD-0149)'+
   '<table><tr><td>VAD-0100</td><td>fondatrice, sans parrain — parraine à jour, AIP reçues</td></tr>'+
   '<tr><td>VAD-0107</td><td>parrain non à jour → AIP de ses filleuls en attente</td></tr>'+
   '<tr><td>VAD-0111</td><td>parrain intermédiaire — dépôt portefeuille fourni</td></tr>'+
   '<tr><td>VAD-0133 / 0149</td><td>consentement du 25 actif (novembre au prélèvement)</td></tr>'+
   '<tr><td>VAD-0001</td><td>administrateur (MFA)</td></tr>'+
   '<tr><td>VAD-0002 / 0003 / 0004</td><td>gestion / finance / audit (MFA)</td></tr></table></div>'+
   '</div><p class="mini" style="text-align:center;margin-top:14px">Démonstration — aucun argent réel, aucun SMS réel. '+
   'N\u2019entrez jamais votre code PIN mobile money sur cette plateforme.</p></div>';
}
async function vueInscription(app, qs){
  const code=qs.get('code')||'';
  app.innerHTML='<div class="auth"><div class="hero">'+logo(64)+'<h1>Adhérer à VAD</h1>'+
   '<div class="petit">Inscription avec invitation — le parrain direct est le membre qui vous a invité (§3).</div></div>'+
   '<div class="auth-carte"><form data-form="inscription">'+
   '<div class="champ"><label>Code d\u2019invitation</label><input name="code" required value="'+esc(code)+'" placeholder="KD…"></div>'+
   '<div class="champ"><label>Prénom</label><input name="prenom" required></div>'+
   '<div class="champ"><label>Nom</label><input name="nom" required></div>'+
   '<div class="champ"><label>Téléphone (mobile money)</label><input name="telephone" required placeholder="+243…"></div>'+
   '<div class="champ"><label>Mot de passe (8 caractères min.)</label><input name="mot_de_passe" type="password" required minlength="8"></div>'+
   '<button class="btn" style="width:100%">Créer mon compte</button></form>'+
   '<div class="sep"></div><a href="#/connexion">J\u2019ai déjà un compte</a>'+
   '<p class="mini" style="margin-top:10px">Données minimales collectées (§11 : minimisation). Le lien d\u2019invitation provient de votre parrain direct.</p></div></div>';
}

/* ---------------- Accueil membre ---------------- */
async function vueAccueil(el){
  const d=await api('/api/me');
  const nonPayes=d.echeancier.filter(x=>!x.cotisation);
  const courant=d.echeancier.find(x=>x.courant);
  let alertes='';
  if(courant && !courant.cotisation){
    alertes+='<div class="alerte warn">Cotisation de <b>'+fperiode(d.periode_courante)+'</b> en attente — '+usd(d.params.montant_cents)+
      '. <a href="#/cotiser">Régler maintenant</a> ou par prélèvement le 25 si consentement actif.</div>';
  }
  if(!d.a_jour.a_jour){
    alertes+='<div class="alerte danger">Vous n\u2019êtes <b>pas à jour</b> ('+d.a_jour.impayes.length+' mois dus : '+
      d.a_jour.impayes.map(fperiode).join(', ')+'). Vos droits AIP restent <b>en attente</b> (non retirable) tant que la régularité n\u2019est pas rétablie (R04).</div>';
  }
  if(d.consentement.actif) alertes+='<div class="alerte info">Prélèvement mensuel du 25 <b>actif</b> (consenti le '+horo(d.consentement.horodatage)+'). <a href="#/prelevement">Gérer</a></div>';
  if(d.params.prochaine) alertes+='<div class="alerte info">Décision AG à venir : à compter du '+esc(d.params.prochaine.date_effet)+
    ' — cotisation '+usd(d.params.prochaine.montant_cents)+' et AIP '+pct(d.params.prochaine.taux_aip_bp)+' ('+esc(d.params.prochaine.decision)+'). Opérations passées inchangées (R05).</div>';
  el.innerHTML=
    '<h1>Bonjour '+esc(d.membre.prenom)+'</h1><div class="petit" style="margin-bottom:12px">'+esc(d.membre.matricule)+' — adhésion : '+fperiode(d.membre.mois_adhesion)+
    ' — régularité : '+chip('aj', d.a_jour.a_jour?'oui':'non')+'</div>'+alertes+
    '<div class="grille">'+
    '<div class="kpi vert"><div class="val">'+usd(d.portefeuille.disponible)+'</div><div class="lbl">Disponible — cotiser ou retirer</div></div>'+
    '<div class="kpi or"><div class="val">'+usd(d.portefeuille.aip_attente)+'</div><div class="lbl">AIP en attente — non retirable (R04)</div></div>'+
    '<div class="kpi bleu"><div class="val">'+usd(d.portefeuille.reserve)+'</div><div class="lbl">Réservé pour opération en cours</div></div>'+
    '<div class="kpi"><div class="val">'+usd(d.params.montant_cents)+'</div><div class="lbl">Cotisation mensuelle (v'+d.params.version+', AG '+esc(d.params.decision)+')</div></div>'+
    '</div>'+
    '<div class="carte"><h2>'+ico('cotiser')+' Échéancier de cotisations</h2><div>'+
    d.echeancier.map(x=>{ const c=x.cotisation;
      return '<div class="rang"><div><div class="principal">'+fperiode(x.periode)+(x.courant?' <span class="chip info">mois en cours</span>':'')+'</div></div>'+
      '<div class="fin">'+(c? '<b>'+usd(c.montant_cents)+'</b> '+chip('cot',c.statut)+' <span class="secondaire">('+({mobile_money:'mobile money',portefeuille:'portefeuille',prelevement:'prélèvement du 25'})[c.source]+')</span>'
        : '<span class="chip attente">Non réglé</span>')+'</div></div>'; }).join('')+
    '</div></div>'+
    '<div class="carte"><h2>Règles confirmées</h2><div class="petit">'+
    'Cotisation '+usd(d.params.montant_cents)+', AIP '+pct(d.params.taux_aip_bp)+' de la cotisation effectivement payée par le filleul direct (R01–R03) · '+
    'prélèvement optionnel le 25 avec consentement révocable (R07) · aucun découvert ni double prélèvement (R08) · retraits automatiques sur disponible avec contrôles (R09) · '+
    'définition de « à jour » appliquée : <b>'+(d.a_jour.regle==='mois_courant'?'toutes les périodes dues jusqu\u2019au mois en cours':'jusqu\u2019au mois précédent')+'</b> (provisoire — décision ouverte n°2).</div></div>';
}

/* ---------------- Cotiser ---------------- */
async function vueCotiser(el){
  const [d, paiements]=await Promise.all([api('/api/me'), api('/api/me/paiements')]);
  const nonPayes=d.echeancier.filter(x=>!x.cotisation);
  if(!nonPayes.length){
    el.innerHTML='<h1>Cotiser</h1><div class="carte"><div class="alerte ok">Toutes vos périodes dues sont réglées. Prochaine période : '+fperiode(moisSuivant(d.periode_courante))+'.</div></div>'+
      historiquePaiements(paiements.paiements);
    return;
  }
  el.innerHTML='<h1>Cotiser</h1><div class="petit" style="margin-bottom:10px">Montant courant : <b>'+usd(d.params.montant_cents)+'</b> — ventilation '+
    usd(d.params.montant_cents-(d.params.montant_cents*d.params.taux_aip_bp/10000))+' VAD + '+usd(Math.round(d.params.montant_cents*d.params.taux_aip_bp/10000))+
    ' AIP du parrain direct (R02–R03). Disponible portefeuille : <b>'+usd(d.portefeuille.disponible)+'</b>.</div>'+
    '<div class="carte"><form data-form="cotiser">'+
    '<div class="champ"><label>Période à régler</label>'+nonPayes.map(x=>
      '<label class="seg"><input type="radio" name="periode" value="'+x.periode+'" '+(x===nonPayes[0]?'checked':'')+'>'+fperiode(x.periode)+(x.courant?' (mois en cours)':'')+'</label>').join('')+'</div>'+
    '<div class="champ"><label>Moyen autorisé (R06)</label><div class="seg">'+
      '<label><input type="radio" name="source" value="mobile_money" checked> Mobile money</label>'+
      '<label><input type="radio" name="source" value="portefeuille" '+(d.portefeuille.disponible<d.params.montant_cents?'disabled':'')+'> Portefeuille interne ('+usd(d.portefeuille.disponible)+')</label></div></div>'+
    '<div id="bloc-mobile"><div class="champ"><label>Prestataire (R10)</label><div class="seg">'+
      ['airtel','orange','mpesa'].map((p,i)=>'<label><input type="radio" name="prestataire" value="'+p+'" '+(i===0?'checked':'')+'> '+{airtel:'Airtel Money',orange:'Orange Money',mpesa:'M-Pesa'}[p]+'</label>').join('')+'</div></div>'+
      '<div class="champ"><label>Numéro mobile money</label><input name="telephone" value="'+esc(d.membre.telephone)+'"></div>'+
      '<div class="mini">Aucun code PIN n\u2019est demandé ni stocké (§8). La confirmation du prestataire est simulée.</div></div>'+
    '<button class="btn">Payer '+usd(d.params.montant_cents)+'</button></form></div>'+
    historiquePaiements(paiements.paiements);
  const form=el.querySelector('form[data-form="cotiser"]');
  form.addEventListener('change', e=>{
    const mobile=form.querySelector('input[name="source"]:checked').value==='mobile_money';
    document.getElementById('bloc-mobile').style.display=mobile?'':'none';
  });
  surveillerPaiements();
}
function moisSuivant(p){ const [a,m]=p.split('-').map(Number); return m===12? (a+1)+'-01' : a+'-'+String(m+1).padStart(2,'0'); }
function historiquePaiements(liste){
  return '<div class="carte"><h2>Paiements récents</h2>'+(liste.length? liste.slice(0,10).map(p=>
    '<div class="rang"><div><div class="principal">'+(p.genre==='depot'?'Dépôt portefeuille':'Cotisation '+(p.periode?fperiode(p.periode):''))+'</div>'+
    '<div class="secondaire">'+esc(p.reference)+' — '+{airtel:'Airtel Money',orange:'Orange Money',mpesa:'M-Pesa'}[p.prestataire]+' — '+horo(p.cree_le)+'</div></div>'+
    '<div class="fin"><b>'+usd(p.montant_cents)+'</b> '+chip('pai',p.statut)+
    (p.statut==='en_cours'&&S.me? '<div class="actions" style="margin-top:6px;justify-content:flex-end">'+
      '<button class="btn sm" data-act="demo-paiement" data-id="'+p.id+'" data-action="confirmer">Sandbox : confirmer</button>'+
      '<button class="btn sm dgr" data-act="demo-paiement" data-id="'+p.id+'" data-action="echouer">Échec</button>'+
      '<button class="btn sm ghost" data-act="demo-paiement" data-id="'+p.id+'" data-action="doublon">Rejouer (doublon)</button></div>':'')+
    '</div></div>').join('') : '<div class="vide">Aucun paiement.</div>')+'</div>';
}
function surveillerPaiements(){
  if(S.minuteur) clearInterval(S.minuteur);
  S.minuteur=setInterval(async ()=>{
    try{
      const d=await api('/api/me/paiements');
      const enCours=d.paiements.some(p=>p.statut==='en_cours');
      if(!enCours){ clearInterval(S.minuteur); S.minuteur=null; routeur(); toast('Mise à jour du statut des paiements.','ok'); }
    }catch(_){ clearInterval(S.minuteur); S.minuteur=null; }
  }, 4000);
}

/* ---------------- Prélèvement du 25 ---------------- */
async function vuePrelevement(el){
  const d=await api('/api/me');
  const actif=d.consentement.actif;
  el.innerHTML='<h1>Prélèvement mensuel — le 25</h1>'+
   '<div class="carte"><h2>'+ico('prelevement')+' État : '+(actif? chip('ok','Autorisé') : chip('neutre','Sans consentement'))+'</h2>'+
   '<p class="petit">Avec un consentement actif, votre cotisation du mois est prélevée automatiquement le <b>25</b> sur votre portefeuille ('+
   'montant courant : <b>'+usd(d.params.montant_cents)+'</b>). '+
   '<ul class="petit" style="padding-left:18px"><li>Aucun découvert, aucun débit partiel : si le disponible est insuffisant, la cotisation reste à régler et un SMS vous est envoyé (R08).</li>'+
   '<li>Aucun second prélèvement d\u2019un mois déjà payé — y compris si vous payez manuellement le même mois.</li>'+
   '<li>Autorisation révocable à tout moment ; preuve et horodatage conservés ci-dessous (R07).</li></ul>'+
   '<div class="actions"><button class="btn '+(actif?'dgr':'')+'" data-act="basculer-prelevement" data-actif="'+(actif?'0':'1')+'">'+
   (actif?'Révoquer le consentement':'Autoriser le prélèvement du 25')+'</button></div></div>'+
   '<div class="carte"><h2>Historique du consentement (versionné)</h2>'+(d.consentement.historique.map(h=>
     '<div class="rang"><div><div class="principal">'+(h.actif?'Consentement accordé':'Révocation')+'</div><div class="secondaire">'+esc(h.contexte)+'</div></div>'+
     '<div class="fin secondaire">'+horo(h.horodatage)+'</div></div>').join('')||'<div class="vide">Aucun consentement enregistré.</div>')+'</div>';
}

/* ---------------- Mes AIP ---------------- */
async function vueAip(el){
  const d=await api('/api/me/aip');
  el.innerHTML='<h1>Mes droits AIP</h1>'+
   '<div class="petit" style="margin-bottom:10px">'+esc(d.note)+'</div>'+
   (!d.ma_regularite.a_jour? '<div class="alerte danger">Vous n\u2019êtes pas à jour ('+d.ma_regularite.impayes.map(fperiode).join(', ')+
     ') : les nouvelles AIP de vos filleuls resteront <b>en attente</b>. Régularisez pour les débloquer — sans créer de nouveau droit (R04).</div>':'')+
   '<div class="grille"><div class="kpi vert"><div class="val">'+usd(d.resume.disponible_cents)+'</div><div class="lbl">AIP disponibles (déjà versées au disponible)</div></div>'+
   '<div class="kpi or"><div class="val">'+usd(d.resume.attente_cents)+'</div><div class="lbl">AIP en attente — non retirable</div></div></div>'+
   '<div class="carte"><h2>Détail par cotisation de filleul</h2>'+(d.droits.length? d.droits.map(x=>
     '<div class="rang"><div><div class="principal">'+esc(x.filleul_prenom)+' ('+esc(x.filleul_matricule)+') — '+fperiode(x.periode)+'</div>'+
     '<div class="secondaire">Payée le '+horo(x.cree_le)+' — taux '+pct(x.taux_bp)+
     (x.motif? ' — '+esc(x.motif):'')+(x.debloque_le? ' — débloquée '+horo(x.debloque_le):'')+'</div></div>'+
     '<div class="fin"><b>'+usd(x.montant_cents)+'</b> '+chip('dro',x.statut)+'</div></div>').join('') : '<div class="vide">Aucune AIP pour le moment — invitez des filleuls (les AIP naissent uniquement d\u2019une cotisation confirmée, T03).</div>')+'</div>';
}

/* ---------------- Retrait ---------------- */
async function vueRetrait(el){
  const [d, rets]=await Promise.all([api('/api/me'), api('/api/me/retraits')]);
  const r=d.regles;
  el.innerHTML='<h1>Retirer mon disponible</h1>'+
   '<div class="petit" style="margin-bottom:10px">Disponible : <b>'+usd(d.portefeuille.disponible)+'</b> — l\u2019AIP en attente ('+usd(d.portefeuille.aip_attente)+
   ') et les réserves ('+usd(d.portefeuille.reserve)+') ne sont pas retirables (§6, R09).</div>'+
   '<div class="carte"><form data-form="retrait">'+
   '<div class="champ"><label>Montant</label><input name="montant" inputmode="decimal" required placeholder="10.00"></div>'+
   '<div class="champ"><label>Prestataire (R10)</label><div class="seg">'+
   r.prestataires.map((p,i)=>'<label><input type="radio" name="prestataire" value="'+p+'" '+(i===0?'checked':'')+'> '+{airtel:'Airtel Money',orange:'Orange Money',mpesa:'M-Pesa'}[p]+'</label>').join('')+'</div></div>'+
   '<div class="champ"><label>Destinataire vérifié</label><input value="'+esc(d.membre.numero_retrait||d.membre.telephone)+'" disabled>'+
   '<div class="mini">Règle provisoire : versement uniquement vers votre propre numéro de retrait (modifiable dans Profil) — règles finales à définir par VAD (§11).</div></div>'+
   '<div class="mini" style="margin-bottom:10px">Minimum '+usd(r.retrait_min_cents)+' · maximum '+usd(r.retrait_max_cents)+' · plafond journalier '+usd(r.retrait_plafond_jour_cents)+
   ' · frais '+pct(r.retrait_frais_bp)+' (paramètres provisoires). Retrait <b>sans validation manuelle VAD</b>, soumis aux contrôles automatiques (R09) ; en cas de résultat inconnu, la réserve est conservée et le cas part en rapprochement (T09).</div>'+
   '<button class="btn">Demander le retrait</button></form></div>'+
   '<div class="carte"><h2>Mes retraits</h2>'+(rets.retraits.length? rets.retraits.map(x=>
     '<div class="rang"><div><div class="principal">'+usd(x.montant_cents)+(x.frais_cents? ' + frais '+usd(x.frais_cents):'')+' → '+{airtel:'Airtel Money',orange:'Orange Money',mpesa:'M-Pesa'}[x.prestataire]+' '+esc(x.destinataire)+'</div>'+
     '<div class="secondaire">Réf. '+esc(x.reference_prestataire||'—')+' — '+horo(x.cree_le)+'</div></div>'+
     '<div class="fin"><b>'+chip('ret',x.statut)+'</b>'+
     (x.statut==='soumis'? '<div class="actions" style="margin-top:6px;justify-content:flex-end">'+
       '<button class="btn sm" data-act="demo-retrait" data-id="'+x.id+'" data-action="confirmer">Sandbox : succès</button>'+
       '<button class="btn sm dgr" data-act="demo-retrait" data-id="'+x.id+'" data-action="echec">Échec définitif</button>'+
       '<button class="btn sm ghost" data-act="demo-retrait" data-id="'+x.id+'" data-action="inconnu">Résultat inconnu</button></div>':'')+
     '</div></div>').join('') : '<div class="vide">Aucun retrait.</div>')+'</div>';
}

/* ---------------- Inviter ---------------- */
async function vueInviter(el){
  const [d, me]=await Promise.all([api('/api/me/invitations'), api('/api/me')]);
  el.innerHTML='<h1>Inviter un filleul direct</h1>'+
   '<div class="petit" style="margin-bottom:10px">Le filleul s\u2019inscrit avec votre code ou lien ; l\u2019auto-parrainage et les cycles sont interdits (§3). '+
   'Code valable '+me.regles.invitation_validite_jours+' jours (provisoire).</div>'+
   '<div class="carte"><div class="actions"><button class="btn" data-act="generer-invitation">Générer un code</button></div>'+
   (d.invitations.length? d.invitations.map(x=>
     '<div class="rang"><div><div class="principal" style="font-family:monospace">'+esc(x.code)+'</div>'+
     '<div class="secondaire">créé '+horo(x.cree_le)+' — expire '+horo(x.expire_le)+
     (x.utilise_par? ' — <span class="chip ok">utilisé</span>':' — <span class="chip attente">disponible</span>')+'</div></div>'+
     '<div class="fin"><button class="btn sm blanc" data-act="copier-lien" data-code="'+esc(x.code)+'">Copier le lien</button></div></div>').join('') : '<div class="vide">Aucun code généré.</div>')+'</div>';
}

/* ---------------- Historique ---------------- */
async function vueHistorique(el){
  const [me, paiements, retraits, notifications]=await Promise.all([
    api('/api/me'), api('/api/me/paiements'), api('/api/me/retraits'), api('/api/me/notifications')]);
  const items=[];
  me.cotisations.forEach(c=>items.push({date:c.cree_le, type:'cotisation', periode:c.periode,
    lib:'Cotisation '+fperiode(c.periode)+' ('+({mobile_money:'mobile money',portefeuille:'portefeuille',prelevement:'prélèvement du 25'})[c.source]+')',
    montant:c.montant_cents, chip:chip('cot',c.statut), cotId:c.id}));
  paiements.paiements.filter(p=>p.genre==='depot').forEach(p=>items.push({date:p.cree_le, type:'depot',
    lib:'Dépôt portefeuille '+esc(p.reference), montant:p.montant_cents, chip:chip('pai',p.statut)}));
  retraits.retraits.forEach(x=>items.push({date:x.cree_le, type:'retrait',
    lib:'Retrait '+{airtel:'Airtel Money',orange:'Orange Money',mpesa:'M-Pesa'}[x.prestataire]+' '+esc(x.destinataire),
    montant:-x.montant_cents, chip:chip('ret',x.statut)}));
  notifications.sms.forEach(s=>items.push({date:s.cree_le, type:'sms', lib:'SMS : '+s.message, chip:chip('sms',s.statut)}));
  items.sort((a,b)=>new Date(b.date)-new Date(a.date));
  el.innerHTML='<h1>Historique</h1><div class="carte">'+
   (items.length? items.slice(0,120).map(x=>
     '<div class="rang"><div><div class="principal">'+esc(x.lib)+'</div><div class="secondaire">'+horo(x.date)+'</div></div>'+
     '<div class="fin">'+(x.montant!==undefined? '<b style="color:'+(x.montant<0?'var(--danger)':'var(--ok)')+'">'+usd(x.montant)+'</b> ':'')+
     x.chip+(x.cotId? ' <button class="btn sm ghost" data-act="recu" data-id="'+x.cotId+'">Reçu</button>':'')+'</div></div>').join('')
    : '<div class="vide">Aucune opération.</div>')+'</div>';
}

/* ---------------- Profil ---------------- */
async function vueProfil(el){
  const d=await api('/api/me');
  el.innerHTML='<h1>Profil</h1>'+
   '<div class="carte"><h2>'+ico('profil')+' Identité</h2>'+
   '<div class="rang"><div class="principal">'+esc(d.membre.prenom+' '+d.membre.nom)+'</div><div class="fin chip ok">'+esc(d.membre.matricule)+'</div></div>'+
   '<div class="rang"><div class="principal">'+esc(d.membre.telephone)+'</div><div class="fin secondaire">téléphone d\u2019adhésion</div></div>'+
   '<div class="rang"><div class="principal">Rôle : '+esc(d.membre.role)+'</div><div class="fin">'+chip('mem',d.membre.statut)+'</div></div></div>'+
   '<div class="carte"><h2>Numéro de retrait (destinataire vérifié)</h2><form data-form="numero-retrait">'+
   '<div class="champ"><label>Numéro</label><input name="numero" value="'+esc(d.membre.numero_retrait||'')+'" required></div>'+
   '<div class="mini" style="margin-bottom:8px">Changement horodaté et journalisé. Règle définitive de vérification des destinataires : à définir (§11).</div>'+
   '<button class="btn sm">Enregistrer</button></form></div>'+
   '<div class="carte"><h2>Mot de passe</h2><form data-form="mdp">'+
   '<div class="champ"><label>Ancien</label><input name="ancien" type="password" required></div>'+
   '<div class="champ"><label>Nouveau (8 caractères min.)</label><input name="nouveau" type="password" required minlength="8"></div>'+
   '<button class="btn sm">Changer</button></form></div>'+
   '<div class="carte"><h2>Sécurité</h2><div class="petit">Session de 12 heures · protection contre les tentatives répétées à la connexion · MFA obligatoire pour les comptes d\u2019administration (§8). '+
   '<div class="actions" style="margin-top:10px"><button class="btn dgr sm" data-act="deconnexion">Se déconnecter</button></div></div></div>';
}

/* ---------------- Actions globales ---------------- */
const ACT={
  'deconnexion': async ()=>{ try{ await api('/api/auth/deconnexion', {}); }catch(_){} deconnexionLocale(); location.hash='#/connexion'; routeur(); },
  'recharger': ()=>routeur(),
  'fermer-dlg': ()=>dlgFermer(),
  'voir-mfa': async ()=>{ try{ const d=await api('/api/auth/assistance-mfa'); document.getElementById('panneau-mfa').innerHTML=
      '<div class="comptes-demo" style="margin-top:10px"><b>Codes MFA actuels (démonstration uniquement)</b><table>'+
      d.codes.map(c=>'<tr><td>'+esc(c.matricule)+'</td><td>'+esc(c.role)+'</td><td style="font-family:monospace;font-weight:700">'+esc(c.code)+'</td></tr>').join('')+
      '</table></div>'; }catch(e){ toast(e.message,'err'); } },
  'basculer-prelevement': async el=>{
    const actif=el.dataset.actif==='1';
    if(actif && !confirm('Autoriser le prélèvement mensuel du 25 ?\n\nMontant du mois, jour 25 et règle d\u2019insuffisance (pas de débit partiel, SMS en cas d\u2019échec) s\u2019appliquent. Autorisation révocable à tout moment.')) return;
    if(!actif && !confirm('Révoquer le consentement au prélèvement ?')) return;
    try{ const r=await api('/api/me/prelevement', {actif}); toast('Consentement '+ (r.actif?'accordé':'révoqué') +' — preuve horodatée : '+horo(r.horodatage),'ok'); routeur(); }
    catch(e){ toast(e.message,'err'); }
  },
  'demo-paiement': async el=>{
    try{
      const r=await api('/api/demo/paiements/'+el.dataset.id+'/'+el.dataset.action, {});
      if(r.deja_traite) toast('Notification rejouée : déjà traitée — aucun double crédit (T07).','ok');
      else if(r.cotisation) toast('Paiement confirmé : cotisation créée, ventilation VAD + AIP effectuée.','ok');
      else if(r.depot) toast('Dépôt confirmé : portefeuille crédité.','ok');
      else if(r.suspense) toast('Paiement confirmé mais mois déjà réglé → compte d\u2019attente + anomalie (pas de dépôt automatique).','err');
      else toast('Résultat : '+JSON.stringify(r).slice(0,120));
      routeur();
    }catch(e){ toast(e.message,'err'); }
  },
  'demo-retrait': async el=>{
    try{
      const r=await api('/api/demo/retraits/'+el.dataset.id+'/'+el.dataset.action, {});
      if(r.statut==='confirme') toast('Décaissement confirmé — réserve soldée.','ok');
      else if(r.statut==='echoue') toast('Échec définitif — réserve restituée une seule fois (T10).','ok');
      else if(r.statut==='a_rapprocher') toast('Résultat inconnu — réserve conservée, anomalie créée pour rapprochement (T09).','err');
      routeur();
    }catch(e){ toast(e.message,'err'); }
  },
  'generer-invitation': async ()=>{ try{ const r=await api('/api/me/invitations', {}); toast('Code '+r.invitation.code+' généré.','ok'); routeur(); }catch(e){ toast(e.message,'err'); } },
  'copier-lien': el=>{ const lien=location.origin+'/#/inscription?code='+el.dataset.code;
    (navigator.clipboard? navigator.clipboard.writeText(lien):Promise.reject()).then(()=>toast('Lien copié : '+lien,'ok')).catch(()=>{ prompt('Copiez ce lien :', lien); }); },
  'recu': async el=>{ try{ const r=await api('/api/me/recu/cotisation/'+el.dataset.id); dlgOuvrir(recuHtml(r.recu)); }catch(e){ toast(e.message,'err'); } },
};

document.addEventListener('click', e=>{
  const el=e.target.closest('[data-act]');
  if(!el) return;
  const fn=ACT[el.dataset.act];
  if(fn) fn(el, e);
});

const FORMS={
  'connexion': async fd=>{
    document.getElementById('champ-mfa').style.display = fd.get('code_mfa')||document.getElementById('champ-mfa').style.display==='flex'? 'flex':'none';
    try{
      const r=await api('/api/auth/connexion', {identifiant:fd.get('identifiant'), mot_de_passe:fd.get('mot_de_passe'), code_mfa:fd.get('code_mfa')||undefined});
      S.token=r.token; localStorage.setItem('vad_token', r.token); S.me=r.membre;
      location.hash= r.membre.role==='membre'? '#/accueil':'#/admin';
      routeur();
    }catch(e){
      if(e.code==='CODE_MFA_REQUIS'){ document.getElementById('champ-mfa').style.display='flex'; toast('Second facteur (MFA) requis pour ce compte.'); }
      else toast(e.message,'err');
    }
  },
  'inscription': async fd=>{
    try{
      const r=await api('/api/auth/inscription', {code:fd.get('code'), nom:fd.get('nom'), prenom:fd.get('prenom'),
        telephone:fd.get('telephone'), mot_de_passe:fd.get('mot_de_passe')});
      S.token=r.token; localStorage.setItem('vad_token', r.token); S.me=r.membre;
      toast('Bienvenue dans VAD ! Votre parrain direct est enregistré.','ok');
      location.hash='#/accueil'; routeur();
    }catch(e){ toast(e.message,'err'); }
  },
  'cotiser': async fd=>{
    const source=fd.get('source'), periode=fd.get('periode');
    try{
      if(source==='portefeuille'){
        const r=await api('/api/me/cotisations', {periode, source});
        dlgOuvrir(recuHtml(r.recu)); toast('Cotisation réglée depuis le portefeuille.','ok'); routeur();
      }else{
        const r=await api('/api/me/cotisations', {periode, source, prestataire:fd.get('prestataire'), telephone:fd.get('telephone')});
        toast(r.message); routeur();
      }
    }catch(e){ toast(e.message,'err'); }
  },
  'retrait': async fd=>{
    const montant=fd.get('montant').replace(',', '.');
    try{
      const r=await api('/api/me/retraits', {montant_cents: Math.round(parseFloat(montant)*100), prestataire:fd.get('prestataire')});
      toast('Retrait demandé : réserve atomique posée, soumis au prestataire (simulation).','ok'); routeur();
    }catch(e){ toast(e.message,'err'); }
  },
  'numero-retrait': async fd=>{
    try{ await api('/api/me/numero-retrait', {numero:fd.get('numero')}); toast('Numéro de retrait mis à jour (journalisé).','ok'); routeur(); }catch(e){ toast(e.message,'err'); }
  },
  'mdp': async fd=>{
    try{ await api('/api/me/mot-de-passe', {ancien:fd.get('ancien'), nouveau:fd.get('nouveau')}); toast('Mot de passe changé.','ok'); routeur(); }catch(e){ toast(e.message,'err'); }
  },
};
document.addEventListener('submit', e=>{
  const f=e.target.closest('form[data-form]');
  if(!f) return;
  e.preventDefault();
  const fn=FORMS[f.dataset.form];
  if(fn) fn(new FormData(f), f);
});

/* ---------------- Démarrage ---------------- */
window.addEventListener('hashchange', routeur);
(async function demarrer(){
  if(S.token){
    try{ const r=await api('/api/auth/session'); S.me=r.membre; }
    catch(_){ deconnexionLocale(); }
  }
  if('serviceWorker' in navigator && location.protocol==='https:'){ try{ navigator.serviceWorker.register('/sw.js'); }catch(_){} }
  routeur();
  // Battement de cœur : maintient le bac à sable éveillé tant que l'onglet est ouvert.
  setInterval(function(){ fetch('/api/health').catch(function(){}); }, 50000);
})();
