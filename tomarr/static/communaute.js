import { LOC } from "./langue.js";
import { S, GENRES, racine, h, api, cadre, couleur, icone, image, majuscule, annoncer, aller, moi, num, pastille, teinteDe, jours, pluriel, mesure, oublierEcrans } from "./outils.js";
import { piste, derouler, attente, memesRangs } from "./etal.js";
import { deChezToi, avanceDe } from "./cartes.js";
import { bacListe } from "./liste.js";
import { vueProfil } from "./profil.js";

/* ---------- la communauté : ce que lisent et aiment les personnes d'ici. N'y a son nom que qui l'a voulu ---------- */
const tete = (p, classe) => pastille(p.nom, classe, p.photo), versLui = p => aller(p.id === moi().id ? { vue: "profil" } : { vue: "communaute", qui: p.id });
const toiOu = p => p.id === moi().id ? "Toi" : p.nom;
/* montrer ses lectures, ou les reprendre pour soi. La page d'après le sait déjà */
export async function rendrePublic(oui) {
  await api("moi", "PATCH", { public: oui }); if (S.etat.moi) S.etat.moi.public = oui; S.etat.choisir = false;
  annoncer(oui ? "Tes lectures se voient dans Communauté" : "Tes lectures restent à toi");
}
/* la question de l'arrivée : on n'entre pas sans avoir choisi, et rien n'est choisi d'avance */
export function demanderPublic(suite) {
  const mot = h("p", { class: "dit ko", role: "alert" }), titre = h("h1", { tabindex: "-1" }, "Tu montres tes lectures ?"), piles = [h("span", { class: "ses-livres" }), h("span", { class: "ses-livres retournes" })], boutons = [];
  const choix = (oui, nom, dit) => { const b = h("button", { type: "button", class: "choix-public", onclick: async () => {
    boutons.forEach(x => { x.disabled = true; }); mot.textContent = "";
    try { await rendrePublic(oui); await suite(); } catch (x) { mot.textContent = majuscule(x.message); boutons.forEach(y => { y.disabled = false; }); }
  } }, h("span", { class: "choix-dessin", "aria-hidden": "true" }, oui ? tete({ ...moi(), photo: S.etat.photos?.[moi().nom] }, "grande") : h("i", { class: "pastille grande personne" }, icone("masquer")), piles[oui ? 0 : 1]), h("b", {}, nom), h("small", {}, dit)); boutons.push(b); return b; };
  racine.replaceChildren(h("main", { class: "question-public" }, h("div", {}, titre, h("p", {}, "Dans Communauté, on voit ce que lisent ceux qui le veulent bien."),
    h("div", { class: "deux-choix" }, choix(true, "Les montrer", "Ce que tu lis, tes notes et tes coups de cœur, pour ceux qui ont un compte ici."), choix(false, "Les garder pour moi", "Rien n'apparaît à ton nom.")), mot, h("p", { class: "dit" }, "Tu peux changer d'avis quand tu veux, dans ton profil."))));
  titre.focus({ preventScroll: true });
  const poser = l => { piles[0].replaceChildren(...l.map(i => i ? h("span", {}, image(i, "", false, "petite")) : h("i"))); piles[1].replaceChildren(h("i"), h("i"), h("i")); }; poser([0, 0, 0]);
  api("communaute/choix").then(r => { if (r.images.length) poser(r.images); }).catch(() => {});  // sans couvertures, la question se pose quand même
}
/* une rangée : son titre, ses onglets, ses flèches */
function rangee(signe, titre, l, carte, outils) {
  const { p, e: fleches } = piste(), e = h("section", { class: "rangee", "aria-label": titre }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone(signe), h("span", {}, titre))), outils, fleches), p);
  e.poser = l => { p.scrollLeft = 0; derouler(p, l, carte); }; e.poser(l); return e;
}
/* une lecture d'en ce moment : le livre, et qui le tient */
export function moment(x, p) {
  const tome = x.serie && x.numero !== null, nom = tome ? x.serie : x.titre;
  const e = h("div", { class: "lecture de-lui" }, h("span", { class: "vignette" }, image(x.image, x.titre, true, "petite", x.auteur)), h("div", { class: "lecture-dit" },
    p && h("button", { type: "button", class: "qui-lit", onclick: () => versLui(p) }, tete(p, "mini"), h("span", { translate: p.id === moi().id ? null : "no" }, toiOu(p))),
    h("button", { type: "button", class: "lecture-ouvre", onclick: () => aller({ vue: "livre", id: x.id }) }, h("b", { class: /\S{13}/.test(nom) ? "long" : null, translate: "no" }, nom)), h("span", {}, tome ? `${mesure(x.titre)} ${num(x.numero)}` : x.auteur),
    x.fini ? h("em", {}, "Terminé") : h("span", { class: "avancement" }, avanceDe(x.avance), `${x.avance} %`), h("small", {}, majuscule(jours(x.quand)))));
  teinteDe(x.image).then(c => { if (c) { e.style.setProperty("--ct", c.t.toFixed(1)); e.style.setProperty("--ck", c.k.toFixed(3)); } }); return e;
}
/* des visages qui se chevauchent */
export const visages = l => h("span", { class: "tetes" }, l.map(p => h("span", { title: toiOu(p) }, tete(p, "mini"))));
/* sur la page d'un livre : qui d'autre l'a lu ici, et leur note */
export function luIci({ gens, n, note }) {
  const reste = n - gens.length, l = gens.map(p => h("button", { type: "button", class: "lien", translate: "no", onclick: () => versLui(p) }, p.nom)); if (reste > 0) l.push(gens.length ? pluriel(reste, "autre") : pluriel(reste, "personne"));
  return h("p", { class: "lu-ici" }, gens.length > 0 ? visages(gens) : icone("foule"), h("span", {}, "Lu ici par ", l.flatMap((x, k) => [k && (k === l.length - 1 ? " et " : ", "), x].filter(Boolean))), note && etoile(note));
}
export const etoile = v => h("span", { class: "note-de" }, icone("etoile"), num(v));

