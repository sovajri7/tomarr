import { S, GENRES, h, api, cadre, couleur, icone, image, majuscule, annoncer, aller, moi, num, pastille, teinteDe, jours, pluriel, mesure, retour } from "./outils.js";
import { piste, derouler, attente } from "./etal.js";
import { deChezToi, avanceDe, mur, ecarter } from "./cartes.js";
import { bascule } from "./compte.js";

/* ---------- la communauté : ce que lisent et aiment les personnes d'ici. N'y a son nom que qui l'a voulu ---------- */
const tete = (p, classe) => pastille(p.nom, classe, p.photo), versLui = p => aller({ vue: "communaute", qui: p.id });
const toiOu = p => p.id === moi().id ? "Toi" : p.nom;
/* montrer ses lectures, ou les reprendre pour soi. La page d'après le sait déjà */
export async function rendrePublic(oui) {
  await api("moi", "PATCH", { public: oui }); if (S.etat.moi) S.etat.moi.public = oui;
  annoncer(oui ? "Tes lectures se voient dans Communauté" : "Tes lectures ne sont plus qu'à toi");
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
const etoile = v => h("span", { class: "note-de" }, icone("etoile"), num(v));

/* ---------- la page ---------- */
let periode = "";
const PERIODES = [["mois", "Ce mois-ci"], ["an", "Cette année"], ["tout", "Depuis toujours"]];
async function vueCommunaute(e) {
  if (e.qui) return vueLui(e);
  const droite = h("div", { class: "a-moi" }), sortes = h("div", { class: "sortes", role: "group", "aria-label": "Quelle catégorie ?", hidden: true }), corps = h("div", { class: "corps-communaute" }, h("div", { class: "piste" }, attente(8)));
  const j = cadre("communaute", h("div", { class: "page" }, h("div", { class: "titre" }, h("h1", {}, "Communauté"), droite), sortes, corps)), ecran = S.ecran; couleur(null); let r, g = "";
  const relire = async () => { const n = await api("communaute"); if (S.ecran !== ecran) return; r = n; peindre(); };
  const publier = async v => { const b = v.currentTarget; b.disabled = true; try { await rendrePublic(true); await relire(); } catch (x) { annoncer(majuscule(x.message), true); b.disabled = false; } };
  function peindre() {
    const par = new Map([...r.gens, r.moi].map(p => [p.id, p])), tous = [r.moment, ...Object.values(r.lus), r.notes, r.aimes].flat(), la = GENRES.slice(1).filter(([id]) => tous.some(x => x.genre === id)); if (!la.some(x => x[0] === g)) g = "";
    const garder = l => l.filter(x => !g || x.genre === g);
    droite.replaceChildren(...(r.public ? [h("button", { type: "button", class: "bouton doux", onclick: () => versLui(r.moi) }, tete(r.moi, "mini"), "Ma page")] : r.inviter ? [] : [h("button", { type: "button", class: "bouton doux", onclick: publier }, icone("foule"), "Montrer mes lectures")]));
    sortes.hidden = la.length < 2; sortes.replaceChildren(...[["", "Tout"], ...la].map(([id, t]) => h("button", { type: "button", "data-g": id, "data-id": id, "aria-pressed": String(id === g), onclick: () => { g = id; peindre(); } }, id && icone(id), t)));
    /* une couverture, et les visages de ceux qui l'ont lue */
    const avec = (dit, tot) => x => deChezToi({ ...x, raison: [x.gens.length > 0 && h("span", { class: "tetes" }, x.gens.map(i => par.get(i)).filter(Boolean).map(p => h("span", { title: toiOu(p) }, tete(p, "mini")))), dit(x)] });
    const lecteurs = avec(x => pluriel(x.n, "lecteur")), lus = garder(r.lus[periode] || []), ouvertes = PERIODES.filter(([id], k) => garder(r.lus[id]).length && (!k || garder(r.lus[id]).length !== garder(r.lus[PERIODES[k - 1][0]]).length));
    const p = ouvertes.some(o => o[0] === periode) ? periode : ouvertes[0]?.[0], onglets = ouvertes.length > 1 && h("div", { class: "onglets", role: "group", "aria-label": "Sur quelle période ?" }, ouvertes.map(([id, n]) => h("button", { type: "button", "aria-pressed": String(id === p), onclick: () => { periode = id; peindre(); } }, n)));
    const encours = garder(r.moment), notes = garder(r.notes), aimes = garder(r.aimes);
    const l = [r.inviter ? invite() : !tous.length && h("div", { class: "vide" }, h("h2", {}, r.gens.length ? "Rien d'ouvert pour l'instant" : "Personne ne montre encore ses lectures")), encours.length && (() => { const { p: q, e: f } = piste("lectures"); derouler(q, encours, x => moment(x, par.get(x.qui)), null, 12); return h("section", { class: "a-lire", "aria-label": "En ce moment" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("lecture"), "En ce moment")), f), q); })(),
      p && rangee("courbe", "Les plus lus", garder(r.lus[p]), lecteurs, onglets), notes.length && rangee("etoile", "Les mieux notés", notes, avec(x => etoile(x.note))), aimes.length && rangee("coeur", "Coups de cœur", aimes, avec(x => x.n > 1 ? pluriel(x.n, "personne") : "")),
      r.gens.length > 0 && !g && h("section", { class: "rangee", "aria-label": "Les lecteurs" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("foule"), "Les lecteurs"))), h("div", { class: "lecteurs" }, r.gens.map(lui))),
      !g && serveur(r.serveur)];
    corps.replaceChildren(...l.filter(Boolean));
  }
  /* se montrer est un choix : une phrase, oui ou non, et la question ne revient pas */
  function invite() {
    const e = h("section", { class: "se-montrer" }, tete(r.moi, "grande"), h("div", {}, h("h2", {}, "Montre ce que tu lis"), h("p", {}, "Tes lectures, tes notes et tes coups de cœur, pour ceux qui ont un compte ici.")),
      h("div", { class: "pied" }, h("button", { type: "button", class: "bouton", onclick: publier }, "Les montrer"), h("button", { type: "button", class: "bouton doux", onclick: async () => { r.inviter = false; peindre(); try { await ecarter("astuce", "livre", "public"); } catch (x) { annoncer(majuscule(x.message), true); } } }, "Non merci")));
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
  const voir = y => () => { for (const c of ["filtre", "coin", "plus"]) sessionStorage.removeItem("tomarr-biblio-" + c); sessionStorage.setItem("tomarr-biblio-genre", y.genre); aller({ vue: "collection" }); };
  return h("section", { class: "le-serveur", "aria-label": "Sur le serveur" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("etagere"), "Sur le serveur"))),
    h("p", { class: "dit" }, [pluriel(s.livres, "livre"), s.series && pluriel(s.series, "série"), s.pages > 999 && pluriel(s.pages, "page"), s.neufs > 0 && pluriel(s.neufs, "arrivé ce mois-ci", "arrivés ce mois-ci")].filter(Boolean).join(", ")),
    h("div", { class: "dos-serveur", "aria-hidden": "true" }, dos),
    h("div", { class: "rayons-serveur" }, s.rayons.map(y => h("button", { type: "button", "data-g": y.genre, onclick: voir(y) }, icone(y.genre), h("span", {}, h("b", {}, noms[y.genre]), h("small", {}, [y.livres.toLocaleString("fr-FR"), y.series > 0 && pluriel(y.series, "série")].filter(Boolean).join(", ")))))));
}

