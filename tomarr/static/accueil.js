import { LOC } from "./langue.js";
import { S, GENRES, lue, moi, modere, admin, h, api, annoncer, majuscule, icone, couleur, cadre, aller, image, teinteDe, tirages, versGenre, oublierEcrans, partout, fixe, fichier, pluriel, enVue } from "./outils.js";
import { choixGenre, piste, sansFin, derouler } from "./etal.js";
import { lireEnvies, voirListe } from "./envies.js";
import { jourDe, nomSortie, ouvrirSortie, dansCombien } from "./calendrier.js";
import { livre, attente, lecture, ecarter, voulue, deChezToi } from "./cartes.js";
import { carteIdee, nomIdee } from "./idee.js";
import { recevoir, repartir, tableau, toutRefuser, mienne } from "./demandes.js";
import { lireCollection, lireLectures, ouvrirSerie, nouveaute } from "./biblio.js";
import { lu, oublierRayon } from "./decouvrir.js";
import { repondreEntree, donnerLien } from "./compte.js";
import { queLire, direSesGouts } from "./quelire.js";
import { suivre } from "./telechargements.js";

/* ---------- ce que l'accueil montrait la dernière fois : il se repeint avec, tout de suite, puis se met à jour sur place ---------- */
const PHOTO = "tomarr-accueil", FORME = 1; let derniere = null;
const qui = () => moi().nom || "";
function retrouver() { if (derniere?.qui === qui()) return derniere; try { const r = JSON.parse(localStorage.getItem(PHOTO)); return r?.forme === FORME && r.qui === qui() ? r : null; } catch { return null; } }
function retenir(r) { derniere = { ...r, forme: FORME, qui: qui() }; try { localStorage.setItem(PHOTO, JSON.stringify(derniere)); } catch { /* navigation privée, ou plus de place : on fera sans */ } }
export function oublierAccueil() { derniere = null; window.tomarrAccueil = null; try { localStorage.removeItem(PHOTO); } catch { /* rien à oublier */ } }
const choisi = (cle, v) => { try { if (v === undefined) return localStorage.getItem("tomarr-" + cle) || ""; localStorage.setItem("tomarr-" + cle, v); } catch { /* navigation privée */ } return ""; };

/* ---------- de quoi bâtir une section : son titre, ses onglets, sa piste ---------- */
function section(x, { classe = "rangee", sorte = "", vers, titre = x.nom, outils = [] } = {}) {
  const { p, e: fleches } = piste(sorte), nom = h("span", {}, titre), t = [icone(x.icone), nom];
  const e = h("section", { class: classe, "data-section": x.id, "aria-label": titre, hidden: true }, h("div", { class: "rangee-tete" }, h("h2", {}, vers ? h("button", { type: "button", onclick: vers, title: "Tout voir" }, t) : h("span", {}, t)), outils, fleches), p);
  e.nommer = n => { nom.textContent = n; e.setAttribute("aria-label", n); };
  return { e, p };
}
/* les catégories présentes dans une liste, en onglets ; le choix est retenu */
function onglets(cle, change, liste) {
  const o = h("div", { class: "onglets", role: "group", "aria-label": "Quelle catégorie ?" }); o.g = choisi(cle);
  o.maj = l => {
    const la = liste || GENRES.slice(1).filter(([id]) => l.some(x => x.genre === id)); if (!la.some(x => x[0] === o.g)) o.g = "";
    o.replaceChildren(...(la.length > 1 ? [["", "Tout"], ...la] : []).map(([id, nom]) => h("button", { type: "button", "aria-pressed": String(id === o.g), onclick: () => { o.g = id; choisi(cle, id); change(); } }, nom)));
  };
  return o;
}
/* « autre chose » : ce que la personne vient de voir laisse la place. `p.loin` : jusqu'où elle a regardé */
function autreChose(p, f) {
  p.loin = 0; p.addEventListener("scroll", () => { p.loin = Math.max(p.loin, p.scrollLeft); }, { passive: true });
  const b = h("button", { type: "button", class: "lien autres", onclick: async () => {
    const vues = Math.max(1, Math.round((p.loin + p.clientWidth) / (p.scrollWidth / (p.children.length || 1)))); b.disabled = true;
    try { await f(Math.min(vues, p.children.length)); p.scrollLeft = p.loin = 0; } catch (x) { annoncer(majuscule(x.message), true); } b.disabled = false;
  } }, icone("recharger"), "Autre chose");
  return b;
}
/* la même réponse ne redessine rien */
const siNeuf = f => { let avant = ""; return (d, ...x) => { const c = JSON.stringify(d); if (c !== avant) { avant = c; f(d, ...x); } }; };
const versBiblio = tri => { if (tri) localStorage.setItem("tomarr-tri-biblio", tri); for (const c of ["filtre", "genre", "coin", "plus"]) sessionStorage.removeItem("tomarr-biblio-" + c); oublierEcrans(); aller({ vue: "collection" }); };

