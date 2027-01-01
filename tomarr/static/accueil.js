import { LOC } from "./langue.js";
import { S, GENRES, lue, moi, admin, h, api, annoncer, majuscule, icone, couleur, cadre, aller, image, teinteDe, tirages, versGenre, oublierEcrans, partout, fixe, pluriel, enVue, lire, apprendre } from "./outils.js";
import { choixGenre, piste, sansFin, derouler } from "./etal.js";
import { lireEnvies, voirListe } from "./envies.js";
import { jourDe, nomSortie, ouvrirSortie, dansCombien } from "./calendrier.js";
import { livre, attente, lecture, ecarter, voulue, deChezToi, deTrop } from "./cartes.js";
import { carteIdee, nomIdee } from "./idee.js";
import { recevoir, repartir, tableau, toutRefuser, mienne } from "./demandes.js";
import { lireCollection, lireLectures, ouvrirSerie, nouveaute } from "./biblio.js";
import { lu, oublierRayon } from "./decouvrir.js";
import { repondreEntree, donnerLien } from "./compte.js";
import { queLire, direSesGouts } from "./quelire.js";
import { suivre } from "./telechargements.js";
import { visages } from "./communaute.js";

/* ---------- ce que l'accueil montrait la dernière fois : il se repeint avec, tout de suite, puis se met à jour sur place ---------- */
const PHOTO = "tomarr-accueil", FORME = 2; let derniere = null;
const qui = () => moi().nom || "";
function retrouver() { if (derniere?.qui === qui()) return derniere; try { const r = JSON.parse(localStorage.getItem(PHOTO)); return r?.forme === FORME && r.qui === qui() ? apprendre(r) : null; } catch { return null; } }
function retenir(r) { derniere = { ...r, forme: FORME, qui: qui(), le: Date.now() }; try { localStorage.setItem(PHOTO, JSON.stringify(derniere)); } catch { /* navigation privée, ou plus de place : on fera sans */ } }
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
  const b = h("button", { type: "button", class: "lien autres", "aria-label": "Autre chose", onclick: async () => {
    const vues = Math.max(1, Math.round((p.loin + p.clientWidth) / (p.scrollWidth / (p.children.length || 1)))); b.disabled = true;
    try { await f(Math.min(vues, p.children.length)); p.scrollLeft = p.loin = 0; } catch (x) { annoncer(majuscule(x.message), true); } b.disabled = false;
  } }, icone("recharger"), h("span", {}, "Autre chose"));
  return b;
}
/* la même réponse ne redessine rien */
const siNeuf = f => { let avant = ""; return (d, ...x) => { const c = JSON.stringify(d); if (c !== avant) { avant = c; f(d, ...x); } }; };
const versBiblio = tri => { if (tri) localStorage.setItem("tomarr-tri-biblio", tri); for (const c of ["filtre", "genre", "coin", "plus"]) sessionStorage.removeItem("tomarr-biblio-" + c); oublierEcrans("collection"); aller({ vue: "collection" }); };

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
  let l = []; const o = onglets("derniers", () => { p.scrollLeft = 0; peindre(); }), route = h("button", { type: "button", class: "etat-route", hidden: true, onclick: () => aller({ vue: "demandes", onglet: "route" }) }), voir = () => versBiblio("recent");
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
/* ce que lisent ceux qui se montrent, et que tu n'as pas ouvert */
function autour(x) {
  const { e, p } = section(x, { vers: () => aller({ vue: "communaute" }) });
  e.maj = siNeuf(l => { e.hidden = !l.length; derouler(p, l, y => deChezToi({ ...y, raison: [visages(y.gens), h("span", { translate: "no" }, y.gens.map(g => g.nom).join(", "))] })); }); return e;
}
function dates(x) {
  const l = h("ul", { class: "dates" }), voir = () => aller({ vue: "calendrier" }), { e, p } = section(x, { vers: voir, outils: [h("button", { type: "button", class: "lien", onclick: voir }, "Tout le calendrier")] }); p.replaceWith(l); e.querySelector(".fleches").remove();
  const peindre = siNeuf(({ s }) => l.replaceChildren(...s.map(y => { const d = new Date(y.date + "T12:00:00"), dans = dansCombien(y.date); return h("li", { "data-g": y.oeuvre.genre }, h("button", { type: "button", onclick: () => ouvrirSortie(y) }, h("time", { dateTime: y.date }, h("b", {}, String(d.getDate())), d.toLocaleDateString(LOC, { month: "short" })), h("span", { class: "vignette" }, image([y.image, y.oeuvre.image], y.titre, false, "timbre")), h("span", {}, h("b", {}, nomSortie(y)), (dans || y.sorte !== "serie") && h("small", {}, dans ? majuscule(dans) : y.mot)))); })));
  e.maj = s => { e.hidden = !s.length; peindre({ jour: jourDe(new Date()), s }); }; return e;
}
/* les séries à compléter : oui les demande, non les laisse ainsi pour de bon */
function manque(x) {
  const n = h("span", { class: "nombre" }), { e, p } = section(x, { classe: "rangee a-completer", outils: [n], vers: () => { sessionStorage.setItem("tomarr-biblio-filtre", "manque"); oublierEcrans("collection"); aller({ vue: "collection" }); } });
  let total = 0, geste = 0; const compter = l => { total = l; n.textContent = l; e.hidden = !l; };
  function carte(s) {
    const c = h("div", { class: "livre a-prendre", "data-g": s.genre }), partir = () => { c.remove(); compter(total - 1); };
    const oui = h("button", { type: "button", class: "bouton doux", onclick: async () => {
      oui.disabled = true;
      try { await api("demandes", "POST", { oeuvre: s.oeuvre, choix: "tout", numeros: s.manque, suivre: !!s.demande?.suivre, priorite: s.demande?.priorite ?? 1, suivre_auteurs: [] }); geste = performance.now(); partir(); lireCollection(true).catch(() => {}); annoncer(`${s.nom} : ${tirages(s.manque)} demandé${s.manque.length > 1 ? "s" : ""}`); S.vues.accueil.rafraichir(); } catch (y) { annoncer(majuscule(y.message), true); oui.disabled = false; }
    } }, "Demander");
    const non = h("button", { type: "button", class: "rond", title: "Laisser cette série ainsi", "aria-label": `Laisser ${s.nom} ainsi`, onclick: async () => {
      const suivante = c.nextSibling; geste = Infinity; partir();
      try { await ecarter("serie", s.genre, s.nom).finally(() => { geste = performance.now(); }); lireCollection(true).catch(() => {}); annoncer(`${s.nom} reste comme elle est`, false, ["Annuler", async () => { await ecarter("serie", s.genre, s.nom, false); lireCollection(true).catch(() => {}); p.insertBefore(c, suivante?.isConnected ? suivante : null); compter(total + 1); }]); } catch (y) { annoncer(majuscule(y.message), true); }
    } }, icone("croix"));
    c.append(h("button", { type: "button", class: "ouvrir", onclick: () => ouvrirSerie({ ...s, livres: [1] }) }, h("span", { class: "dos" }, image(s.image, s.nom, false, "petite", s.auteur), h("span", { class: "obi partie" }, s.manque.length > 1 ? [`Manque ${s.manque.length}`, deTrop(" tomes")] : `Manque ${tirages(s.manque)}`)), h("span", { class: "nom" }, s.nom), h("span", { class: "qui" }, tirages(s.manque))), h("div", { class: "choisir" }, oui, non));
    return c;
  }
  const montrer = siNeuf(r => { derouler(p, r.series, carte); compter(r.total); }); e.maj = (r, quand) => { if (!quand || quand > geste) montrer(r); }; return e;  // une réponse partie avant ton clic ne le connaît pas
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
    e.montrer(recevoir(d, quand, "part"));
  };
  return e;
}
/* ce qui vient des catalogues ne se demande qu'en approchant de l'écran */
function enApprochant(e, f) { const g = new IntersectionObserver(v => { if (v.some(x => x.isIntersecting)) { g.disconnect(); e.la = true; f(); } }, { rootMargin: "350px 0px" }); g.observe(e); }
/* une liste des catalogues, sans fin. Ce que tu as au complet n'y est pas */
function etaler(p, ident, l1, raison, bout) {
  const vus = new Set(), poser = q => q.oeuvres.filter(o => (raison || !o.complet) && voulue(o) && !vus.has(o.id) && vus.add(o.id)).map(o => livre({ ...o }, null, true)), l = poser(l1); let suite = l1.suite, page = 1, avance = null, moi_;
  const lire = () => { const x = avance || api(`rayon/${ident}?page=${page + 1}`); avance = null; return x; }, tot = () => { if (suite && !avance && p.sienne === moi_) { avance = lire(); avance.catch(() => {}); } };
  p.suite?.(); if (!l.length) return l;
  moi_ = sansFin(p, async () => { if (!suite) return null; const q = await lire(); page++; suite = q.suite; tot(); return poser(q); }, bout);
  p.addEventListener("scroll", tot, { passive: true, once: true });  // dès qu'on feuillette, la suite se prépare
  return l;
}
function choisis(x) {
  const o = onglets("choisis", () => { avant = ""; relire(); }, GENRES.slice(1).filter(y => lue(y[0]))), { e, p } = section(x, { outils: [o] }); let tour = 0, avant = "";
  e.querySelector(".fleches").before(autreChose(p, async vues => { await api("accueil/autre", "POST", { section: "choisis", vues, genre: o.g }); oublierRayon(/pourtoi|mix-toi/); await relire(); }));
  async function relire() {
    const n = ++tour, ident = "pourtoi" + (o.g && "-" + o.g); o.maj([]); let r; try { r = await lu("rayon/" + ident); } catch { if (n === tour && !avant) p.replaceChildren(h("p", { class: "vide" }, "Les conseils arrivent, repasse dans un instant.")); return; } if (n !== tour) return;
    const c = r.oeuvres.map(y => y.id).join(); if (c === avant && c) return; avant = c;
    fixe(() => { p.classList.toggle("carres", o.g === "audio"); const l = etaler(p, ident, r, true); p.replaceChildren(...(l.length ? l : [h("div", { class: "vide" }, h("p", {}, "Dis ce que tu as aimé, et les conseils viendront."), h("button", { type: "button", class: "bouton doux", onclick: direSesGouts }, icone("coeur"), "Choisir"))])); });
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
const FABRIQUES = { bacs, reprendre, idees, neufs, suivi, liste, comme, autour, dates, manque, choisis };
const fabriquer = x => (FABRIQUES[x.id] || (GENRES.some(g => g[0] === x.id) ? categorie : x.id.startsWith("rayon:") ? deDecouvrir : tiree))(x);

/* ---------- le seuil : qui tu es, le moment de la journée, et ce qui a changé depuis la dernière fois ---------- */
function seuil() {
  const H = new Date().getHours(), bonjour = H < 5 ? "Bonne nuit" : H < 18 ? "Bonjour" : "Bonsoir", nom = /^admin$/i.test(moi().nom || "") ? "" : moi().nom;
  const dit = h("p", { class: "seuil-dit" }), e = h("header", { class: "seuil" }, h("div", {}, h("h1", {}, bonjour, nom && h("span", {}, ` ${nom}`)), dit),
    h("time", { dateTime: new Date().toISOString().slice(0, 10) }, h("b", {}, String(new Date().getDate())), h("span", {}, new Date().toLocaleDateString(LOC, { weekday: "long" }), h("br"), new Date().toLocaleDateString(LOC, { month: "long" }))));
  const lien = (t, f) => h("button", { type: "button", class: "lien", onclick: f }, t);
  /* une seule chose, la plus utile ce matin-là, sur une seule ligne */
  e.dire = ({ nouveaux: n = 0, decider = 0, route = 0, arrives = 0, reprendre: r = [] }) => {
    const demandes = onglet => () => aller({ vue: "demandes", onglet });
    dit.replaceChildren(arrives ? lien(arrives > 1 ? `${arrives} demandes arrivées` : "Une demande arrivée", demandes("arrives")) : decider ? lien(decider > 1 ? `${decider} choix t'attendent` : "Un choix t'attend", demandes("decider"))
      : n ? lien(n > 1 ? `${n} nouveaux livres` : "Un nouveau livre", () => versBiblio("recent")) : route ? lien(route > 1 ? `${route} livres en route` : "Un livre en route", demandes("route"))
        : r[0] ? lien(["Reprendre ", h("span", { translate: "no" }, r[0].serie || r[0].titre)], () => r[0].nums?.length > 1 ? aller({ vue: "serie", dessin: r[0].dessin, nom: r[0].cle }) : lire(r[0].lire, r[0].genre)) : lien("Une envie de lecture ?", () => queLire().catch(y => annoncer(majuscule(y.message), true))));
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
    const foule = (r?.attente || []).length > 3;  /* au-delà de trois, la liste est dans « Personnes » */
    seuils.replaceChildren(...foule ? [h("div", { class: "appel en-ligne" }, icone("porte"), h("p", {}, `${r.attente.length} personnes voudraient entrer dans Tomarr.`), h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "reglages", partie: "personnes" }) }, "Voir"))] : (r?.attente || []).map(x => h("div", { class: "appel en-ligne" }, icone("porte"), h("p", {}, h("b", { translate: "no" }, x.nom), " voudrait entrer dans Tomarr."), b("Accepter", () => repondreEntree(x, true)), b("Refuser", () => repondreEntree(x, false), true))),
      ...(r?.oublis || []).map(x => h("div", { class: "appel en-ligne" }, icone("cle"), h("p", {}, h("b", { translate: "no" }, x.nom), " a perdu son mot de passe."), b("Donner un lien", () => donnerLien(x)))));
  };
  let e = null;
  place.gouts = oui => {
    if (!oui) { e?.remove(); e = null; return; } if (e) return;
    e = h("div", { class: "appel en-ligne" }, icone("coeur"), h("p", {}, "Dis ce que tu as aimé, Tomarr trouvera quoi te faire lire."), h("button", { type: "button", class: "bouton", onclick: direSesGouts }, "Choisir"), h("button", { type: "button", class: "rond", title: "Non merci", "aria-label": "Ne plus me le demander", onclick: () => { place.gouts(false); ecarter("astuce", "livre", "gouts").catch(() => {}); } }, icone("croix"))); place.append(e);
  };
}