/* ---------- la page de quelqu'un. La sienne montre ce que les autres voient, et de quoi y retirer un livre ---------- */
async function vueLui({ qui }) {
  const corps = h("div", { class: "corps-communaute" }, h("p", { class: "dit" }, "Lecture…")), j = cadre("communaute", h("div", { class: "page" }, retour("Communauté"), corps)), ecran = S.ecran; couleur(null);
  const relire = async () => { const r = await api("communaute/" + qui); if (S.ecran === ecran) peindre(r); };
  const cacher = async (x, oui) => { await api("communaute/cacher", "PUT", { livre: x.id, oui }); await relire(); };
  function peindre(r) {
    const retirer = (x, e) => { if (!r.toi) return e; const nom = x.serie || x.titre; e.classList.add("a-cacher"); e.append(h("button", { type: "button", class: "refuser cacher-la", title: "Cacher de la communauté", "aria-label": `Cacher ${nom} de la communauté`, onclick: async () => {
      try { await cacher(x, true); annoncer(`${nom} ne se voit plus`, false, ["Annuler", () => cacher(x, false)]); } catch (y) { annoncer(majuscule(y.message), true); } } }, icone("croix"))); return e; };
    const bloc = (signe, titre, l, carte) => l.length > 0 && h("section", { class: "groupe" }, h("div", { class: "groupe-tete" }, h("h2", {}, icone(signe), titre), h("span", { class: "nombre" }, String(l.length))), carte(l)), rang = f => l => mur(l.map(x => retirer(x, deChezToi({ ...x, raison: f(x) }))));
    const l = [bloc("lecture", "En ce moment", r.lit, l => h("div", { class: "murs-lectures" }, l.map(x => retirer(x, moment(x))))), bloc("etoile", "Ses notes", r.notees, rang(x => etoile(x.note))), bloc("coeur", "Coups de cœur", r.aimees, rang(() => "")), bloc("coche", "Terminés", r.finis, rang(x => x.tomes > 1 ? `${x.lus} sur ${x.tomes}` : ""))].filter(Boolean);
    if (r.toi && l.length > 1) for (const y of l) { const t = y.querySelector("h2"); if (t.lastChild.textContent === "Ses notes") t.lastChild.textContent = "Tes notes"; }
    corps.replaceChildren(h("header", { class: "tete-lui" }, tete(r, "grande"), h("div", {}, h("h1", { translate: "no" }, r.nom), h("p", { class: "dit" }, faits(r)))),
      ...(r.toi ? [h("div", { class: "bloc-reglages" }, bascule("Lectures publiques", r.public ? "Voici ce que les autres voient." : "Voici ce que les autres verraient.", r.public, async v => { await rendrePublic(v); await relire(); }))] : []),
      ...(l.length ? l : [h("div", { class: "vide" }, h("h2", {}, "Rien à montrer pour l'instant"), h("p", {}, r.toi ? "Ouvre un livre, il apparaîtra ici." : "Ses prochaines lectures apparaîtront ici."))]),
      ...(r.caches.length ? [h("section", { class: "groupe" }, h("div", { class: "groupe-tete" }, h("h2", {}, icone("croix"), "Cachés")), h("div", { class: "caches" }, r.caches.map(x => h("button", { type: "button", class: "bouton doux", title: "Montrer de nouveau", onclick: () => cacher(x, false).catch(y => annoncer(majuscule(y.message), true)) }, x.serie || x.titre, icone("croix")))))] : []));
  }
  ecran.revenir = () => relire().catch(() => {});
  try { await relire(); } catch (x) { if (j === S.jeton) corps.replaceChildren(h("p", { class: "dit" }, majuscule(x.message))); }
}
S.vues.communaute = vueCommunaute;
