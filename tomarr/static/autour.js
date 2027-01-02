import { h, api, icone, aller, visage, sansAccent, parLigne, echelle } from "./outils.js";
import { famille } from "./demander.js";
import { livre } from "./cartes.js";
import { piste } from "./etal.js";

/* ---------- un auteur : sa photo quand on la connaît, son nom, et tous ses livres derrière ---------- */
const photos = new Map(), enRoute = new Map();
export const photoDe = nom => photos.get(nom);
function chercherPhoto(nom, genre, ref) {
  if (!enRoute.has(nom)) enRoute.set(nom, api(`portrait?nom=${encodeURIComponent(nom)}&famille=${famille(genre)}&ref=${ref || ""}`).then(r => { photos.set(nom, r.image || null); return r.image; }).catch(() => { enRoute.delete(nom); }));
  return enRoute.get(nom);
}
export function auteur(nom, { genre, ref, photo = true } = {}, ...suite) {
  const b = h("button", { type: "button", class: "lien-auteur", title: `Tous les livres de ${nom}`, onclick: () => aller({ vue: "auteur", nom, famille: famille(genre), ref, image: photos.get(nom) }) }, nom), poser = src => src && b.prepend(visage(src, nom));
  if (photos.has(nom)) poser(photos.get(nom)); else if (photo) chercherPhoto(nom, genre, ref).then(poser);
  return h("span", { class: "un-auteur" }, b, ...suite);
}
/* « Kamome Shirahama », « Goscinny, Uderzo » : chacun a sa photo et son lien */
const mots = nom => sansAccent(nom).split(" ");
/* « Eiichiro Oda » chez toi, « Eiichirou Oda » au catalogue : la même personne */
const refDe = (nom, refs = {}) => refs[nom] ?? Object.entries(refs).find(([n]) => { const a = mots(nom), b = mots(n); return a.at(-1) === b.at(-1) && a[0].slice(0, 4) === b[0].slice(0, 4); })?.[1];
export const auteurs = (noms, x = {}) => noms.slice(0, 5).map((a, i, l) => [i > 0 && " ", auteur(a, { genre: x.genre, ref: refDe(a, x.refs), photo: i < 3 }, i > 1 && i < l.length - 1 && ",")]);

/* ---------- autour d'un livre : les volumes sans numéro de la même série, ce qui lui ressemble, puis le reste de son auteur ----------
   `vers(o)` rend de quoi ouvrir autrement ce que l'on a déjà */
export function alentours(place, o, vers) {
  const rang = (titre, signe, l, ouvrir) => {
    const { p, e: fleches } = piste(o.genre === "audio" ? "carres" : ""); p.append(...l.map(x => livre({ ...x, vers: vers?.(x) })));
    return h("section", { class: "rangee", "aria-label": titre }, h("div", { class: "rangee-tete" }, h("h2", {}, ouvrir ? h("button", { type: "button", onclick: ouvrir, title: "Tout voir" }, icone(signe), titre) : h("span", {}, icone(signe), titre)), fleches), p);
  };
  const nom = o.auteurs[0], venues = {}, moment = place.moment = {}; let posees = false; place.replaceChildren();
  const lire = quoi => api("autour", "POST", { oeuvre: o, quoi }), vivant = () => place.moment === moment;  // même si l'on est déjà sur une autre page : elles seront là au retour
  /* les deux réponses arrivent presque ensemble : elles se posent d'un coup, partout dans le même ordre. Une retardataire va dessous : ce que l'on regarde ne descend jamais */
  const poser = (k, e) => { if (posees) place.append(e); else venues[k] = e; };
  const attendues = [lire("genre").then(r => { if (vivant() && r.oeuvres.length) poser("genre", rang("Dans le même genre", "etincelle", r.oeuvres)); }), nom && lire("auteur").then(r => { if (!vivant()) return;
    if (r.serie?.length) poser("serie", rang("Dans la même série", "collection", r.serie));
    if (r.oeuvres.length) poser("siens", rang(o.auteurs.length > 1 && ["bd", "comic", "manga", "webtoon"].includes(o.genre) ? "Des mêmes auteurs" : `De ${nom}`, "plume", r.oeuvres, () => aller({ vue: "auteur", nom, famille: famille(o.genre), ref: o.refs?.[nom], image: photos.get(nom) }))); })];
  Promise.race([Promise.allSettled(attendues), new Promise(f => setTimeout(f, 1000))]).then(() => { if (vivant()) { posees = true; place.append(...["serie", "genre", "siens"].flatMap(k => venues[k] || [])); } });
}

/* ---------- une longue série : quelques rangées autour de celui que l'on regarde, le reste sur demande ---------- */
export function autourDe(place, n, k, tous, { dernier = -1, serre = false, lignes = 2, avant = true } = {}) {
  const petit = innerWidth <= 820, [base, ecart] = serre ? petit ? [92, 12] : [112, 16] : petit ? [66, 10] : [80, 12], cols = parLigne(place.clientWidth || place.parentNode.clientWidth, base, ecart, serre ? echelle() : 1), max = cols * lignes;
  if (tous || n <= max + cols) return { debut: 0, fin: n, court: false };
  let debut = Math.min(n - max, Math.max(0, Math.floor(Math.max(0, k) / cols) * cols - (avant && k > cols ? cols : 0)));
  if (dernier >= 0 && (k < 0 || k >= dernier && k < dernier + max)) debut = Math.min(n - max, dernier);  // ce qui est sous le doigt ne bouge pas
  return { debut, fin: debut + max, court: true };
}
export const montrerTout = (texte, f) => h("button", { type: "button", class: "lien tous", onclick: f }, texte);