/* ---------- tout en bas : le logo, ce qu'il y a ici, GitHub et Ko-fi ---------- */
function fin() {
  const site = (signe, nom, url) => h("a", { class: signe, href: url, target: "_blank", rel: "noopener noreferrer", title: nom, "aria-label": nom }, icone(signe)), chiffres = h("p", {});
  const e = h("footer", { class: "fin-accueil" }, h("div", { class: "livre-ouvert", "aria-hidden": "true" }, icone("tomarr")), chiffres,
    S.etat.soutien !== false && h("div", { class: "sites-tomarr" }, site("github", "Tomarr sur GitHub", "https://github.com/sovajri7/tomarr"), site("kofi", "Un café sur Ko-fi", "https://ko-fi.com/sovajri")));
  enVue(e, () => lireCollection().then(b => { chiffres.textContent = [pluriel(b.livres.length, "livre"), b.series.length && pluriel(b.series.length, "série")].filter(Boolean).join(" et "); }).catch(() => {}));
  return e;
}

/* ---------- l'accueil : tes sections, dans ton ordre ---------- */
/* ce qui arrive pour de vrai se met à jour sous tes yeux. Les conseils ne changent qu'à l'ouverture : au retour d'un livre, leur rangée est telle que tu l'as laissée */
const VIVES = ["reprendre", "neufs", "suivi", "liste", "dates", "manque"];
function vueAccueil() {
  S.genre = "tout";
  const entree = seuil(), appel = h("div", { class: "appels" }), faites = new Map(), pied = fin();
  const attend = h("div", { class: "ossature", "aria-hidden": "true" }, h("i"), h("div", {}, h("b"), h("b"), h("b")), h("i"), h("div", { class: "piste grande" }, attente(9)));
  appels(appel); cadre("accueil", h("div", { class: "page" }, entree, appel, attend, pied)); couleur(null);
  const ecran = S.ecran;
  const dire = r => { const s = faites.get("suivi"), d = r.sections.suivi || {}; faites.get("neufs")?.route(d.route || 0); entree.dire({ ...r, reprendre: r.sections.reprendre, decider: s?.combien, arrives: s?.arrives, route: d.route }); };
  /* tout se pose dans le même geste : rien n'apparaît après coup en poussant le reste */
  function poser(r, quand, { tout, vives } = {}) {
    attend.remove(); const l = r.plan.filter(x => x.vu); let apres = appel; appel.gouts(r.gouts); appel.porte(r.porte);
    for (const [id, e] of faites) if (!l.some(x => x.id === id)) { e.remove(); faites.delete(id); }
    for (const x of l) {
      let e = faites.get(x.id); if (!e) faites.set(x.id, e = fabriquer(x));
      if (apres.nextSibling !== e) apres.after(e); apres = e;
      const la = x.id in r.sections;
      if (!VIVES.includes(x.id)) {
        if (e.posee && !tout) continue;
        if (vives && la && (r.sections[x.id]?.length ?? !!r.sections[x.id]) || r.attend?.includes(x.id)) { const p = e.querySelector(".piste"); if (p && !p.firstChild) { p.replaceChildren(...attente(6)); e.hidden = false; } continue; }  // sa place est gardée : ce qui la remplira ne poussera rien
      }
      try { if (la) { e.posee = true; e.maj(r.sections[x.id], quand); } else if (e.relire) e.relire(); else if (e.maj && !e.posee) e.hidden = true; } catch (y) { console.error(x.id, y); }  // une section qui flanche n'emporte pas les autres
    }
    dire(r);
  }
  /* Les conseils changent d'une visite à l'autre, jamais sous les yeux. Ceux de la dernière fois ne se montrent que si les nouveaux tardent, et ils restent alors jusqu'à la prochaine visite. */
  let r = retrouver(), tard = 0;
  if (r) { const frais = Date.now() - (r.le || 0) < 6e5; poser(r, 0, { vives: !frais }); if (!frais) tard = setTimeout(() => fixe(() => poser(r, 0)), 500); }
  ecran.maj = async tout => {
    let quand = performance.now(), n = window.tomarrAccueil && await window.tomarrAccueil; window.tomarrAccueil = null; if (n) quand = 0; else n = await api("accueil");
    clearTimeout(tard); r = n; fixe(() => poser(r, quand, { tout })); retenir(r);
    if (r.attend.length) { quand = performance.now(); const s = await api("accueil?seulement=" + r.attend.join()); r = { ...r, attend: [], sections: { ...r.sections, ...s.sections } }; fixe(() => poser(r, quand, { tout })); retenir(r); }
  };
  ecran.montrer = d => fixe(() => { faites.get("suivi")?.montrer(d); if (r) dire(r); });
  ecran.revenir = () => ecran.maj().catch(() => {});
  ecran.maj().catch(x => { attend.remove(); if (!r) appel.append(h("div", { class: "appel" }, h("p", {}, majuscule(x.message)), h("button", { type: "button", class: "bouton", onclick: vueAccueil }, "Réessayer"))); });
  lireEnvies().then(() => partout(e => e.maj?.())).catch(() => {});
  /* la bibliothèque entière se lit ensuite, sans que rien ne l'attende : la recherche et les fiches seront prêtes */
  (window.requestIdleCallback || (f => setTimeout(f, 1500)))(() => { lireCollection().catch(() => {}); lireLectures().catch(() => {}); }, { timeout: 4000 }); suivre();
}
/* `tout` : les conseils aussi, depuis le début de leur rangée */
vueAccueil.rafraichir = tout => { if (S.ecran?.vue !== "accueil") return null; if (tout) S.ecran.noeud.querySelectorAll(".piste").forEach(p => { p.scrollLeft = 0; }); return S.ecran.maj?.(tout).catch(() => {}); };
S.vues.accueil = vueAccueil;
