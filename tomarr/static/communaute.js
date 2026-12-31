import { S, GENRES, racine, h, api, cadre, couleur, icone, image, majuscule, annoncer, aller, moi, num, pastille, teinteDe, jours, pluriel, mesure, retour, oublierEcrans } from "./outils.js";
import { piste, derouler, attente, memesRangs } from "./etal.js";
import { deChezToi, avanceDe, mur } from "./cartes.js";
import { bascule } from "./compte.js";

/* ---------- la communauté : ce que lisent et aiment les personnes d'ici. N'y a son nom que qui l'a voulu ---------- */
const tete = (p, classe) => pastille(p.nom, classe, p.photo), versLui = p => aller({ vue: "communaute", qui: p.id });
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
    h("div", { class: "deux-choix" }, choix(true, "Les montrer", "Ce que tu lis, tes notes et tes coups de cœur, pour ceux qui ont un compte ici."), choix(false, "Les garder pour moi", "Rien n'apparaît à ton nom.")), mot, h("p", { class: "dit" }, "Tu peux changer d'avis quand tu veux, dans Mon compte."))));
  titre.focus({ preventScroll: true });
  const poser = l => { piles[0].replaceChildren(...l.map(i => i ? image(i, "", false, "petite") : h("i"))); piles[1].replaceChildren(h("i"), h("i"), h("i")); }; poser([0, 0, 0]);
  api("communaute/choix").then(r => { if (r.images.length) poser(r.images); }).catch(() => {});  // sans couvertures, la question se pose quand même
}
/* une rangée : son titre, ses onglets, ses flèches */
function rangee(signe, titre, l, carte, outils) {
  const { p, e: fleches } = piste(), e = h("section", { class: "rangee", "aria-label": titre }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone(signe), h("span", {}, titre))), outils, fleches), p);
  e.poser = l => { p.scrollLeft = 0; derouler(p, l, carte); }; e.poser(l); return e;
}
/* une lecture d'en ce moment : le livre, et qui le tient */
function moment(x, p) {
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
const etoile = v => h("span", { class: "note-de" }, icone("etoile"), num(v));

/* ---------- la page ---------- */
let periode = "";
const PERIODES = [["mois", "Ce mois-ci"], ["an", "Cette année"], ["tout", "Depuis toujours"]];
async function vueCommunaute(e) {
  if (e.qui) return vueLui(e);
  const droite = h("div", { class: "a-moi" }), sortes = h("div", { class: "sortes", role: "group", "aria-label": "Quelle catégorie ?", hidden: true }), corps = h("div", { class: "corps-communaute" }, h("div", { class: "piste" }, attente(8)));
  const j = cadre("communaute", h("div", { class: "page" }, h("div", { class: "titre" }, h("h1", {}, "Communauté"), droite), sortes, corps)), ecran = S.ecran; couleur(null); let r, g = "";
  let vu = ""; const relire = async () => { const n = await api("communaute"), c = JSON.stringify(n); if (S.ecran !== ecran || c === vu) return; vu = c; r = n; memesRangs(corps, peindre); };
  const publier = (oui = true) => async v => { const b = v.currentTarget; b.disabled = true; try { await rendrePublic(oui); await relire(); } catch (x) { annoncer(majuscule(x.message), true); b.disabled = false; } };
  function peindre() {
    const par = new Map([...r.gens, r.moi].map(p => [p.id, p])), tous = [r.moment, ...Object.values(r.lus), r.notes, r.aimes].flat(), la = GENRES.slice(1).filter(([id]) => tous.some(x => x.genre === id)); if (!la.some(x => x[0] === g)) g = "";
    const garder = l => l.filter(x => !g || x.genre === g);
    droite.replaceChildren(...(r.public ? [h("button", { type: "button", class: "bouton doux", onclick: () => versLui(r.moi) }, tete(r.moi, "mini"), "Ma page")] : r.inviter ? [] : [h("button", { type: "button", class: "bouton doux", onclick: publier() }, icone("foule"), "Montrer mes lectures")]));
    sortes.hidden = la.length < 2; sortes.replaceChildren(...[["", "Tout"], ...la].map(([id, t]) => h("button", { type: "button", "data-g": id, "data-id": id, "aria-pressed": String(id === g), onclick: () => { g = id; peindre(); } }, id && icone(id), t)));
    /* une couverture, et les visages de ceux qui l'ont lue */
    const avec = (dit, tot) => x => deChezToi({ ...x, raison: [x.gens.length > 0 && visages(x.gens.map(i => par.get(i)).filter(Boolean)), dit(x)] });
    const lecteurs = avec(x => pluriel(x.n, "lecteur")), lus = garder(r.lus[periode] || []), ouvertes = PERIODES.filter(([id], k) => garder(r.lus[id]).length && (!k || garder(r.lus[id]).length !== garder(r.lus[PERIODES[k - 1][0]]).length));
    const p = ouvertes.some(o => o[0] === periode) ? periode : ouvertes[0]?.[0], onglets = ouvertes.length > 1 && h("div", { class: "onglets", role: "group", "aria-label": "Sur quelle période ?" }, ouvertes.map(([id, n]) => h("button", { type: "button", "aria-pressed": String(id === p), onclick: () => { periode = id; peindre(); } }, n)));
    const encours = garder(r.moment), notes = garder(r.notes), aimes = garder(r.aimes);
    const l = [r.inviter ? invite() : !tous.length && h("div", { class: "vide" }, h("h2", {}, r.gens.length ? "Rien d'ouvert pour l'instant" : "Personne ne montre encore ses lectures")), encours.length && (() => { const { p: q, e: f } = piste("lectures"); derouler(q, encours, x => moment(x, par.get(x.qui)), null, 12); return h("section", { class: "a-lire", "aria-label": "En ce moment" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("lecture"), "En ce moment")), f), q); })(),
      p && rangee("courbe", "Les plus lus", garder(r.lus[p]), lecteurs, onglets), notes.length && rangee("etoile", "Les mieux notés", notes, avec(x => etoile(x.note))), aimes.length && rangee("coeur", "Coups de cœur", aimes, avec(x => x.n > 1 ? pluriel(x.n, "personne") : "")),
      r.gens.length > 0 && !g && h("section", { class: "rangee", "aria-label": "Les lecteurs" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("foule"), "Les lecteurs"))), h("div", { class: "lecteurs" }, r.gens.map(lui))),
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
const faits = (p, combien = 4) => [p.encours && `${p.encours} en cours`, p.lus && pluriel(p.lus, "terminé"), p.notes && pluriel(p.notes, "note"), p.aimes && pluriel(p.aimes, "coup de cœur", "coups de cœur")].filter(Boolean).slice(0, combien).join(", ") || "Rien d'ouvert pour l'instant";
const lui = p => h("button", { type: "button", class: "lui", onclick: () => versLui(p) }, tete(p, "grande"), h("span", {}, h("b", { translate: p.id === moi().id ? null : "no" }, toiOu(p)), h("small", {}, faits(p, 2))), h("span", { class: "ses-livres", "aria-hidden": "true" }, p.images.map(i => image(i, "", false, "mini"))));