/* ---------- la page ---------- */
let periode = "";
const PERIODES = [["mois", "Ce mois-ci"], ["an", "Cette année"], ["tout", "Depuis toujours"]];
async function vueCommunaute(e) {
  if (e.qui) return vueProfil(e);
  const droite = h("div", { class: "a-moi" }), sortes = h("div", { class: "sortes", role: "group", "aria-label": "Quelle catégorie ?", hidden: true }), corps = h("div", { class: "corps-communaute" }, h("div", { class: "piste" }, attente(8)));
  const j = cadre("communaute", h("div", { class: "page" }, h("div", { class: "titre" }, h("h1", {}, "Communauté"), droite), sortes, corps)), ecran = S.ecran; couleur(null); let r, g = "";
  let vu = ""; const relire = async () => { const n = await api("communaute"), c = JSON.stringify(n); if (S.ecran !== ecran || c === vu) return; vu = c; r = n; memesRangs(corps, peindre); };
  const publier = (oui = true) => async v => { const b = v.currentTarget; b.disabled = true; try { await rendrePublic(oui); await relire(); } catch (x) { annoncer(majuscule(x.message), true); b.disabled = false; } };
  function peindre() {
    const par = new Map([...r.gens, r.moi].map(p => [p.id, p])), tous = [r.moment, ...Object.values(r.lus), r.notes, r.aimes].flat(), la = GENRES.slice(1).filter(([id]) => tous.some(x => x.genre === id)); if (!la.some(x => x[0] === g)) g = "";
    const garder = l => l.filter(x => !g || x.genre === g);
    droite.replaceChildren(...(r.public ? [h("button", { type: "button", class: "bouton doux", onclick: () => versLui(r.moi) }, tete(r.moi, "mini"), "Mon profil")] : r.inviter ? [] : [h("button", { type: "button", class: "bouton doux", onclick: publier() }, icone("foule"), "Montrer mes lectures")]));
    sortes.hidden = la.length < 2; sortes.replaceChildren(...[["", "Tout"], ...la].map(([id, t]) => h("button", { type: "button", "data-g": id, "data-id": id, "aria-pressed": String(id === g), onclick: () => { g = id; peindre(); } }, id && icone(id), t)));
    /* une couverture, et les visages de ceux qui l'ont lue */
    const avec = (dit, tot) => x => deChezToi({ ...x, raison: [x.gens.length > 0 && visages(x.gens.map(i => par.get(i)).filter(Boolean)), dit(x)] });
    const lecteurs = avec(x => pluriel(x.n, "lecteur")), lus = garder(r.lus[periode] || []), ouvertes = PERIODES.filter(([id], k) => garder(r.lus[id]).length && (!k || garder(r.lus[id]).length !== garder(r.lus[PERIODES[k - 1][0]]).length));
    const p = ouvertes.some(o => o[0] === periode) ? periode : ouvertes[0]?.[0], onglets = ouvertes.length > 1 && h("div", { class: "onglets", role: "group", "aria-label": "Sur quelle période ?" }, ouvertes.map(([id, n]) => h("button", { type: "button", "aria-pressed": String(id === p), onclick: () => { periode = id; peindre(); } }, n)));
    const encours = garder(r.moment), notes = garder(r.notes), aimes = garder(r.aimes);
    const listes = r.listes.filter(x => !g || x.genres.includes(g));
    const l = [r.inviter && invite(), !g && r.gens.length > 0 && lecteurs_(r.gens), listes.length > 0 && partagees(listes, par), !r.inviter && !tous.length && h("div", { class: "vide" }, h("h2", {}, r.gens.length ? "Rien d'ouvert pour l'instant" : "Personne ne montre encore ses lectures"), !r.gens.length && h("p", {}, "Montre les tiennes : les autres suivront.")), encours.length && (() => { const { p: q, e: f } = piste("lectures"); derouler(q, encours, x => moment(x, par.get(x.qui)), null, 12); return h("section", { class: "a-lire", "aria-label": "En ce moment" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("lecture"), "En ce moment")), f), q); })(),
      p && rangee("courbe", "Les plus lus", garder(r.lus[p]), lecteurs, onglets), notes.length && rangee("etoile", "Les mieux notés", notes, avec(x => etoile(x.note))), aimes.length && rangee("coeur", "Coups de cœur", aimes, avec(x => x.n > 1 ? pluriel(x.n, "personne") : "")),
      !g && serveur(r.serveur)];
    corps.replaceChildren(...l.filter(Boolean));
  }
  /* qui n'a pas encore répondu à la question de l'arrivée la retrouve ici */
  function invite() {
    const e = h("section", { class: "se-montrer" }, tete(r.moi, "grande"), h("div", {}, h("h2", {}, "Montre ce que tu lis"), h("p", {}, "Tes lectures, tes notes et tes coups de cœur, pour ceux qui ont un compte ici.")),
      h("div", { class: "pied" }, h("button", { type: "button", class: "bouton", onclick: publier() }, "Les montrer"), h("button", { type: "button", class: "bouton doux", onclick: publier(false) }, "Les garder pour moi")));
    return e;
  }
  ecran.revenir = () => relire().catch(() => {});
  try { await relire(); } catch (x) { if (j === S.jeton) corps.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); }
}
/* ceux qui se montrent, en tête de page : un visage, et l'on est chez eux */
function lecteurs_(gens) {
  const { p, e } = piste("lecteurs"); derouler(p, gens, lui, null, 12);
  return h("section", { class: "rangee", "aria-label": "Les lecteurs" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("foule"), "Les lecteurs")), e), p);
}
function partagees(l, par) {
  const { p, e } = piste("bacs listes"); derouler(p, l, x => bacListe(x, { qui: par.get(x.qui) || moi(), mienne: x.qui === moi().id }), null, 12);
  return h("section", { class: "rangee", "aria-label": "Listes partagées" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("signet"), "Listes partagées")), e), p);
}
const faits = (p, combien = 4) => [p.encours && `${p.encours} en cours`, p.lus && pluriel(p.lus, "terminé"), p.notes && pluriel(p.notes, "note"), p.aimes && pluriel(p.aimes, "coup de cœur", "coups de cœur"), p.listes && pluriel(p.listes, "liste")].filter(Boolean).slice(0, combien).join(", ") || "Rien d'ouvert pour l'instant";
const lui = p => h("button", { type: "button", class: "lui", onclick: () => versLui(p) }, tete(p, "grande"), h("span", {}, h("b", { translate: p.id === moi().id ? null : "no" }, toiOu(p)), h("small", p.mot && { translate: "no" }, p.mot || faits(p, 2))), h("span", { class: "ses-livres", "aria-hidden": "true" }, p.images.map(i => h("span", {}, image(i, "", false, "mini")))));