/* ---------- les sections ---------- */
/* « que lire ? » : un bac par envie, comme chez un libraire. Les livres qui en dépassent sont d'ici, et changent chaque jour */
function bacs(x) {
  const ouvrir = (envie, tete) => queLire(envie, tete).catch(y => annoncer(majuscule(y.message), true)), { e, p } = section(x, { classe: "rangee que-faire", sorte: "bacs", outils: [h("button", { type: "button", class: "lien autres", onclick: () => ouvrir() }, icone("de"), "Surprends-moi")] });
  e.maj = siNeuf(l => { e.hidden = !l.length; p.replaceChildren(...l.map(b => {
    const c = h("button", { type: "button", class: "bac", onclick: () => ouvrir(b.id, b.livres.map(y => y.id)) }, h("span", { class: "bac-livres", "aria-hidden": "true" }, b.livres.map(y => image(y.image, y.titre, false, "petite"))), h("span", { class: "bac-nom" }, b.nom));
    teinteDe(b.livres[0].image).then(t => { if (t) { c.style.setProperty("--ct", t.t.toFixed(1)); c.style.setProperty("--ck", t.k.toFixed(3)); } }); return c;
  })); }); return e;
}
function reprendre(x) {
  const { e, p } = section({ ...x }, { classe: "a-lire", sorte: "lectures" });
  e.maj = siNeuf(l => { e.hidden = !l.length; derouler(p, l, lecture, null, 12); }); return e;
}
function idees(x) {
  let l = []; const o = onglets("chezmoi", () => { p.scrollLeft = p.loin = 0; peindre(); });
  const { e, p } = section(x, { classe: "rangee choisis", sorte: "grands-conseils", outils: [o] });
  e.querySelector(".fleches").before(autreChose(p, async vues => { l = (await api("accueil/autre", "POST", { section: "idees", vues, genre: o.g })).contenu; peindre(); }));
  const peindre = () => { o.maj(l); derouler(p, l.filter(y => (!o.g || y.genre === o.g) && voulue(nomIdee(y))), y => carteIdee(y), null, 9); };
  e.maj = siNeuf(n => { l = n; e.hidden = !l.length; peindre(); }); return e;
}
function neufs(x) {
  let l = []; const o = onglets("derniers", () => { p.scrollLeft = 0; peindre(); }), route = h("button", { type: "button", class: "etat-route", hidden: true, onclick: () => aller({ vue: "demandes" }) }), voir = () => versBiblio("recent");
  const { e, p } = section(x, { classe: "rangee derniers", sorte: "grande", vers: voir, outils: [o, route] });
  const peindre = () => { o.maj(l); p.classList.toggle("carres", o.g === "audio"); derouler(p, l.filter(y => !o.g || y.genre === o.g), nouveaute, h("button", { type: "button", class: "suite", onclick: voir }, icone("collection"), "Toute la bibliothèque")); };
  e.maj = siNeuf(n => { l = n; e.hidden = !l.length; peindre(); });
  e.route = n => { route.hidden = !n; route.replaceChildren(icone("disque"), `${n} en route`); }; return e;
}
function liste(x) {
  const { e, p } = section(x, { vers: () => voirListe("liste") });
  e.maj = siNeuf(l => { e.hidden = !l.length; derouler(p, l, y => y.livre ? deChezToi(y.livre) : livre({ ...y.oeuvre })); }); return e;
}
function comme(x) {
  const { e, p } = section(x), autre = autreChose(p, async () => e.maj((await api("accueil/autre", "POST", { section: "comme" })).contenu)); e.querySelector(".fleches").before(autre);
  e.maj = siNeuf(r => { e.hidden = !r; if (!r) return; e.nommer(r.titre); autre.hidden = !r.tour; derouler(p, r.cartes, deChezToi); }); return e;
}
function dates(x) {
  const l = h("ul", { class: "dates" }), voir = () => aller({ vue: "calendrier" }), { e, p } = section(x, { vers: voir, outils: [h("button", { type: "button", class: "lien", onclick: voir }, "Tout le calendrier")] }); p.replaceWith(l); e.querySelector(".fleches").remove();
  const peindre = siNeuf(({ s }) => l.replaceChildren(...s.map(y => { const d = new Date(y.date + "T12:00:00"), dans = dansCombien(y.date); return h("li", { "data-g": y.oeuvre.genre }, h("button", { type: "button", onclick: () => ouvrirSortie(y) }, h("time", { dateTime: y.date }, h("b", {}, String(d.getDate())), d.toLocaleDateString(LOC, { month: "short" })), h("span", { class: "vignette" }, image([y.image, y.oeuvre.image], y.titre, false, "timbre")), h("span", {}, h("b", {}, nomSortie(y)), (dans || y.sorte !== "serie") && h("small", {}, dans ? majuscule(dans) : y.mot)))); })));
  e.maj = s => { e.hidden = !s.length; peindre({ jour: jourDe(new Date()), s }); }; return e;
}
/* les séries à compléter : oui les demande, non les laisse ainsi pour de bon */
function manque(x) {
  const n = h("span", { class: "nombre" }), { e, p } = section(x, { classe: "rangee a-completer", outils: [n], vers: () => { sessionStorage.setItem("tomarr-biblio-filtre", "manque"); oublierEcrans(); aller({ vue: "collection" }); } });
  let total = 0; const compter = l => { total = l; n.textContent = l; e.hidden = !l; };
  function carte(s) {
    const c = h("div", { class: "livre a-prendre", "data-g": s.genre }), partir = () => { c.remove(); compter(total - 1); };
    const oui = h("button", { type: "button", class: "bouton doux", onclick: async () => {
      oui.disabled = true;
      try { await api("demandes", "POST", { oeuvre: s.oeuvre, choix: "tout", numeros: [], suivre: !!s.demande?.suivre, priorite: s.demande?.priorite ?? 1, suivre_auteurs: [] }); partir(); lireCollection(true).catch(() => {}); annoncer(`${s.nom} : ${tirages(s.manque)} demandé${s.manque.length > 1 ? "s" : ""}`); S.vues.accueil.rafraichir(); } catch (y) { annoncer(majuscule(y.message), true); oui.disabled = false; }
    } }, "Demander");
    const non = h("button", { type: "button", class: "rond", title: "Laisser cette série ainsi", "aria-label": `Laisser ${s.nom} ainsi`, onclick: async () => {
      const suivante = c.nextSibling; partir();
      try { await ecarter("serie", s.genre, s.nom); lireCollection(true).catch(() => {}); annoncer(`${s.nom} reste comme elle est`, false, ["Annuler", async () => { await ecarter("serie", s.genre, s.nom, false); lireCollection(true).catch(() => {}); p.insertBefore(c, suivante?.isConnected ? suivante : null); compter(total + 1); }]); } catch (y) { annoncer(majuscule(y.message), true); }
    } }, icone("croix"));
    c.append(h("button", { type: "button", class: "ouvrir", onclick: () => ouvrirSerie({ ...s, livres: [1] }) }, h("span", { class: "dos" }, image(s.image, s.nom, false, "petite", s.auteur), h("span", { class: "obi partie" }, s.manque.length > 1 ? `Manque ${s.manque.length} tomes` : `Manque ${tirages(s.manque)}`)), h("span", { class: "nom" }, s.nom), h("span", { class: "qui" }, tirages(s.manque))), h("div", { class: "choisir" }, oui, non));
    return c;
  }
  e.maj = siNeuf(r => { derouler(p, r.series, carte); compter(r.total); }); return e;
}
/* ce qui attend une réponse ; pour un ami, où en sont les siennes */
function suivi(x) {
  const bloc = tableau(), e = h("div", { class: "a-decider", "data-section": x.id, hidden: true }), voir = nom => h("button", { type: "button", class: "lien", onclick: () => aller({ vue: "demandes" }) }, nom);
  const poser = b => { if (b.parentNode !== e) e.replaceChildren(b); };
  e.montrer = d => {
    const l = repartir(d).decider, b = bloc("decider", "À toi de décider", l.slice(0, 2), { signe: "bulle", total: l.length, outil: h("span", { class: "outils" }) }); e.hidden = !l.length; e.combien = l.length;
    b.querySelector(".outils").replaceChildren(...[toutRefuser(l), l.length > 2 && voir(`Voir les ${l.length}`)].filter(Boolean)); poser(b);
  };
  e.maj = (d, quand) => {
    if (d.miens) { const l = d.miens.filter(s => ["attente", "cherche", "route"].includes(s.ou) || s.neuf); e.hidden = !l.length; e.arrives = l.filter(s => s.neuf && s.ou === "arrive").length; return poser(bloc("miennes", "Tes demandes", l.slice(0, 3).map(s => ["m" + s.id, s, mienne]), { signe: "demandes", total: l.length, outil: voir("Tout voir") })); }
    e.montrer(recevoir(d, quand));
  };
  return e;
}
/* ce qui vient des catalogues ne se demande qu'en approchant de l'écran */
function enApprochant(e, f) { const g = new IntersectionObserver(v => { if (v.some(x => x.isIntersecting)) { g.disconnect(); e.la = true; f(); } }, { rootMargin: "350px 0px" }); g.observe(e); }
/* une liste des catalogues, sans fin. Ce que tu as au complet n'y est pas */
function etaler(p, ident, l1, raison, bout) {
  const vus = new Set(), poser = q => q.oeuvres.filter(o => (raison || !o.complet) && voulue(o) && !vus.has(o.id) && vus.add(o.id)).map(o => livre({ ...o }, null, true)), l = poser(l1); let suite = l1.suite;
  p.suite?.(); if (l.length) sansFin(p, async k => { if (!suite) return null; const q = await api(`rayon/${ident}?page=${k + 1}`); suite = q.suite; return poser(q); }, bout);
  return l;
}
function choisis(x) {
  const o = onglets("choisis", () => { avant = ""; relire(); }, GENRES.slice(1).filter(y => y[0] !== "audio" && lue(y[0]))), { e, p } = section(x, { outils: [o] }); let tour = 0, avant = "";
  e.querySelector(".fleches").before(autreChose(p, async vues => { await api("accueil/autre", "POST", { section: "choisis", vues, genre: o.g }); oublierRayon(/pourtoi|mix-toi/); await relire(); }));
  async function relire() {
    const n = ++tour, ident = "pourtoi" + (o.g && "-" + o.g); o.maj([]); let r; try { r = await lu("rayon/" + ident); } catch { if (n === tour && !avant) p.replaceChildren(h("p", { class: "vide" }, "Les conseils arrivent, repasse dans un instant.")); return; } if (n !== tour) return;
    const c = r.oeuvres.map(y => y.id).join(); if (c === avant && c) return; avant = c;
    fixe(() => { const l = etaler(p, ident, r, true); p.replaceChildren(...(l.length ? l : [h("div", { class: "vide" }, h("p", {}, "Dis ce que tu as aimé, et les conseils viendront."), h("button", { type: "button", class: "bouton doux", onclick: direSesGouts }, icone("coeur"), "Choisir"))])); });
  }
  e.hidden = false; o.maj([]); p.replaceChildren(...attente(10)); enApprochant(e, relire); e.relire = () => e.la && relire(); return e;
}
/* une catégorie : une liste ou un genre au choix, et le choix est retenu */
function categorie(x) {
  const genre = x.id, cle = "rangee-" + genre, o = h("div", { class: "onglets", role: "group", "aria-label": "Que montrer ?" }), choix = h("span");
  let carte, { coin = "", liste: ici_ = "" } = JSON.parse(choisi(cle) || "{}"), tour = 0;
  const ouvrir = () => aller({ ...versGenre(genre), coin: coin || undefined, liste: ici_ || undefined }), { e, p } = section(x, { sorte: genre === "audio" ? "carres" : "", vers: ouvrir, outils: [o, choix] }); e.dataset.g = genre;
  const prendre = (c, l) => { coin = c; ici_ = l; choisi(cle, JSON.stringify({ coin, liste: ici_ })); peindre(); };
  async function peindre() {
    if (!carte.coins.some(c => c.id === coin)) coin = "";
    const l = (carte.coins.find(c => c.id === coin)?.listes || carte.listes).filter(y => y.id !== "visages"), ici = l.find(y => y.id === ici_) || l[0], n = ++tour; if (!ici) return e.remove();
    choix.replaceChildren(choixGenre(carte.coins, coin, id => prendre(id, "")));
    o.replaceChildren(...l.map(y => h("button", { type: "button", "aria-pressed": String(y === ici), onclick: () => prendre(coin, y.id) }, y.nom)));
    await deLaListe(p, ici.id, () => n === tour, h("button", { type: "button", class: "suite", onclick: ouvrir }, icone("droite"), "Tout voir"), peindre);
  }
  e.hidden = false; p.replaceChildren(...attente(10));
  enApprochant(e, async () => { try { carte = await lu("parcourir?genre=" + genre); peindre(); } catch (y) { p.replaceChildren(h("p", { class: "vide" }, majuscule(y.message))); } }); return e;
}
async function deLaListe(p, ident, encore, bout, refaire) {
  if (p.firstChild?.className !== "fantome") p.replaceChildren(...attente(10)); p.scrollLeft = 0;
  try {
    const r = await lu("rayon/" + ident); if (!encore()) return; const l = etaler(p, ident, r, false, bout);
    p.replaceChildren(...(l.length ? [...l, ...(bout ? [bout] : [])] : [h("p", { class: "vide" }, r.oeuvres.length ? "Tu as déjà tout ce qui est ici." : "Cette liste est vide pour l'instant.")]));
  } catch (y) { if (encore()) p.replaceChildren(h("div", { class: "vide" }, h("p", {}, majuscule(y.message)), h("button", { type: "button", class: "bouton doux", onclick: refaire }, "Réessayer"))); }
}
/* une liste de Découvrir, posée sur l'accueil */
function deDecouvrir(x) {
  const { e, p } = section(x), lire = () => deLaListe(p, x.id.slice(6), () => true, null, lire); e.hidden = false; p.replaceChildren(...attente(10)); enApprochant(e, lire); return e;
}
/* une rangée ajoutée, tirée de la bibliothèque. Vide, elle dit ce qui la remplira */
const VIDES = { courts: "Rien de court à lire pour l'instant.", completes: "Tes séries complètes jamais ouvertes viendront ici.", notes: "Les livres bien notés que tu n'as pas lus viendront ici.", changer: "Rien de bien noté en dehors de tes genres pour l'instant.", auteurs: "Aime ou lis un livre : ceux du même auteur viendront ici.", oublies: "Rien n'attend depuis longtemps.", relire: "Ce que tu as aimé et fini depuis plus de quatre mois viendra ici." };
function tiree(x) {
  const { e, p } = section(x); e.maj = siNeuf(l => { e.hidden = false; l.length ? derouler(p, l, deChezToi) : p.replaceChildren(h("p", { class: "vide" }, VIDES[x.id] || "Cette étagère est vide.")); }); return e;
}
const FABRIQUES = { bacs, reprendre, idees, neufs, suivi, liste, comme, dates, manque, choisis };
const fabriquer = x => (FABRIQUES[x.id] || (GENRES.some(g => g[0] === x.id) ? categorie : x.id.startsWith("rayon:") ? deDecouvrir : tiree))(x);