/* ---------- le serveur : une étagère où chaque dos compte pour quelques livres, à la couleur de sa catégorie ---------- */
function serveur(s) {
  if (!s.livres) return null; const noms = Object.fromEntries(GENRES), dos = [], LARGE = 120; let graine = 7; const hasard = () => (graine = graine * 16807 % 2147483647) / 2147483647;
  for (const y of s.rayons) for (let k = Math.max(1, Math.round(LARGE * y.livres / s.livres)); k > 0; k--) dos.push(h("i", { "data-g": y.genre, style: `height:${(58 + 40 * hasard()).toFixed(0)}%;flex-grow:${(.7 + .9 * hasard()).toFixed(2)};--o:${(.72 + .28 * hasard()).toFixed(2)}` }));
  const voir = y => () => { for (const c of ["filtre", "coin", "plus"]) sessionStorage.removeItem("tomarr-biblio-" + c); sessionStorage.setItem("tomarr-biblio-genre", y.genre); oublierEcrans("collection"); aller({ vue: "collection" }); };
  return h("section", { class: "le-serveur", "aria-label": "Sur le serveur" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("etagere"), "Sur le serveur"))),
    h("p", { class: "dit" }, [pluriel(s.livres, "livre"), s.series && pluriel(s.series, "série"), s.pages > 999 && pluriel(s.pages, "page"), s.neufs > 0 && pluriel(s.neufs, "arrivé ce mois-ci", "arrivés ce mois-ci")].filter(Boolean).join(", ")),
    h("div", { class: "dos-serveur", "aria-hidden": "true" }, dos),
    h("div", { class: "rayons-serveur" }, s.rayons.map(y => h("button", { type: "button", "data-g": y.genre, onclick: voir(y) }, icone(y.genre), h("span", {}, h("b", {}, noms[y.genre]), h("small", {}, [y.livres.toLocaleString("fr-FR"), y.series > 0 && pluriel(y.series, "série")].filter(Boolean).join(", ")))))));
}

