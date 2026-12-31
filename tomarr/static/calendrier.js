import { LOC } from "./langue.js";
import { S, NOMS, GENRES, doux, h, api, cadre, couleur, icone, image, num, majuscule, aller, pluriel, lue } from "./outils.js";
import { livre } from "./cartes.js";
import { piste } from "./etal.js";
import { ronds, suivreEnvies } from "./envies.js";
import { demander } from "./demander.js";

/* ---------- ce qui sort : gardé dix minutes, relu quand les goûts changent. Toutes les sorties pèsent six fois plus que les tiennes : elles ne partent que si on les demande ---------- */
let gardes = {}, vieux = null;  // `vieux` : la dernière réponse. La page s'ouvre dessus, et se met à jour ensuite
export const oublierCalendrier = tout => { gardes = {}; if (tout === true) vieux = null; };
function lireCalendrier(tout) {
  const k = tout ? "tout" : "toi"; if (gardes[k]?.quand > Date.now() - 6e5) return gardes[k].p;
  const p = api("calendrier" + (tout ? "?tout=true" : "")).then(r => vieux = { ...r, tout }, x => { if (gardes[k]?.p === p) delete gardes[k]; throw x; });
  gardes[k] = { p, quand: Date.now() }; return p;
}
suivreEnvies(() => oublierCalendrier());
export const jourDe = d => { const n = new Date(d.getFullYear(), d.getMonth(), d.getDate(), 12); return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, "0")}-${String(n.getDate()).padStart(2, "0")}`; };
const enDate = t => new Date(t + "T12:00:00"), dit = (t, o) => enDate(t).toLocaleDateString(LOC, o);
export function dansCombien(t) {
  const j = Math.round((enDate(t) - enDate(jourDe(new Date()))) / 864e5);
  return j === 0 ? "aujourd'hui" : j === 1 ? "demain" : j === -1 ? "hier" : j > 0 && j < 7 ? `dans ${j} jours` : "";
}
export const nomSortie = x => x.fin ? `${x.titre}, T${num(x.numero)} à T${num(x.fin)}` : x.numero !== null && x.numero !== undefined ? `${x.titre} T${num(x.numero)}` : x.titre;
/* un tome annoncé mène à sa série : c'est elle qu'on suit, qu'on aime et qu'on demande */
const entiere = x => { x.o ||= x.numero !== null && x.oeuvre.serie && !x.oeuvre.est_serie ? { ...x.oeuvre, est_serie: true, titre: x.oeuvre.serie, numero: null } : x.oeuvre; return x.o; };
export const ouvrirSortie = x => aller({ vue: "fiche", oeuvre: entiere(x), numero: x.numero });

/* ---------- le calendrier : le mois tient dans un coin et reste en vue, les couvertures prennent la place et défilent jour après jour ---------- */
const VUES = [["toi", "Pour toi", x => x.sorte !== "autre"], ["serie", "Tes séries", x => x.sorte === "serie"], ["auteur", "Tes auteurs", x => x.sorte === "auteur"], ["gout", "Dans tes goûts", x => x.sorte === "gout"], ["tout", "Toutes les sorties", () => true]];
async function vueCalendrier() {
  const onglets = h("div", { class: "onglets", role: "group", "aria-label": "Quelles sorties ?" }), sortes = h("div", { class: "sortes", role: "group", "aria-label": "Quelle catégorie ?" }), grille = h("div", { class: "mois" }), agenda = h("div", { class: "agenda" }), nom = h("h2", { "aria-live": "polite" }), idees = h("div", { class: "conseils" }), fin = h("div", { class: "mur-pied" });
  const aujourdhui = jourDe(new Date()), ceMois = aujourdhui.slice(0, 7), dire = m => majuscule(enDate(m + "-01").toLocaleDateString(LOC, { month: "long", year: "numeric" }));
  const partir = m => { seul = false; mois = m; jour = ""; passe = false; peindre(); if (scrollY > 160) scrollTo({ top: 0 }); }, decale = s => { const d = enDate(mois + "-15"); d.setMonth(d.getMonth() + s); return jourDe(d).slice(0, 7); };
  const fleche = (s, t) => h("button", { type: "button", class: "fleche", "aria-label": t, onclick: () => partir(decale(s)) }, icone(s < 0 ? "gauche" : "droite")), avant = fleche(-1, "Mois précédent"), apres = fleche(1, "Mois suivant");
  const auj = h("button", { type: "button", class: "bouton doux", onclick: () => partir(ceMois) }, "Aujourd'hui");
  const j = cadre("calendrier", h("div", { class: "page" }, h("div", { class: "titre" }, h("h1", {}, "Calendrier")), sortes, h("div", { class: "tetiere" }, onglets), h("div", { class: "planning" }, h("div", { class: "coin-mois" }, h("div", { class: "mois-choix" }, nom, auj, avant, apres), grille), h("div", {}, agenda, fin)), idees)); couleur(null);
  let mois = ceMois, seul = true, jour = "", passe = false, v = sessionStorage.getItem("tomarr-cal") || "toi", g = "", l = [], autres = {}, entier = false, pret = false, reste = [], parJour = new Map(); if (!VUES.some(x => x[0] === v)) v = "toi";
  /* ce qui distingue une sortie d'une autre, et ce qui peut changer sur sa ligne */
  const lignes = new Map(), cleDe = x => [x.date, x.titre, x.numero].join("|"), etatDe = x => [x.eu, x.oeuvre.demande?.id, x.oeuvre.aime, x.oeuvre.liste].join("|");
  function ligne(x) {
    const o = entiere(x), fait = !!o.demande?.id, e = h("li", { class: "sortie", "data-g": o.genre, "data-sorte": x.sorte }), refaire = () => e.replaceWith(ligne(x)); lignes.set(cleDe(x), { e, etat: etatDe(x) });
    const agir = !x.eu && h("button", { type: "button", class: "rond" + (fait ? " oui" : ""), title: fait ? "Demandé, modifier" : "Demander", "aria-label": `${fait ? "Demandé, modifier" : "Demander"} : ${nomSortie(x)}`, onclick: () => demander(o, { numero: x.numero, apres: refaire }) }, icone(fait ? "coche" : "plus"));
    e.append(h("button", { type: "button", class: "sortie-quoi", onclick: () => ouvrirSortie(x) }, h("span", { class: "vignette" + (o.genre === "audio" ? " carree" : "") }, image([x.image, o.image], x.titre, false, "petite", o.auteurs[0])), h("span", {}, h("b", {}, nomSortie(x)), h("small", {}, x.eu ? "Dans ta bibliothèque" : x.mot || o.auteurs.slice(0, 2).join(", ") || NOMS[o.genre]), x.date <= aujourdhui && !x.eu && h("small", { class: "sorti" }, "Déjà sorti"))), h("span", { class: "gestes-ligne" }, agir, ronds({ o }, refaire)));
    return e;
  }
  /* les jours arrivent par paquets, mois après mois */
  let dernier = "";
  function poser() {
    for (let n = 0; reste.length && n < 24;) {
      const d = reste.shift(), s = parJour.get(d), m = d.slice(0, 7); if (!s) continue; n += s.length;
      if (m !== dernier && (dernier || m !== mois)) agenda.append(h("h2", { class: "agenda-mois" }, dire(m))); dernier = m;
      const e = h("section", { "data-jour": d, class: d < aujourdhui ? "passe" : "" }, h("h3", {}, majuscule(dit(d, { weekday: "long", day: "numeric", month: "long" })), dansCombien(d) && h("small", {}, dansCombien(d))), h("ul", {}, s.map(ligne)));
      agenda.append(e); suiveur.observe(e);
    }
    guetteur.unobserve(fin); if (reste.length) guetteur.observe(fin);
  }
  const guetteur = new IntersectionObserver(x => x.some(y => y.isIntersecting) && poser(), { rootMargin: "1200px 0px" });
  /* le petit mois suit ce qu'on regarde */
  const suiveur = new IntersectionObserver(x => { const vu = x.filter(y => y.isIntersecting).map(y => y.target.dataset.jour).sort()[0]; if (vu && scrollY > 60 && vu.slice(0, 7) !== mois) { seul = false; mois = vu.slice(0, 7); peindreMois(); } }, { rootMargin: "-90px 0px -65% 0px" });
  function choisir(d) {
    jour = d; if (d < aujourdhui && !passe && !agenda.querySelector(`[data-jour="${d}"]`)) { passe = true; peindre(); }
    while (reste.length && reste[0] <= d) poser();
    grille.querySelectorAll("[data-jour]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.jour === d)));
    agenda.querySelector(`[data-jour="${d}"]`)?.scrollIntoView({ block: "start", behavior: doux.matches ? "auto" : "smooth" });
  }
  const semaine = () => [1, 2, 3, 4, 5, 6, 7].map(n => h("span", { class: "semaine", "aria-hidden": "true" }, dit(`2024-01-0${n}`, { weekday: "short" })));  // le 1er janvier 2024 était un lundi
  function peindreMois() {
    const [A, M] = [+mois.slice(0, 4), +mois.slice(5) - 1], bornes = l.length ? [l[0].date.slice(0, 7), l[l.length - 1].date.slice(0, 7)] : [mois, mois];
    nom.textContent = dire(mois); avant.disabled = mois <= bornes[0]; apres.disabled = mois >= bornes[1]; auj.hidden = mois === ceMois;
    const n = new Date(A, M + 1, 0).getDate(), vide = (new Date(A, M, 1).getDay() + 6) % 7;
    grille.replaceChildren(...semaine(), ...Array.from({ length: vide }, () => h("i")), ...Array.from({ length: n }, (_, k) => {
      const d = `${mois}-${String(k + 1).padStart(2, "0")}`, s = parJour.get(d) || [], classe = "jour" + (d === aujourdhui ? " auj" : d < aujourdhui ? " passe" : "");
      return s.length ? h("button", { type: "button", class: classe + " plein", "data-jour": d, "aria-pressed": String(d === jour), "aria-label": `${dit(d, { weekday: "long", day: "numeric", month: "long" })} : ${pluriel(s.length, "sortie")}`, onclick: () => choisir(d) }, h("b", {}, String(k + 1)), h("span", { class: "pile", style: `--n:${Math.min(3, s.length)}` }, s.slice(0, 3).map(x => h("span", { "data-g": x.oeuvre.genre }, image([x.image, x.oeuvre.image], x.titre, false, "mini")))), s.length > 3 && h("em", {}, `+${s.length - 3}`)) : h("span", { class: classe }, h("b", {}, String(k + 1)));
    }));
  }
  const duGenre = () => l.filter(x => !g || x.oeuvre.genre === g), venir = x => x.date >= aujourdhui, enPlus = () => entier ? 0 : Object.entries(autres).reduce((n, [k, x]) => n + (!g || k === g ? x : 0), 0);
  function ranger() { parJour = new Map(); for (const x of duGenre().filter(VUES.find(y => y[0] === v)[2])) parJour.has(x.date) ? parJour.get(x.date).push(x) : parJour.set(x.date, [x]); }
  function peindreOnglets(attend) {
    const l_ = duGenre(); onglets.replaceChildren(...VUES.map(([id, t, f]) => { const n = l_.filter(x => venir(x) && f(x)).length + (id === "tout" ? enPlus() : 0); return h("button", { type: "button", "aria-pressed": String(id === v), onclick: () => voir(id) }, t, attend ? h("small", { class: "vague", "aria-hidden": "true" }, "00") : n > 0 && h("small", {}, String(n))); }));
  }
  function peindreSortes(la) {
    sortes.hidden = la.length < 2;
    sortes.replaceChildren(...[["", "Tout"], ...la].map(([id, t]) => h("button", { type: "button", "data-g": id, "data-id": id, "aria-pressed": String(id === g), onclick: () => { g = id; jour = ""; if (l.length) peindre(); } }, id && icone(id), t)));
  }
  const voir = id => { v = id; try { sessionStorage.setItem("tomarr-cal", v); } catch { /* navigation privée */ } jour = ""; if (v === "tout" && !entier) { attendre(); lire().catch(rater); } else if (l.length) peindre(); };
  /* avant la réponse : la page a déjà sa forme, rien ne se pousse quand les dates arrivent */
  const connues = () => { const defaut = GENRES.slice(1).map(x => x[0]).filter(x => x !== "webtoon" && lue(x)); try { return JSON.parse(localStorage.getItem("tomarr-cal-genres")) || defaut; } catch { return defaut; } };
  function attendre() {
    const la = connues(); peindreOnglets(!l.length); if (!l.length) { peindreSortes(GENRES.filter(([id]) => la.includes(id))); nom.replaceChildren(h("span", { class: "trait" })); auj.hidden = avant.disabled = apres.disabled = true; grille.replaceChildren(...semaine(), ...Array.from({ length: 35 }, () => h("span", { class: "jour" }))); }
    suiveur.disconnect(); guetteur.disconnect(); reste = []; agenda.setAttribute("aria-busy", "true");
    agenda.replaceChildren(h("section", {}, h("h3", {}, h("span", { class: "trait" })), h("ul", {}, Array.from({ length: 12 }, () => h("li", { class: "sortie creuse" })))));
  }
  const rater = x => { if (j !== S.jeton) return; agenda.removeAttribute("aria-busy"); agenda.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); };
  function peindre() {
    const parGenre = duGenre(), la = GENRES.filter(([id]) => autres[id] || l.some(x => x.oeuvre.genre === id));
    peindreOnglets(); peindreSortes(la); try { localStorage.setItem("tomarr-cal-genres", JSON.stringify(la.map(x => x[0]))); } catch { /* navigation privée */ }
    lignes.clear(); ranger(); agenda.removeAttribute("aria-busy");
    /* plus rien ce mois-ci : on s'ouvre sur le premier mois qui a une sortie, tant qu'on n'en a pas choisi un */
    if (seul) mois = [...parJour.keys()].filter(d => d >= aujourdhui).sort()[0]?.slice(0, 7) || ceMois;
    peindreMois(); suiveur.disconnect(); guetteur.disconnect(); dernier = "";
    const jours = [...parJour.keys()].sort().filter(d => d >= mois), anciens = mois === ceMois ? jours.filter(d => d < aujourdhui) : [];
    reste = anciens.length && !passe ? jours.slice(anciens.length) : jours;
    const combien = anciens.reduce((n, d) => n + parJour.get(d).length, 0);
    agenda.replaceChildren(...(combien && !passe ? [h("button", { type: "button", class: "lien deja-sortis", onclick: () => { passe = true; peindre(); } }, combien > 1 ? `Voir les ${combien} livres sortis plus tôt ce mois-ci` : "Voir le livre sorti plus tôt ce mois-ci")] : []));
    if (reste.length) return poser();
    const dAutres = parGenre.filter(x => x.date >= mois && venir(x)).length + enPlus();
    agenda.append(h("div", { class: "vide" }, h("p", {}, !pret ? "Tomarr relève les sorties des éditeurs. La liste se remplit au fil de la journée." : `Rien ${v === "toi" ? "pour toi" : "ici"} à partir de ${enDate(mois + "-01").toLocaleDateString(LOC, { month: "long" })}.`), dAutres > 0 && v !== "tout" && h("button", { type: "button", class: "bouton doux", onclick: () => voir("tout") }, dAutres > 1 ? `Voir les ${dAutres} autres sorties` : "Voir l'autre sortie")));
  }
  /* les mêmes sorties : seules les lignes qui ont changé se redessinent, et la page garde sa place */
  let empreinte = null, montre; const montree = new Promise(ok => { montre = ok; });
  function recevoir(r) {
    const e = r.sorties.map(cleDe).join(), memes = e === empreinte; if (!memes && empreinte !== null && scrollY > 300 && !agenda.hasAttribute("aria-busy")) return;  // on est en train de lire plus bas : la suite attendra la prochaine visite
    empreinte = e; l = r.sorties; autres = r.autres || {}; entier = r.tout; pret = r.releve;
    if (memes && !agenda.hasAttribute("aria-busy")) { ranger(); for (const x of l) { const y = lignes.get(cleDe(x)); if (y && y.etat !== etatDe(x)) y.e.replaceWith(ligne(x)); } } else peindre();
    montre();
  }
  const lire = async () => { const r = await lireCalendrier(v === "tout"); if (j === S.jeton && (r.tout || v !== "tout")) recevoir(r); };
  S.ecran.revenir = () => lire().catch(() => {});
  if (vieux && (vieux.tout || v !== "tout")) recevoir(vieux); else attendre();
  lire().catch(x => { montre(); if (empreinte === null) rater(x); });
  /* sous les dates : de quoi lire tout de suite, d'après ce que tu lis */
  for (const [id, titre] of [["pourtoi", "À lire en attendant"], ["auteurs", "De tes auteurs"]]) {
    const place = h("div"); idees.append(place);
    Promise.all([api("rayon/" + id), montree]).then(([r]) => {
      const q = r.oeuvres.filter(o => !o.complet && o.image).slice(0, 24); if (q.length < 4 || j !== S.jeton && S.ecran?.vue !== "calendrier") return;
      const { p, e: fleches } = piste(); p.append(...q.map(o => livre({ ...o }, null, true))); place.replaceWith(h("section", { class: "rangee" }, h("div", { class: "rangee-tete" }, h("h2", {}, titre || r.titre), fleches), p));
    }).catch(() => {});
  }
}
S.vues.calendrier = vueCalendrier;