/* ---------- le seuil : qui tu es, le moment de la journée, et ce qui a changé depuis la dernière fois ---------- */
function seuil() {
  const H = new Date().getHours(), bonjour = H < 5 ? "Bonne nuit" : H < 18 ? "Bonjour" : "Bonsoir", nom = /^admin$/i.test(moi().nom || "") ? "" : moi().nom;
  const dit = h("p", { class: "seuil-dit" }), e = h("header", { class: "seuil" }, h("div", {}, h("h1", {}, bonjour, nom && h("span", {}, ` ${nom}`)), dit),
    h("time", { dateTime: new Date().toISOString().slice(0, 10) }, h("b", {}, String(new Date().getDate())), h("span", {}, new Date().toLocaleDateString(LOC, { weekday: "long" }), h("br"), new Date().toLocaleDateString(LOC, { month: "long" }))));
  const lien = (t, f) => h("button", { type: "button", class: "lien", onclick: f }, t);
  /* une phrase, faite seulement de ce qui est vrai ce matin-là */
  e.dire = ({ nouveaux: n = 0, depuis, decider = 0, route = 0, arrives = 0, reprendre: r = [] }) => {
    const l = [];
    if (arrives) l.push([lien(arrives > 1 ? `${arrives} de tes demandes sont arrivées` : "Une de tes demandes est arrivée", () => aller({ vue: "demandes" }))]);
    if (n) l.push([lien(n > 1 ? `${n} nouveaux livres` : "Un nouveau livre", () => versBiblio("recent")), `${n > 1 ? " sont arrivés" : " est arrivé"} ${depuis === "visite" ? "depuis ta dernière visite" : "cette semaine"}`]);
    if (decider) l.push([lien(decider > 1 ? `${decider} choix t'attendent` : "Un choix t'attend", () => aller({ vue: "demandes" }))]);
    if (route) l.push([lien(route > 1 ? `${route} téléchargements` : "Un téléchargement", () => aller({ vue: "demandes" })), " en route"]);
    const x = r[0];
    dit.replaceChildren(...(l.length ? l.slice(0, 3).flatMap((m, k) => [...(k ? [k === Math.min(3, l.length) - 1 ? " et " : ", "] : []), ...m.map((y, z) => k && z === 0 && y.textContent ? (y.textContent = y.textContent[0].toLowerCase() + y.textContent.slice(1), y) : y)]).concat(".") : [x ? `Tout est calme. ${x.serie || x.titre} t'attend.` : "Tout est calme. Une envie de lecture ?"]));
  };
  return e;
}
/* ce qui manque pour que Tomarr serve vraiment : ses branchements pour l'admin, tes goûts pour toi */
function appels(place) {
  if (!(S.etat.indexeurs && S.etat.qbit) && admin()) place.append(h("div", { class: "appel" }, h("p", {}, "Pour télécharger, relie Tomarr à " + (!S.etat.indexeurs && !S.etat.qbit ? "tes sources et à qBittorrent." : !S.etat.indexeurs ? "tes sources." : "qBittorrent.")), h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "premiers-pas" }) }, "Terminer l'installation")));
  /* quelqu'un attend à la porte : on répond d'ici */
  const seuils = h("div", { class: "a-la-porte" }); place.append(seuils);
  place.porte = r => {
    const agir = f => async v => { v.currentTarget.disabled = true; try { await f(); } catch (x) { annoncer(majuscule(x.message), true); } S.vues.accueil.rafraichir(); }, b = (nom, f, doux) => h("button", { type: "button", class: "bouton" + (doux ? " doux" : ""), onclick: agir(f) }, nom);
    seuils.replaceChildren(...(r?.attente || []).map(x => h("div", { class: "appel en-ligne" }, icone("porte"), h("p", {}, h("b", { translate: "no" }, x.nom), " voudrait entrer dans Tomarr."), b("Accepter", () => repondreEntree(x, true)), b("Refuser", () => repondreEntree(x, false), true))),
      ...(r?.oublis || []).map(x => h("div", { class: "appel en-ligne" }, icone("cle"), h("p", {}, h("b", { translate: "no" }, x.nom), " a perdu son mot de passe."), b("Donner un lien", () => donnerLien(x)))));
  };
  let e = null;
  place.gouts = oui => {
    if (!oui) { e?.remove(); e = null; return; } if (e) return;
    e = h("div", { class: "appel en-ligne" }, icone("coeur"), h("p", {}, "Dis ce que tu as aimé, Tomarr trouvera quoi te faire lire."), h("button", { type: "button", class: "bouton", onclick: direSesGouts }, "Choisir"), h("button", { type: "button", class: "rond", title: "Non merci", "aria-label": "Ne plus me le demander", onclick: () => { place.gouts(false); ecarter("astuce", "livre", "gouts").catch(() => {}); } }, icone("croix"))); place.append(e);
  };
}