/* ---------- la page de quelqu'un. La sienne montre ce que les autres voient, et de quoi y retirer un livre ---------- */
async function vueLui({ qui }) {
  const corps = h("div", { class: "corps-communaute" }, h("p", { class: "dit" }, "Lecture…")), j = cadre("communaute", h("div", { class: "page" }, retour("Communauté"), corps)), ecran = Object.assign(S.ecran, { dedans: true }); couleur(null);
  const relire = async () => { const r = await api("communaute/" + qui); if (S.ecran === ecran) peindre(r); };
  const cacher = async (x, oui) => { await api("communaute/cacher", "PUT", { livre: x.id, oui }); await relire(); };
  function peindre(r) {
    const retirer = (x, e) => { if (!r.toi) return e; const nom = x.serie || x.titre; e.classList.add("a-cacher"); e.append(h("button", { type: "button", class: "refuser cacher-la", title: "Cacher de la communauté", "aria-label": `Cacher ${nom} de la communauté`, onclick: async () => {
      try { await cacher(x, true); annoncer(`${nom} ne se voit plus`, false, ["Annuler", () => cacher(x, false)]); } catch (y) { annoncer(majuscule(y.message), true); } } }, icone("croix"))); return e; };
    const bloc = (signe, titre, l, carte) => l.length > 0 && h("section", { class: "groupe" }, h("div", { class: "groupe-tete" }, h("h2", {}, icone(signe), titre), h("span", { class: "nombre" }, String(l.length))), carte(l)), rang = f => l => mur(l.map(x => retirer(x, deChezToi({ ...x, raison: f(x) }))));
    const nous = x => [["Toi", x.mienne], [r.nom, x.note]].filter(y => y[1]).map(([n, v]) => h("span", { class: "note-a-deux", title: n }, tete(n === "Toi" ? { ...moi(), photo: S.etat.photos?.[moi().nom] } : r, "mini"), etoile(v)));
    const l = [bloc("lecture", "En ce moment", r.lit, l => h("div", { class: "murs-lectures" }, l.map(x => retirer(x, moment(x))))), bloc("foule", "En commun avec toi", r.commun, rang(nous)), bloc("etoile", "Ses notes", r.notees, rang(x => etoile(x.note))), bloc("coeur", "Coups de cœur", r.aimees, rang(() => "")), bloc("coche", "Terminés", r.finis, rang(x => x.tomes > 1 ? `${x.lus} sur ${x.tomes}` : ""))].filter(Boolean);
    if (r.toi && l.length > 1) for (const y of l) { const t = y.querySelector("h2"); if (t.lastChild.textContent === "Ses notes") t.lastChild.textContent = "Tes notes"; }
    corps.replaceChildren(h("header", { class: "tete-lui" }, tete(r, "grande"), h("div", {}, h("h1", { translate: "no" }, r.nom), h("p", { class: "dit" }, [faits(r), r.commun.length > 0 && `${r.commun.length} en commun avec toi`].filter(Boolean).join(", ")))),
      ...(r.toi ? [h("div", { class: "bloc-reglages" }, bascule("Lectures publiques", r.public ? "Voici ce que les autres voient." : "Voici ce que les autres verraient.", r.public, async v => { await rendrePublic(v); await relire(); }))] : []),
      ...(l.length ? l : [h("div", { class: "vide" }, h("h2", {}, "Rien à montrer pour l'instant"), h("p", {}, r.toi ? "Ouvre un livre, il apparaîtra ici." : "Ses prochaines lectures apparaîtront ici."))]),
      ...(r.caches.length ? [h("section", { class: "groupe" }, h("div", { class: "groupe-tete" }, h("h2", {}, icone("croix"), "Cachés")), h("div", { class: "caches" }, r.caches.map(x => h("button", { type: "button", class: "bouton doux", title: "Montrer de nouveau", onclick: () => cacher(x, false).catch(y => annoncer(majuscule(y.message), true)) }, x.serie || x.titre, icone("croix")))))] : []));
  }
  ecran.revenir = () => relire().catch(() => {});
  try { await relire(); } catch (x) { if (j === S.jeton) corps.replaceChildren(h("p", { class: "dit" }, majuscule(x.message))); }
}
S.vues.communaute = vueCommunaute;