/* des livres vus par la tranche, à la couleur de leur catégorie */
export function dosDe(genres) {
  let graine = 7; const hasard = () => (graine = graine * 16807 % 2147483647) / 2147483647;
  return h("div", { class: "dos-serveur" + (genres.length < 60 ? " peu" : ""), "aria-hidden": "true" }, genres.map(g => h("i", { "data-g": g, style: `height:${(58 + 40 * hasard()).toFixed(0)}%;flex-grow:${(.7 + .9 * hasard()).toFixed(2)};--o:${(.72 + .28 * hasard()).toFixed(2)}` })));
}
/* ---------- le serveur : une étagère où chaque dos compte pour quelques livres, à la couleur de sa catégorie ---------- */
function serveur(s) {
  if (!s.livres) return null; const noms = Object.fromEntries(GENRES), LARGE = 120, dos = s.rayons.flatMap(y => Array(Math.max(1, Math.round(LARGE * y.livres / s.livres))).fill(y.genre));
  const voir = y => () => { for (const c of ["filtre", "coin", "plus"]) sessionStorage.removeItem("tomarr-biblio-" + c); sessionStorage.setItem("tomarr-biblio-genre", y.genre); oublierEcrans("collection"); aller({ vue: "collection" }); };
  return h("section", { class: "le-serveur", "aria-label": "Sur le serveur" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("etagere"), "Sur le serveur"))),
    h("p", { class: "dit" }, [pluriel(s.livres, "livre"), s.series && pluriel(s.series, "série"), s.pages > 999 && pluriel(s.pages, "page"), s.neufs > 0 && pluriel(s.neufs, "arrivé ce mois-ci", "arrivés ce mois-ci")].filter(Boolean).join(", ")),
    dosDe(dos),
    h("div", { class: "rayons-serveur" }, s.rayons.map(y => h("button", { type: "button", "data-g": y.genre, onclick: voir(y) }, icone(y.genre), h("span", {}, h("b", {}, noms[y.genre]), h("small", {}, [y.livres.toLocaleString(LOC), y.series > 0 && pluriel(y.series, "série")].filter(Boolean).join(", ")))))));
}

S.vues.communaute = vueCommunaute;