/* ---------- tout en bas : la dernière étagère. Les tranches sont celles des livres d'ici, les derniers arrivés d'abord ; deux livres de face mènent à GitHub et à Ko-fi, et se masquent dans les réglages ---------- */
const DEPOT = "https://github.com/sovajri7/tomarr", HAUTEURS = { livre: 82, manga: 70, bd: 100, comic: 92, webtoon: 78 };
const hasard = t => { let n = 7; for (const c of t) n = (n * 31 + c.codePointAt(0)) >>> 0; return n; };
/* une série se range d'un bloc et garde la couleur de sa couverture ; les catégories se suivent à tour de rôle, pour que l'étagère ressemble à la bibliothèque */
function tranchesDe(b, largeur) {
  const lots = [...b.series.filter(s => s.livres.length).map(s => ({ n: s.recent, l: s.livres.slice(largeur < 500 ? -2 : -5), nom: s.nom, ouvrir: () => ouvrirSerie(s) })), ...b.seuls.map(x => ({ n: x.id, l: [x], nom: x.titre, ouvrir: () => aller({ vue: "livre", id: x.id }) }))].filter(x => HAUTEURS[x.l[0].genre]).sort((x, y) => y.n - x.n), par = new Map(), r = [];
  for (const x of lots) { const g = x.l[0].genre + (x.l.length > 1 ? "+" : ""); par.has(g) ? par.get(g).push(x) : par.set(g, [x]); }
  for (let pris = 0, vides = 0; vides < par.size;) { vides = 0; for (const file of par.values()) {
    const lot = file.shift(); if (!lot) { vides++; continue; } const n = hasard(lot.nom), g = lot.l[0].genre, seul = lot.l.length === 1, w = seul ? 25 + n % 9 : g === "bd" ? 14 + n % 4 : 18 + n % 5, teinte = [];
    for (const x of lot.l) {
      if ((pris += w + 2) > largeur) return r;
      const e = h("button", { type: "button", class: "dos-livre" + (seul ? " debout" : ""), tabindex: "-1", "data-g": g, title: seul ? lot.nom : `${lot.nom}, ${x.numero}`, onclick: lot.ouvrir, style: `width:${w}px;height:${HAUTEURS[g] - n % 11}%` }, h("span", { translate: "no" }, seul ? lot.nom : x.numero)); teinte.push(e); r.push(e);
    }
    teinteDe(lot.l[0].image).then(t => { if (t) for (const e of teinte) { e.style.setProperty("--ct", t.t.toFixed(1)); e.style.setProperty("--ck", t.k.toFixed(3)); e.style.setProperty("--cl", (.36 + n % 5 * .045).toFixed(3)); } });
  } }
  return r;
}
function fin() {
  const lien = (nom, ou) => h("li", {}, typeof ou === "string" ? h("a", { href: ou, target: "_blank", rel: "noopener noreferrer" }, nom) : h("button", { type: "button", onclick: () => aller(ou) }, nom)), regler = partie => ({ vue: "reglages", partie });
  const colonne = (nom, ...l) => h("div", {}, h("h3", {}, nom), h("ul", {}, l.filter(Boolean))), deFace = (classe, signe, nom, ou) => h("a", { class: "de-face " + classe, href: ou, target: "_blank", rel: "noopener noreferrer" }, icone(signe), h("span", {}, nom));
  const rayon = h("div", { class: "rangee-dos", "aria-hidden": "true" }), chiffres = h("p", {});
  const e = h("footer", { class: "fin-accueil" }, h("div", { class: "planche" }, rayon, S.etat.soutien !== false && [deFace("etoile", "etoile", "Une étoile sur GitHub", DEPOT), deFace("cafe", "tasse", "Un café sur Ko-fi", "https://ko-fi.com/sovajri")]),
    h("div", { class: "sous-planche" }, h("div", { class: "enseigne-bas" }, h("div", {}, h("img", { src: fichier("logo.svg"), alt: "" }), h("b", { translate: "no" }, "Tomarr")), chiffres),
      colonne("Lire", lien("Bibliothèque", { vue: "collection" }), lien("Ma liste", { vue: "liste" }), lien("Téléchargés", { vue: "hors" })), colonne("Trouver", lien("Découvrir", { vue: "decouvrir" }), lien("Calendrier", { vue: "calendrier" }), lien("Demandes", { vue: "demandes" })),
      colonne("Régler", lien("Modifier l'accueil", regler("accueil")), lien("Apparence", regler("allure")), lien("Mes goûts", regler("gouts"))), admin() && colonne("Tomarr", lien(`Version ${S.etat.version}`, DEPOT + "/commits/main"), lien("Mode d'emploi", DEPOT + "#readme"), lien("Un problème ?", DEPOT + "/issues"))));
  enVue(e, () => lireCollection().then(b => { rayon.replaceChildren(...tranchesDe(b, rayon.clientWidth)); chiffres.textContent = [pluriel(b.livres.length, "livre"), b.series.length && pluriel(b.series.length, "série")].filter(Boolean).join(", "); }).catch(() => {}));
  return e;
}

/* ---------- l'accueil : tes sections, dans ton ordre ---------- */
function vueAccueil() {
  S.genre = "tout";
  const entree = seuil(), appel = h("div", { class: "appels" }), faites = new Map(), pied = fin();
  const attend = h("div", { class: "ossature", "aria-hidden": "true" }, h("i"), h("div", {}, h("b"), h("b"), h("b")), h("i"), h("div", { class: "piste grande" }, attente(9)));
  appels(appel); cadre("accueil", h("div", { class: "page" }, entree, appel, attend, pied)); couleur(null);
  const ecran = S.ecran;
  const dire = r => { const s = faites.get("suivi"), d = r.sections.suivi || {}; faites.get("neufs")?.route(d.route || 0); entree.dire({ ...r, reprendre: r.sections.reprendre, decider: s?.combien, arrives: s?.arrives, route: d.route }); };
  /* tout se pose dans le même geste : rien n'apparaît après coup en poussant le reste */
  function poser(r, quand) {
    attend.remove(); const l = r.plan.filter(x => x.vu); let apres = appel; appel.gouts(r.gouts); appel.porte(r.porte);
    for (const [id, e] of faites) if (!l.some(x => x.id === id)) { e.remove(); faites.delete(id); }
    for (const x of l) {
      let e = faites.get(x.id); if (!e) faites.set(x.id, e = fabriquer(x));
      if (apres.nextSibling !== e) apres.after(e); apres = e;
      try { x.id in r.sections ? e.maj(r.sections[x.id], quand) : e.relire?.(); } catch (y) { console.error(x.id, y); }  // une section qui flanche n'emporte pas les autres
    }
    dire(r);
  }
  let r = retrouver(); if (r) poser(r, 0);
  ecran.maj = async () => {
    let quand = performance.now(), n = window.tomarrAccueil && await window.tomarrAccueil; window.tomarrAccueil = null; if (n) quand = 0; else n = await api("accueil");
    r = n; fixe(() => poser(r, quand)); retenir(r);
    if (r.attend.length) { quand = performance.now(); const s = await api("accueil?seulement=" + r.attend.join()); r = { ...r, attend: [], sections: { ...r.sections, ...s.sections } }; fixe(() => poser(r, quand)); retenir(r); }
  };
  ecran.montrer = d => fixe(() => { faites.get("suivi")?.montrer(d); if (r) dire(r); });
  ecran.revenir = () => ecran.maj().catch(() => {});
  ecran.maj().catch(x => { attend.remove(); if (!r) appel.append(h("div", { class: "appel" }, h("p", {}, majuscule(x.message)), h("button", { type: "button", class: "bouton", onclick: vueAccueil }, "Réessayer"))); });
  lireEnvies().then(() => partout(e => e.maj?.())).catch(() => {});
  /* la bibliothèque entière se lit ensuite, sans que rien ne l'attende : la recherche et les fiches seront prêtes */
  (window.requestIdleCallback || (f => setTimeout(f, 1500)))(() => { lireCollection().catch(() => {}); lireLectures().catch(() => {}); }, { timeout: 4000 }); suivre();
}
vueAccueil.rafraichir = () => S.ecran?.vue === "accueil" ? S.ecran.maj?.().catch(() => {}) : null;
S.vues.accueil = vueAccueil;
