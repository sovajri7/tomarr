import { S, GENRES, NOMS, PARLEES, doux, h, api, majuscule, icone, couleur, teindre, teinteDe, cadre, aller, retour, monter, image, pluriel, tirages, num, dateFr, annoncer, lire, sansAccent, modere, admin, cherchePour, mesure, lettre, isbnDe, lue, vignette, charger, asseoir, savoir, ranger, niveler } from "./outils.js";
import { tranches, mur, ecarter, avanceDe, deTrop, lecture, livre, lireVite as lireLa } from "./cartes.js";
import { allees, choixGenre, piste, derouler, couler, attente, memesRangs } from "./etal.js";
import { lireEnvies, oublierEnvies, envies, envieDe, gestes, duo, suivreEnvies } from "./envies.js";
import { demander } from "./demander.js";
import { chercherAilleurs, desAuteurs } from "./recherche.js";
import { choisirEtageres, nouvelleEtagere, marquer } from "./livre.js";
import { classer } from "./liste.js";
import { changerCouverture } from "./identite.js";
import { envoyerSerie } from "./liseuses.js";
import { estLien, prendreLien } from "./lien.js";
import { deposer } from "./deposer.js";
import { garderSerie } from "./hors.js";
import { geste, plus } from "./menu.js";
import { auteurs, alentours, autourDe, montrerTout } from "./autour.js";

/* ---------- toute la bibliothèque tient dans le navigateur : y chercher ne demande rien au serveur ---------- */
let B = null, L = null, quandB = 0, quandL = 0, attenteB = null, apresB = null, attenteL = null, apresL = null;
let reprises = [], derniers = [], vitrineLue = false;  // ce qui se montre en tête de la bibliothèque : gardé, la page se rouvre sans attendre
export const oublierBiblio = () => { B = L = null; quandB = quandL = 0; reprises = []; derniers = []; vitrineLue = false; oublierEnvies(); };
export const cleSerie = (dessin, cle) => `${dessin}|${cle}`;
/* une série se compte en tomes, un webtoon en chapitres */
const unite = s => s.livres.length && s.livres.every(x => mesure(x.titre) === "Chapitre") ? "chapitre" : "tome";
/* où est une envie dans la bibliothèque : {s} sa série, {v} son livre. Une série dont on n'a qu'un tome s'affiche comme un livre seul */
export const placeDe = (x, b) => { const s = x.serie && b.tomes.get(x.serie); return { s, v: s ? null : x.livre ? b.par.get(x.livre) : x.serie && b.seuls.find(y => y.numero !== null && cleSerie(y.dessin, y.cle) === x.serie) }; };
function preparer(r) {
  const livres = r.livres.map(([id, titre, cle, numero, auteur, genre, couv, format, lisible, dessin, rayons, note, votes, ajout, an, langue, pages, isbn, aspect]) => ({ aspect, id, isbn, titre, cle, numero, auteur, genre, format, lisible: !!lisible, dessin, image: `/api/couverture/${id}?v=${couv}`, rayons: new Set(rayons), note, votes, rang: rangDe(note, votes), ajout, an, paru: an, pages, langues: new Set([langue || "fr"]), formats: new Set([format]) }));
  for (const x of livres) if (x.aspect) savoir(x.image, x.aspect);
  const par = new Map(livres.map(x => [x.id, x])), series = r.series, tomes = new Map();
  for (const s of series) { s.k = cleSerie(s.dessin, s.cle); s.livres = []; tomes.set(s.k, s); }
  for (const x of livres) if (x.numero !== null) { x.s = tomes.get(cleSerie(x.dessin, x.cle)); x.s?.livres.push(x); }
  for (const s of series) { s.livres.sort((a, b) => a.numero - b.numero); s.recent = Math.max(0, ...s.livres.map(x => x.id)); s.mots = sansAccent([s.nom, s.auteur, ...(s.oeuvre?.alias || [])].join(" ")); resumer(s); }
  const seuls = livres.filter(x => !x.s);
  for (const x of livres) x.mots = sansAccent([x.titre, x.s?.nom, x.auteur].filter(Boolean).join(" "));
  return { livres, par, series, tomes, seuls, rayons: r.rayons, pret: r.pret };
}
/* trois lecteurs enthousiastes ne passent pas devant dix mille : une note compte d'autant plus qu'elle a de votes */
const rangDe = (note, n) => note ? (note * n + 4.2 * 15) / (n + 15) : 0;
/* ce que ses tomes disent d'une série : un genre compte s'il revient dans un tiers d'entre eux, et tous leurs votes font sa note */
function resumer(s) {
  const n = new Map(), l = s.livres, notes = l.filter(x => x.note), an = l.map(x => x.an).filter(Boolean); for (const x of l) for (const k of x.rayons) n.set(k, (n.get(k) || 0) + 1);
  const votes = notes.reduce((t, x) => t + x.votes, 0), note = votes ? notes.reduce((t, x) => t + x.note * x.votes, 0) / votes : 0;
  Object.assign(s, { rayons: new Set([...n].filter(([, v]) => v >= l.length / 3).map(x => x[0])), note: Math.round(note * 10) / 10, rang: rangDe(note, votes), an: an.length ? Math.min(...an) : 0, paru: Math.max(0, ...an), langues: new Set(l.flatMap(x => [...x.langues])), formats: new Set(l.flatMap(x => [...x.formats])) });
}
export function lireBiblio(neuf) {
  if (B && !neuf && quandB > Date.now() - 12e4) return Promise.resolve(B);
  if (neuf && attenteB) return apresB ||= attenteB.catch(() => {}).then(() => { apresB = null; return chercherB(); });  // celle qui est déjà partie ne connaît pas ton dernier geste
  const p = attenteB || chercherB(); return B && !neuf ? Promise.resolve(B) : p;  // un peu vieille : on la montre, elle se relit à côté
}
const chercherB = () => attenteB = Promise.all([api("bibliotheque"), lireEnvies().catch(() => null)]).then(([r]) => { B = preparer(r); quandB = Date.now(); return B; }).finally(() => { attenteB = null; });
/* les tomes qui manquent et que personne n'a encore demandés */
export const aDemander = s => (s.manque || []).filter(n => !s.demande || s.demande.reste.includes(n));
export function lireLectures(neuf) {
  if (L && !neuf && quandL > Date.now() - 6e4) return Promise.resolve(L);
  if (neuf && attenteL) return apresL ||= attenteL.catch(() => {}).then(() => { apresL = null; return chercherL(); });
  const p = attenteL || chercherL(); return L && !neuf ? Promise.resolve(L) : p;
}
const chercherL = () => attenteL = api("lectures").then(r => { L = r; quandL = Date.now(); return L; }).catch(x => { if (L) return L; throw x; }).finally(() => { attenteL = null; });
export const lireCollection = lireBiblio;  // pour l'accueil
export const biblio = () => B;
/* où j'en suis dans un livre */
export const etatDe = id => { const e = L?.livres[id]; return { statut: e?.[0] || "", part: e?.[1] || 0, note: e?.[2] || null, quand: e?.[3] || 0 }; };
export function poserEtat(ids, k) { if (!L) return; for (const id of ids) { const e = L.livres[id] || ["", 0, null, 0, 0]; if ("statut" in k) e[0] = k.statut; if ("part" in k) e[1] = k.part; if ("note" in k) e[2] = k.note; if ("quand" in k) e[3] = k.quand; L.livres[id] = e; } }
export const etageres = () => L?.etageres || [];
export const mesEtageres = () => etageres().filter(t => t.livres.length || !["Kobo", "Favoris"].includes(t.nom));  // celles que Grimmory crée d'office, vides, n'intéressent personne
export const poserEtageres = l => { if (L) L.etageres = l; };
export function lectureDe(s) {
  let lus = 0, ouvert = null, quand = 0;
  for (const x of s.livres) { const e = etatDe(x.id); if (e.statut === "lu") lus++; else if (e.statut === "encours" || e.part > 0 && !e.statut) { if (!ouvert || e.quand > etatDe(ouvert.id).quand) ouvert = x; } quand = Math.max(quand, e.quand); }
  const n = s.livres.length, reste = s.livres.filter(x => etatDe(x.id).statut !== "lu");
  const dernier = s.livres.filter(x => etatDe(x.id).statut === "lu").pop(), suivant = ouvert || (dernier ? reste.find(x => x.numero > dernier.numero) || reste[0] : reste[0]) || s.livres[0];
  return { lus, n, ouvert, suivant, quand, etat: n && lus === n ? "lu" : lus || ouvert ? "encours" : "" };
}

/* ---------- chercher chez soi : chaque mot tapé doit y être, le titre passe avant l'auteur ---------- */
export function trouver(q) {
  if (!B) return { series: [], livres: [], n: 0 };
  const numero = isbnDe(q); if (numero) { const l = B.livres.filter(x => x.isbn === numero); return { series: [], livres: l, n: l.length }; }
  let mots = sansAccent(q).split(" ").filter(Boolean); if (!mots.length) return { series: [], livres: [], n: 0 };
  const nombre = mots.length > 1 && /^(t|tome)?\d+$/.test(mots[mots.length - 1]) ? +mots[mots.length - 1].replace(/\D/g, "") : null;
  mots = mots.filter(m => m !== "tome" || mots.length < 2);
  const passe = (x, l) => l.every(m => x.mots.includes(m)), sans = nombre !== null ? mots.slice(0, -1) : mots;
  const note = (nom, x, l) => { const t = sansAccent(nom), e = l.join(" "); return t === e ? 100 : t.startsWith(e) ? 80 : (" " + t).includes(" " + e) ? 60 : l.every(m => (" " + t).includes(" " + m)) ? 45 : l.every(m => t.includes(m)) ? 30 : l.every(m => (" " + x.mots).includes(" " + m)) ? 15 : 5; };
  const tri = (l, nom, m) => l.map(x => [note(nom(x), x, m), x]).sort((a, b) => b[0] - a[0] || nom(a[1]).localeCompare(nom(b[1]), "fr", { numeric: true })).map(x => x[1]);
  const series = tri(B.series.filter(s => passe(s, mots)), s => s.nom, mots);
  let livres = tri(B.livres.filter(x => (!x.s || !passe(x.s, mots)) && passe(x, mots)), x => x.titre, mots);
  if (nombre !== null && sans.length) { const t = B.livres.filter(x => x.numero === nombre && x.s && passe(x.s, sans)); livres = [...tri(t, x => x.s.nom, sans), ...livres.filter(x => !t.includes(x))]; }
  return { series, livres, n: series.length + livres.length };
}

/* les auteurs de la bibliothèque qui répondent à ce nom : celui que l'on a le plus d'abord */
export function auteursChezMoi(q) {
  const mots = sansAccent(q).split(" ").filter(m => m.length > 1); if (!B || !mots.length || /\d/.test(q) || Math.max(...mots.map(m => m.length)) < 3) return [];
  const par = new Map(); for (const x of B.livres) for (const a of x.auteur.split(", ")) { if (!a) continue; const n = par.get(a) || { nom: a, chez: 0, familles: {} }; n.chez++; const f = x.genre === "audio" ? "audio" : x.genre === "livre" ? "livre" : "dessin"; n.familles[f] = (n.familles[f] || 0) + 1; par.set(a, n); }
  const repond = nom => { const l = sansAccent(nom).split(" "), fin = l[l.length - 1]; return mots.length === 1 ? fin === mots[0] || mots[0].length > 4 && fin.startsWith(mots[0]) : mots.every((m, k) => l.some(x => k === mots.length - 1 ? x.startsWith(m) : x === m)); };
  return [...par.values()].filter(a => repond(a.nom)).sort((a, b) => b.chez - a.chez).slice(0, 8).map(a => ({ nom: a.nom, chez: a.chez, famille: Object.entries(a.familles).sort((x, y) => y[1] - x[1])[0][0], image: null }));
}

/* une œuvre d'un catalogue que l'on a déjà : de quoi l'ouvrir dans la bibliothèque */
export function chezMoi(o) {
  if (!B || !(o.possede || o.complet)) return null;
  const nom = sansAccent(o.serie || o.titre), voix = g => g === "audio", s = B.series.find(s => s.livres.length && voix(s.genre) === voix(o.genre) && (s.oeuvre?.id === o.id || sansAccent(s.nom) === nom)); if (s) return () => allerSerie(s);
  const x = B.livres.find(x => voix(x.genre) === voix(o.genre) && sansAccent(x.titre) === sansAccent(o.titre)); return x ? () => aller({ vue: "livre", id: x.id }) : null;
}
/* un livre ou une série de la bibliothèque, dit comme les catalogues le disent : de quoi chercher ce qui lui ressemble */
const dessines = ["manga", "webtoon"], memeRayon = (a, b) => a === b || dessines.includes(a) && dessines.includes(b);  // une BD que le catalogue prend pour un manga du même nom : on se fie au rayon où elle est rangée
export const oeuvreDe = ({ s, x, genres, resume = "" }) => s?.oeuvre && memeRayon(s.oeuvre.genre, s.genre) ? { ...s.oeuvre, resume: s.oeuvre.resume || resume } : { id: "", titre: s?.nom || x.titre, serie: s?.nom || null, genre: s?.genre || x.genre, auteurs: (s?.auteur || x.auteur || "").split(", ").filter(Boolean), est_serie: !!s, isbn13: x?.isbn || null, genres: genres || [], resume, langue: "fr" };

/* ---------- les cartes ---------- */
export const allerSerie = s => aller({ vue: "serie", dessin: s.dessin, nom: s.cle });
export const ouvrirSerie = (s, numero) => s.livres?.length ? allerSerie(s) : s.oeuvre ? aller({ vue: "fiche", oeuvre: s.oeuvre, numero: numero ?? null }) : aller({ vue: "recherche", q: s.nom, genre: "tout" });
const lireVite = (x, nom) => x?.lisible && lireLa(x.id, x.genre, nom);
/* le cœur et le signet suivent la carte partout où elle s'affiche */
function avecGestes(cible, e, ...enfants) {
  let g = gestes(cible); e.append(...enfants.filter(Boolean), g); e.maj = () => { const n = gestes(cible); g.replaceWith(n); g = n; }; return e;
}
/* ce qui vient d'entrer : un livre, ou plusieurs tomes d'une même série arrivés ensemble */
export function nouveaute(x) {
  const l = x.nums || [], suite = l.length > 1, nom = x.serie || x.titre;
  const e = h("div", { class: "livre" + (x.genre === "audio" ? " carre" : ""), "data-g": x.genre }), c = [h("button", { type: "button", class: "ouvrir", onclick: () => suite ? aller({ vue: "serie", dessin: x.dessin, nom: x.cle }) : aller({ vue: "livre", id: x.id }) },
    h("span", { class: "dos" }, image(x.image, nom, false, "petite", x.auteur), x.frais && h("span", { class: "obi neuf" }, suite ? [`${l.length} nouveaux`, deTrop(` ${mesure(x.titre).toLowerCase()}s`, mesure(x.titre) !== "Tome" || "assez")] : "Nouveau")), h("span", { class: "nom" }, nom), h("span", { class: "qui" }, x.serie ? (suite ? tirages(l, lettre(x.titre)) : `${mesure(x.titre)} ${num(x.numero)}`) : x.auteur || " ")), lireVite({ id: x.lire, genre: x.genre, lisible: true }, `${x.genre === "audio" ? "Écouter" : "Lire"} ${nom}${x.serie ? `, tome ${num(x.numero)}` : ""}`)];
  return avecGestes(x.serie ? { s: { k: cleSerie(x.dessin, x.cle), nom } } : { x }, e, ...c);
}
/* une série, vue de face : ce que tu en as lu, et la bande jaune quand il en manque */
const etoile = n => n > 0 ? h("span", { class: "note-de" }, icone("etoile"), num(n)) : null;
export function face(s, note) {
  const manque = s.manque?.length, l = lectureDe(s), t = l.suivant;
  return avecGestes({ s }, h("div", { class: "livre serie-face" + (s.genre === "audio" ? " carre" : ""), "data-g": s.genre }), h("button", { type: "button", class: "ouvrir", onclick: () => ouvrirSerie(s) },
    h("span", { class: "dos" }, image(s.image, s.nom, false, "petite", s.auteur), manque ? h("span", { class: "obi partie" }, manque > 1 ? [`Manque ${manque}`, deTrop(" tomes")] : `Manque ${tirages(s.manque)}`) : null, l.etat === "encours" && avanceDe(100 * (l.lus + etatDe(l.ouvert?.id).part / 100) / l.n), l.etat === "lu" && h("i", { class: "lu", title: "Tout lu" }, icone("coche"))),
    h("span", { class: "nom" }, s.nom), h("span", { class: "qui" }, note === true && etoile(s.note), l.etat === "encours" ? `${l.lus} lu${l.lus > 1 ? "s" : ""} sur ${l.n}` : pluriel(s.livres.length || s.eus.length, unite(s)))), lireVite(t, l.etat === "encours" ? `Continuer ${s.nom}, ${unite(s)} ${num(t?.numero)}` : `Lire ${s.nom}, ${unite(s)} ${num(t?.numero)}`));
}
export function unLivre(x, court, note) {
  const e = etatDe(x.id), t = x.s && x.numero !== null;
  const corps = [h("button", { type: "button", class: "ouvrir", onclick: () => aller({ vue: "livre", id: x.id }) },
    h("span", { class: "dos" }, image(x.image, t ? `${x.s.nom} ${num(x.numero)}` : x.titre, false, "petite", x.auteur), e.statut === "lu" ? h("i", { class: "lu", title: "Lu" }, icone("coche")) : e.part > 0 && avanceDe(e.part)),
    h("span", { class: "nom" }, t ? (court ? `${mesure(x.titre)} ${num(x.numero)}` : `${x.s.nom}, ${mesure(x.titre).toLowerCase()} ${num(x.numero)}`) : x.titre), !court && h("span", { class: "qui" }, note && etoile(x.note), x.auteur || " ")), lireVite(x, (x.genre === "audio" ? "Écouter " : "Lire ") + (t ? `le ${mesure(x.titre).toLowerCase()} ${num(x.numero)}` : x.titre))], c = h("div", { class: "livre" + (x.genre === "audio" ? " carre" : ""), "data-g": x.genre });
  if (!court) return avecGestes({ x }, c, ...corps); c.append(...corps.filter(Boolean)); return c;
}
/* un mur qui se remplit par paquets : deux mille couvertures d'un coup figeraient un téléphone */
function grandMur(place, l, carte, carres, deja = 0) {
  const m = mur([], carres), pied = h("div", { class: "mur-pied" }); let n = 0;
  const plus = () => { if (n >= l.length) return; m.append(...l.slice(n, n + 72).map(carte)); n += 72; if (n >= l.length) { g.disconnect(); pied.remove(); } };
  const g = new IntersectionObserver(v => { if (v.some(x => x.isIntersecting)) { plus(); if (n < l.length) { g.unobserve(pied); g.observe(pied); } } }, { rootMargin: "1200px 0px" });
  place.replaceChildren(m, pied); do plus(); while (n < Math.min(deja, l.length)); if (n < l.length) g.observe(pied);
}

/* ---------- la bibliothèque : reprendre, les derniers ajouts, les mieux notés, puis tout, par genre comme dans Découvrir ---------- */
const TRIS = [["recent", "Ajoutés récemment"], ["note", "Les mieux notés"], ["nom", "De A à Z"], ["auteur", "Par auteur"], ["paru", "Parus récemment"], ["lu", "Lus récemment"], ["court", "Les plus courts"]];
const FILTRES = [
  ["note", "Note", [["4.5", "4,5 et plus", x => x.note >= 4.5], ["4", "4 et plus", x => x.note >= 4], ["0", "Sans note", x => !x.note]]],
  ["taille", "Longueur", [["court", "Vite lu", x => x.livres ? x.livres.length <= 3 : x.pages > 0 && x.pages < 220 || x.genre === "bd"], ["moyen", "Moyen", x => x.livres ? x.livres.length > 3 && x.livres.length <= 12 : x.pages >= 220 && x.pages <= 450], ["long", "Long", x => x.livres ? x.livres.length > 12 : x.pages > 450]]],
  ["an", "Parution", [["2020", "Depuis 2020", x => x.an >= 2020], ["2010", "2010 à 2019", x => x.an >= 2010 && x.an < 2020], ["2000", "2000 à 2009", x => x.an >= 2000 && x.an < 2010], ["1900", "Avant 2000", x => x.an > 0 && x.an < 2000]]],
  ["langue", "Langue", PARLEES.map(([c, n]) => [c, n, x => x.langues.has(c)])],
  ["format", "Format", [["epub", "EPUB", x => x.formats.has("epub")], ["pdf", "PDF", x => x.formats.has("pdf")], ["cbz", "CBZ ou CBR", x => x.formats.has("cbz") || x.formats.has("cbr")]]],
];
const dire = s => s.laisse ? `Sans ${tirages(s.laisse)}` : s.manque === null ? pluriel(s.eus.length, "tome") : s.manque.length ? `Manque ${tirages(s.manque)}` : s.prochain ? `T${num(s.prochain.numero)} le ${dateFr(s.prochain.date)}` : s.etat === "En cours" ? `À jour, ${pluriel(s.eus.length, "tome")}` : `Complète, ${pluriel(s.eus.length, "tome")}`;
const retenu = (cle, defaut = "") => sessionStorage.getItem("tomarr-" + cle) || defaut, retenir = (cle, v) => { try { v ? sessionStorage.setItem("tomarr-" + cle, v) : sessionStorage.removeItem("tomarr-" + cle); } catch { /* navigation privée */ } };
const nomDe = x => x.nom || x.titre, parNom = (a, b) => nomDe(a).localeCompare(nomDe(b), "fr", { numeric: true, sensitivity: "base" });
/* « Arsène Lupin » se range à Lupin */
const dernierNom = a => { const m = (a || "").split(",")[0].trim().split(/\s+/); return m[m.length - 1] || "~"; };
suivreEnvies(() => S.ecran?.vue === "collection" && S.ecran.onglets?.());  // un cœur, un signet : les onglets et leurs comptes suivent
async function vueCollection(e) {
  const dit = h("p", { class: "dit" }, "Lecture de ta bibliothèque…"), onglets = h("div", { class: "onglets", role: "group", "aria-label": "Que montrer ?" }), sortes = h("div", { class: "sortes", role: "group", "aria-label": "Quelle catégorie ?" }), place = h("div", {}), outils = h("div", { class: "tetiere-fin" });
  const colonne = h("nav", { class: "allees", "aria-label": "Genres" }), choix = h("div", { class: "choix" }), vitrine = h("div", { class: "vitrine", hidden: true }), barre = h("div", { class: "filtres", role: "group", "aria-label": "Filtrer", hidden: true });
  const j = cadre("collection", h("div", { class: "page" }, h("div", { class: "titre" }, h("div", {}, h("h1", {}, "Bibliothèque"), dit), modere() && h("div", { class: "deux-gestes" }, h("button", { type: "button", class: "bouton doux", onclick: () => deposer() }, icone("depot"), "Déposer un livre"))), sortes, choix, h("div", { class: "rayonnages" }, colonne, h("div", { class: "contenu-rayon" }, vitrine, h("div", { class: "tetiere" }, onglets, outils), barre, place)))); couleur(null);
  let f = e.filtre || retenu("biblio-filtre"), g = e.genre || retenu("biblio-genre"), coin = e.coin || retenu("biblio-coin"), tri = localStorage.getItem("tomarr-tri-biblio") || "recent", tranche = localStorage.getItem("tomarr-etagere") === "tranches", plus = JSON.parse(retenu("biblio-plus", "{}")), ouvert = Object.keys(plus).length > 0;
  if (!TRIS.some(t => t[0] === tri)) tri = "recent";
  const enHaut = () => { if (scrollY > 200) scrollTo({ top: 0 }); };
  const choixTri = h("select", { class: "champ mince", "aria-label": "Trier", onchange: () => { tri = choixTri.value; localStorage.setItem("tomarr-tri-biblio", tri); peindre(); } }, TRIS.map(([v, n]) => h("option", { value: v, selected: v === tri }, n)));
  const vue = h("button", { type: "button", class: "rond", hidden: true, title: "Voir les tranches", onclick: () => { tranche = !tranche; localStorage.setItem("tomarr-etagere", tranche ? "tranches" : ""); peindre(); } }, icone("etagere"));
  const filtrer = h("button", { type: "button", class: "choix-genre filtrer", hidden: true, onclick: () => { ouvert = !ouvert; peindre(); } });
  outils.append(filtrer, choixTri, vue);
  const relire = async () => { await lireBiblio(true); if (j === S.jeton) peindre(); };
  /* une étagère par série, chaque tome est une tranche */
  function ligne(s) {
    const manque = s.manque?.length, prendre = n => demander(s.oeuvre, { numero: n ?? null, apres: relire });
    return h("li", { class: "serie" + (manque ? " trouee" : ""), "data-g": s.genre }, h("button", { type: "button", class: "serie-nom", onclick: () => ouvrirSerie(s) }, h("span", { class: "vignette" }, image(s.image, s.nom)), h("span", {}, h("b", {}, s.nom), h("small", {}, [NOMS[s.genre], s.auteur].filter(Boolean).join(", ")))),
      tranches(s, prendre), h("div", { class: "serie-fin" }, h("span", { class: "etat" }, dire(s)), manque && s.oeuvre ? (!aDemander(s).length ? h("span", { class: "deja" }, icone("coche"), "Demandé") : h("button", { type: "button", class: "bouton", onclick: () => prendre() }, "Demander")) : s.laisse && h("button", { type: "button", class: "bouton doux", onclick: async x => { x.currentTarget.disabled = true; try { await ecarter("serie", s.genre, s.nom, false); await relire(); } catch (y) { annoncer(majuscule(y.message), true); } } }, "Compléter")));
  }
  const rangee = (titre, l, carte, tout, classe = "") => {
    const { p, e: fleches } = piste(classe); derouler(p, l, carte);
    return h("section", { class: "rangee" }, h("div", { class: "rangee-tete" }, h("h2", {}, titre), tout && h("button", { type: "button", class: "lien", onclick: tout }, "Tout voir"), fleches), p);
  };
  const tetiere = onglets.parentElement, puces = la => { sortes.hidden = la.length < 2; sortes.replaceChildren(...[["", "Tout"], ...la].map(([id, t]) => h("button", { type: "button", "data-g": id, "data-id": id, "aria-pressed": String(id === g), onclick: () => { g = id; retenir("biblio-genre", g); if (B) peindre(); else puces(la); } }, id && icone(id), t))); };
  /* avant la réponse : la page a déjà la forme qu'elle avait la dernière fois, rien ne se pousse quand les livres arrivent */
  function attendre() {
    let forme = {}; try { forme = JSON.parse(localStorage.getItem("tomarr-biblio-forme")) || {}; } catch { /* navigation privée */ }
    const simple = !f && !coin, trait = () => h("span", { class: "trait" }), rang = (classe, l) => h("section", { class: "rangee" }, h("div", { class: "rangee-tete" }, h("h2", {}, trait())), h("div", { class: "piste " + classe }, l));
    puces(GENRES.slice(1).filter(([id]) => forme.genres ? forme.genres.includes(id) : lue(id))); colonne.setAttribute("aria-busy", "true"); choix.replaceChildren(h("span", { class: "choix-genre" }, trait()));
    colonne.replaceChildren(...Array.from({ length: 15 }, () => h("button", { type: "button", disabled: true }, trait()))); tetiere.hidden = true;
    vitrine.hidden = !simple; vitrine.replaceChildren(...(simple ? [forme.reprend && rang("lectures", Array.from({ length: 4 }, () => h("span", { class: "lecture creuse" }))), rang("", attente(12))].filter(Boolean) : []));
    if (!simple) place.replaceChildren(h("div", { class: "mur" }, attente(21)));
  }
  function peindre(deja) {
    const rangs = etageres(), deEtagere = f[0] === "e" && f !== "encours", etagere = deEtagere ? rangs.find(t => "e" + t.id === f) : null; if (deEtagere && !etagere) f = "";
    const lus = new Map(), lu = s => lus.get(s) || lus.set(s, lectureDe(s)).get(s), aussi = [];
    const etatL = x => { const y = etatDe(x.id); return y.statut === "lu" ? "lu" : y.statut === "encours" || y.part > 0 ? "encours" : ""; }, ouEnEst = x => x.livres ? lu(x).etat : etatL(x);
    const mien = sorte => x => !!envieDe(x.livres ? { s: x } : { x })[sorte];
    const TESTS = { "": () => true, encours: x => ouEnEst(x) === "encours", commencer: x => !ouEnEst(x), lus: x => ouEnEst(x) === "lu", liste: mien("liste"), aime: mien("aime"), manque: x => x.manque?.length, laisse: x => x.laisse?.length };
    const tous = [...B.series, ...B.seuls]; let lot;
    if (etagere) { const la = new Set(etagere.livres), deux = B.series.filter(s => s.livres.filter(x => la.has(x.id)).length > 1); lot = [...deux, ...B.livres.filter(x => la.has(x.id) && !deux.includes(x.s))]; }
    else lot = tous.filter(TESTS[f] || TESTS[""]);
    if (["liste", "aime"].includes(f)) aussi.push(...envies().filter(x => x[f] && !x.serie && !x.livre).sort((a, b) => b[f] - a[f]));  // pas encore dans la bibliothèque
    const cible = B.rayons.findIndex(r => r.id === coin), garde = x => (!g || x.genre === g) && (cible < 0 || x.rayons.has(cible));
    const compte = id => tous.filter(x => TESTS[id](x) && garde(x)).length + (["liste", "aime"].includes(id) ? envies().filter(x => x[id] && !x.serie && !x.livre).length : 0);
    const prendre = id => () => { f = id; retenir("biblio-filtre", f); peindre(); }, onglet = (id, t, n, signe) => h("button", { type: "button", "aria-pressed": String(id === f), onclick: prendre(id) }, signe && icone(signe), t, n > 0 && h("small", {}, String(n)));
    (S.ecran.onglets = () => onglets.replaceChildren(...[...[["", "Tout"], ["encours", "En cours"], ["commencer", "À commencer"], ["lus", "Lus"], ["liste", "À lire"], ["aime", "J'aime"], ["manque", "Il manque des tomes"], ["laisse", "Laissées ainsi"]].map(([id, t]) => { const n = id ? compte(id) : 0; return !id || n || id === f ? onglet(id, t, n) : null; }).filter(Boolean),
      ...mesEtageres().map(t => onglet("e" + t.id, t.nom, t.livres.length, "signet")), mesEtageres().length > 0 && h("button", { type: "button", class: "nouvelle", title: "Créer une étagère", "aria-label": "Créer une étagère", onclick: () => nouvelleEtagere(null, id => { f = "e" + id; retenir("biblio-filtre", f); peindre(); }) }, icone("plus"))].filter(Boolean)))();
    const o = onglets.querySelector("[aria-pressed=true]"); if (o && onglets.scrollWidth > onglets.clientWidth && (o.offsetLeft < onglets.scrollLeft || o.offsetLeft + o.offsetWidth > onglets.scrollLeft + onglets.clientWidth)) onglets.scrollLeft = o.offsetLeft - 40;
    /* la catégorie, puis ses genres, puis les filtres : chaque choix ne propose que ce qui mène quelque part */
    const la = GENRES.filter(([id]) => lot.some(x => x.genre === id) || aussi.some(x => x.oeuvre.genre === id)); if (!la.some(x => x[0] === g)) g = "";
    puces(la); tetiere.hidden = false; colonne.removeAttribute("aria-busy");
    let l = g ? lot.filter(x => x.genre === g) : lot;
    const combien = new Map(); for (const x of l) for (const k of x.rayons) combien.set(k, (combien.get(k) || 0) + 1);
    const coins = B.rayons.map((r, k) => ({ ...r, k, n: combien.get(k) || 0 })).filter(c => c.n); if (!coins.some(c => c.id === coin)) coin = "";
    const aller_ = id => { coin = id; retenir("biblio-coin", coin); enHaut(); peindre(); }, y = colonne.scrollTop;
    colonne.dataset.g = g; colonne.replaceChildren(...allees(coins, coin, aller_)); colonne.scrollTop = y; choix.replaceChildren(choixGenre(coins, coin, aller_));
    if (coin) { const k = coins.find(c => c.id === coin).k; l = l.filter(x => x.rayons.has(k)); }
    const base = l; let actifs = 0;
    const champs = FILTRES.map(([cle, nom, valeurs]) => {
      const utiles = valeurs.filter(v => base.some(v[2])), v = valeurs.find(x => x[0] === plus[cle]); if (v) { actifs++; l = l.filter(v[2]); }
      return utiles.length > 1 || v ? h("select", { class: "champ" + (v ? " actif" : ""), "aria-label": nom, onchange: ev => { ev.target.value ? plus[cle] = ev.target.value : delete plus[cle]; retenir("biblio-plus", Object.keys(plus).length ? JSON.stringify(plus) : ""); peindre(); } }, h("option", { value: "" }, nom), valeurs.filter(x => utiles.includes(x) || x === v).map(x => h("option", { value: x[0], selected: x === v }, x[1]))) : null;
    }).filter(Boolean);
    barre.hidden = !ouvert; barre.replaceChildren(...champs, ...(actifs ? [h("button", { type: "button", class: "lien", onclick: () => { plus = {}; retenir("biblio-plus", ""); peindre(); } }, "Tout effacer")] : []));
    filtrer.hidden = !champs.length; filtrer.setAttribute("aria-pressed", String(ouvert || actifs > 0)); filtrer.setAttribute("aria-expanded", String(ouvert)); filtrer.replaceChildren(icone("ajuster"), actifs ? `Filtres (${actifs})` : "Filtres");
    const neuf = x => x.recent || x.id, quand = x => x.livres ? lu(x).quand : etatDe(x.id).quand, long = x => x.livres ? 200 * x.livres.length : x.pages || 9999;
    const ORDRES = { recent: (a, b) => neuf(b) - neuf(a), note: (a, b) => b.rang - a.rang || parNom(a, b), nom: parNom, auteur: (a, b) => dernierNom(a.auteur).localeCompare(dernierNom(b.auteur), "fr") || parNom(a, b), paru: (a, b) => (b.paru || 0) - (a.paru || 0) || parNom(a, b), lu: (a, b) => quand(b) - quand(a) || parNom(a, b), court: (a, b) => long(a) - long(b) || parNom(a, b) };
    l = [...l].sort(ORDRES[tri]);
    if (["liste", "aime"].includes(f) && tri === "recent") l.sort((a, b) => (envieDe(b.livres ? { s: b } : { x: b })[f] || 0) - (envieDe(a.livres ? { s: a } : { x: a })[f] || 0));  // dans ta liste, « récemment » veut dire : ce que tu viens d'y mettre
    vue.hidden = !!etagere || !l.some(x => x.livres); vue.title = tranche ? "Voir les couvertures" : "Voir les tranches"; vue.setAttribute("aria-label", vue.title); vue.setAttribute("aria-pressed", String(tranche));
    if (!f && !coin) try { localStorage.setItem("tomarr-biblio-forme", JSON.stringify({ genres: la.map(x => x[0]), reprend: reprises.length > 0 })); } catch { /* navigation privée */ }
    dit.textContent = [B.series.length && pluriel(B.series.length, "série"), pluriel(B.livres.length, "livre")].filter(Boolean).join(", ") + (l.length !== tous.length ? `, ${l.length} à l'écran` : "");
    /* la vitrine : tant que rien n'est choisi, ce qui sert le plus souvent */
    const carte = tri_ => x => x.livres ? face(x, tri_ === "note") : unLivre(x, false, tri_ === "note"), simple = !f && !coin && !actifs && l.length > 24, dela = x => !g || x.genre === g;
    const duCoin = x => { const v = B.par.get(x.id); return dela(x) && (cible < 0 || !v || v.rayons.has(cible) || v.s?.rayons.has(cible)); }, reprend = f && f !== "encours" || actifs ? [] : reprises.filter(duCoin);  // ce que tu lis reste en tête, dans chaque catégorie et chaque genre
    vitrine.hidden = !simple && !reprend.length; vitrine.replaceChildren(...(reprend.length ? [rangee("Reprendre", reprend, lecture, null, "lectures")] : []));
    if (simple) {
      const par = ordre => [...l].sort(ORDRES[ordre]), trier = v => () => { tri = v; choixTri.value = v; localStorage.setItem("tomarr-tri-biblio", v); peindre(); onglets.closest(".tetiere").scrollIntoView({ block: "start", behavior: doux.matches ? "auto" : "smooth" }); };
      const mieux = par("note").filter(x => x.rang && !ouEnEst(x)).slice(0, 240), neufs = derniers.filter(dela);
      vitrine.append(...[neufs.length > 3 && rangee("Derniers ajouts", neufs, nouveaute, trier("recent"), g === "audio" ? "carres" : ""), mieux.length > 5 && rangee("Les mieux notés que tu n'as pas lus", mieux, carte("note"), trier("note"), g === "audio" ? "carres" : "")].filter(Boolean));
    }
    const tete = etagere && h("p", { class: "etagere-tete" }, h("button", { type: "button", class: "lien", onclick: () => nouvelleEtagere(etagere, () => peindre()) }, "Renommer ou supprimer l'étagère"));
    const dehors = aussi.filter(x => dela(x.oeuvre)), zone = h("div", {});
    if (!l.length && !dehors.length) return place.replaceChildren(...[tete, h("div", { class: "vide" }, h("p", {}, etagere ? "Cette étagère est vide. Ouvre un livre ou une série, puis « Étagères »." : f === "liste" ? "Ta liste est vide. Touche le signet d'une couverture pour l'y ajouter." : f === "aime" ? "Touche le cœur d'une couverture pour la retrouver ici." : actifs || coin ? "Rien ne correspond à ces choix." : B.pret ? "Rien ici pour l'instant." : "Grimmory ne répond pas encore, la bibliothèque arrive."), actifs > 0 && h("button", { type: "button", class: "bouton doux", onclick: () => { plus = {}; retenir("biblio-plus", ""); peindre(); } }, "Effacer les filtres"))].filter(Boolean));
    if (tranche && !vue.hidden) zone.append(h("ul", { class: "rayonnage" }, l.filter(x => x.livres).map(ligne))); else if (l.length) grandMur(zone, l, carte(tri), g === "audio", deja);
    place.replaceChildren(...[tete, l.length && zone, dehors.length && h("section", { class: "groupe" }, h("div", { class: "groupe-tete" }, h("h2", {}, "Pas encore dans la bibliothèque")), mur(dehors.map(x => livre({ ...x.oeuvre, aime: !!x.aime, liste: !!x.liste })), g === "audio"))].filter(Boolean));
  }
  const lireVitrine = async () => { const r = await api("alire").catch(() => null); if (r) { reprises = r.reprendre; derniers = r.neufs; vitrineLue = true; } };
  S.ecran.revenir = async () => { await Promise.all([lireBiblio(), lireLectures(), lireEnvies(), lireVitrine()]).catch(() => {}); if (S.ecran?.vue === "collection") rafraichir(); };  // de retour d'un livre : ce qui a été lu se voit
  /* rien ne se déplace : le mur garde sa longueur, chaque rangée sa place */
  const rafraichir = () => {
    if (signature === empreinte()) return; const y = scrollY, cartes = () => [...place.querySelectorAll(".mur>.livre")], nom = c => c.querySelector(".nom")?.textContent, haut = c => c.getBoundingClientRect().top;
    const avant = y ? cartes() : [], k = avant.findIndex(c => c.getBoundingClientRect().bottom > 90), vu = k >= 0 && haut(avant[k]) < innerHeight && { nom: nom(avant[k]), haut: haut(avant[k]) };
    memesRangs(vitrine, () => peindre(place.querySelector(".mur")?.children.length)); signature = empreinte(); if (!y) return; ranger();
    /* ce qui a changé plus haut ne pousse pas ce que l'on regardait */
    const meme = vu && cartes().map((c, i) => ({ c, ecart: Math.abs(i - k) })).filter(x => nom(x.c) === vu.nom).sort((a, b) => a.ecart - b.ecart)[0]; scrollTo(0, meme ? scrollY + haut(meme.c) - vu.haut : y);
  };
  let signature = ""; const empreinte = () => JSON.stringify([L?.livres, etageres(), quandB, envies().map(x => [x.cle, x.aime, x.liste]), reprises.map(x => [x.id, x.avance]), derniers.map(x => x.id)]);
  if (B && L && vitrineLue) { peindre(); signature = empreinte(); } else attendre();
  try { await Promise.all([lireBiblio(), lireLectures().catch(() => null), lireEnvies().catch(() => null), lireVitrine()]); if (j === S.jeton) rafraichir(); } catch (x) { dit.className = "dit ko"; dit.textContent = majuscule(x.message); }
}

/* ---------- une série à soi : reprendre, voir ses tomes, demander ceux qui manquent ---------- */
export const genresDe = x => (B?.rayons || []).filter((_, k) => x.rayons?.has(k)).slice(0, 3).map(r => r.nom);
async function vueSerie(e) {
  const k = cleSerie(e.dessin, e.nom);
  if (!B) { cadre("serie", h("div", { class: "page" }, h("p", { class: "dit" }, "Lecture…"))); try { await Promise.all([lireBiblio(), lireLectures().catch(() => null)]); } catch (x) { return annoncer(majuscule(x.message), true); } }
  let s = B.tomes.get(k); if (!s) return S.vues.collection({});
  const titre = h("div"), actions = h("div", { class: "agir" }), tomes = h("section", { class: "bloc" }), autour = h("div", { class: "autour" }), face_ = h("div", { class: "face" }, image(s.image, s.nom, true, "grande", s.auteur));
  const j = cadre("serie", h("div", { class: "page" }, retour(), h("article", { class: "fiche" }, h("div", { class: "cote" }, face_), h("div", { class: "propos" }, titre, actions, tomes)), autour)); couleur(s.genre); let tousVus = false;
  teinteDe(s.image).then(c => { if (c && j === S.jeton) teindre(c); });
  const agir = f => async ev => { const b = ev.currentTarget; b.disabled = true; try { await f(); } catch (x) { annoncer(majuscule(x.message), true); } b.disabled = false; };
  const relire = async () => { await lireBiblio(true); s = B.tomes.get(k) || s; if (j === S.jeton) peindre(); };
  function peindre() {
    const l = lectureDe(s), t = l.suivant, ids = s.livres.map(x => x.id), manque = s.manque || [], reste = aDemander(s), audio = s.genre === "audio";
    titre.replaceChildren(h("h1", { translate: "no" }, s.nom), h("p", { class: "auteurs" }, auteurs((s.auteur || "").split(", ").filter(Boolean), { genre: s.genre, refs: s.oeuvre?.refs })), h("p", { class: "faits" }, etoile(s.note), [NOMS[s.genre], ...genresDe(s).slice(0, 2), s.etat, s.demande?.suivre && s.etat !== "Terminée" && "suivie", l.lus && (l.lus === l.n ? "tout lu" : `${l.lus} lu${l.lus > 1 ? "s" : ""}`), s.prochain && `${unite(s)} ${num(s.prochain.numero)} le ${dateFr(s.prochain.date)}`].filter(Boolean).join(", ")));
    const principal = t?.lisible && h("button", { type: "button", class: "bouton", onclick: () => lire(t.id, t.genre) }, icone(audio ? "ecouter" : "lecture"), l.etat === "lu" ? `Relire le ${unite(s)} ${num(t.numero)}` : l.ouvert ? `Continuer le ${unite(s)} ${num(t.numero)}` : l.lus ? `Lire le ${unite(s)} ${num(t.numero)}` : `Commencer le ${unite(s)} ${num(t.numero)}`);
    const suivie = s.demande?.suivre, faire = f => async () => { await f(); if (j === S.jeton) peindre(); };
    actions.replaceChildren(...[principal, s.livres.some(x => x.lisible) && geste("telecharger", "Télécharger", () => garderSerie(s, l.etat === "lu" ? null : t)), duo({ s }, () => peindre()), plus(s.nom, () => [
      s.oeuvre && s.etat !== "Terminée" && (modere() || !suivie) && { signe: suivie ? "coche" : "cloche", nom: suivie ? "Ne plus suivre la série" : "Suivre la série", detail: suivie ? "Les nouveautés ne seront plus demandées" : `Chaque nouveau ${unite(s)} sera demandé`, f: async () => { if (s.demande && modere()) await api("demandes/" + s.demande.id, "PATCH", { suivre: !suivie }); else await api("demandes", "POST", { oeuvre: s.oeuvre, choix: "futurs", suivre: true }); annoncer(suivie ? `Tu ne suis plus ${s.nom}` : `${s.nom} : chaque nouveau ${unite(s)} sera demandé`); await relire(); } },
      l.lus < l.n && { signe: "coche", nom: "Tout marquer comme lu", f: faire(async () => { await marquer(ids, "lu"); annoncer(`${s.nom} : tout est marqué comme lu`); }) },
      l.etat && { signe: "recharger", nom: "Tout remettre à non lu", f: faire(async () => { await marquer(ids, "nonlu"); annoncer(`${s.nom} : remise à zéro`); }) },
      { signe: "listes", nom: "Ajouter à une liste", f: () => classer({ s }, s.nom) },
      mesEtageres().length > 0 && { signe: "etagere", nom: "Étagères", detail: "Ranger toute la série", f: () => choisirEtageres(ids, s.nom) },
      !audio && { signe: "liseuse", nom: "Envoyer sur ma liseuse", f: () => envoyerSerie(s.nom, s.livres, l.etat === "lu" ? null : t) },
      s.laisse?.length > 0 && { signe: "plus", nom: "Compléter la série", detail: `Il manque ${tirages(s.laisse)}`, f: async () => { await ecarter("serie", s.genre, s.nom, false); await relire(); } },
      admin() && !audio && { signe: "appareil", nom: "Changer les couvertures", f: async () => changerCouverture(await api("livre/" + s.livres[0].id), { relire, montrer: src => charger(src.startsWith("/api/couverture/") ? vignette(src, "grande") : src).then(i => { if (j === S.jeton) { face_.replaceChildren(i); asseoir(i); } }, () => {}) }, true) },
      s.oeuvre && { signe: "boussole", nom: "Voir la fiche complète", detail: "Résumé, auteur, livres proches", f: () => aller({ vue: "fiche", oeuvre: s.oeuvre, numero: null }) },
      admin() && { signe: "croix", nom: "Ce n'est pas la bonne série", detail: "Elle s'en va, la vraie est cherchée", sur: `Retirer ${pluriel(ids.length, unite(s))} et chercher la vraie série ?`, f: async () => { const r = await api("serie/mauvaise", "POST", { livres: ids }); annoncer(r.restent ? `${pluriel(r.retires, "fichier")} en cours de retrait. Le reste n'est pas venu de Tomarr` : "La série s'en va, Tomarr cherche la vraie"); aller({ vue: "demandes" }); } }])].filter(Boolean));
    const m = new Map(s.livres.map(x => [x.numero, unLivre(x, true)])); for (const n of manque) if (!m.has(n)) m.set(n, h("div", { class: "livre absent" }, h("button", { type: "button", class: "ouvrir", title: reste.includes(n) ? `Demander le ${unite(s)} ${num(n)}` : null, onclick: () => demander(s.oeuvre, { numero: n, apres: relire }) }, h("span", { class: "dos" }, h("span", { class: "trou" }, icone(reste.includes(n) ? "plus" : "coche"), reste.includes(n) ? "Demander" : "Demandé")), h("span", { class: "nom" }, `${majuscule(unite(s))} ${num(n)}`))));
    const rangs = [...m].sort((a, b) => a[0] - b[0]), { debut, fin, court } = autourDe(tomes, rangs.length, rangs.findIndex(x => x[0] === t?.numero), tousVus, { serre: true, lignes: 3, avant: false });
    tomes.replaceChildren(h("div", { class: "bloc-tete" }, h("h2", {}, pluriel(s.livres.length, unite(s))), manque.length > 0 && h("span", { class: "dit" }, (manque.length > 1 ? `il en manque ${manque.length}` : `il manque ${tirages(manque)}`) + (!reste.length ? ", déjà demandé" + (manque.length > 1 ? "s" : "") : "")), manque.length > 0 && s.oeuvre && h("button", { type: "button", class: "lien", onclick: () => demander(s.oeuvre, { apres: relire }) }, !reste.length ? "Modifier la demande" : manque.length > 1 ? "Les demander" : "Le demander")), niveler(h("div", { class: "mur serre" + (audio ? " carres" : "") }, rangs.slice(debut, fin).map(x => x[1]))), ...(court ? [montrerTout(`Montrer les ${pluriel(rangs.length, unite(s))}`, () => { tousVus = true; peindre(); })] : []));
  }
  const vu = () => JSON.stringify([s.livres.map(x => [x.id, x.image, etatDe(x.id)]), s.manque, s.demande, envieDe({ s })]);
  S.ecran.revenir = () => { const avant = vu(); lireLectures(true).then(() => { if (S.ecran?.noeud.isConnected && S.ecran.vue === "serie") { s = B?.tomes.get(k) || s; if (vu() !== avant) peindre(); } }).catch(() => {}); };
  peindre(); alentours(autour, oeuvreDe({ s }), chezMoi); lireLectures(quandL < Date.now() - 6e4).then(() => { if (j === S.jeton) peindre(); }).catch(() => {});
}

/* ---------- ce que je cherche est chez moi ? la réponse vient pendant qu'on tape ---------- */
export const deuxPortees = (q, ici, n) => h("div", { class: "portees", role: "group", "aria-label": "Où chercher ?" }, [["chez", "Dans la bibliothèque", "collection"], ["recherche", "À ajouter", "boussole"]].map(([v, t, i]) => h("button", { type: "button", "aria-pressed": String(v === ici), onclick: () => v !== ici && aller({ vue: v, q: S.ecran.q || q, genre: "tout", tape: history.state?.tape }, true) }, icone(i), h("span", {}, t), v === "chez" && n !== null && h("b", {}, String(n)))));
function vueChez(e) {
  const tete = h("div"), place = h("div", { class: "resultats" }), dit = h("p", { class: "sr", role: "status" });
  const j = cadre("chez", dit, h("div", { class: "page" }, tete, place)), { champ, effacer } = monter(), ecran = S.ecran; couleur(null);
  if (document.activeElement !== champ) champ.value = e.q; effacer.hidden = false;
  let ailleurs = null, minuterie = null;
  const rangees = (titre, l, carte, carres) => { if (!l.length) return null; return h("section", { class: "groupe" }, h("div", { class: "groupe-tete" }, h("h2", {}, titre), l.length > 12 && h("span", { class: "dit" }, String(l.length))), couler(mur([], carres), l, carte)); };
  ecran.chercher = (q, tout) => {
    ecran.q = q; clearTimeout(minuterie); const r = trouver(q);
    tete.replaceChildren(deuxPortees(q, "chez", r.n)); dit.textContent = r.n ? pluriel(r.n, "résultat") + " dans la bibliothèque" : "Rien dans la bibliothèque";
    if (r.n || !B) { ailleurs = null; place.replaceChildren(...[desAuteurs(auteursChezMoi(q)), rangees("Séries", r.series, face), rangees("Livres et tomes", r.livres, x => unLivre(x))].filter(Boolean), ...(B ? [h("p", { class: "ailleurs" }, "Ce n'est pas ça ? ", h("button", { type: "button", class: "lien", onclick: () => aller({ vue: "recherche", q: ecran.q, genre: "tout", tape: history.state?.tape }, true) }, `Chercher « ${q} » à ajouter`))] : [h("p", { class: "dit" }, "Lecture de ta bibliothèque…")])); return; }
    // rien ici : on cherche aussitôt ce qui pourrait s'ajouter, comme avant
    if (!ailleurs) { ailleurs = chercherAilleurs(); place.replaceChildren(h("p", { class: "ailleurs" }, "Tu n'as rien à ce nom. Voici ce que tu peux ajouter."), ailleurs.noeud); }
    minuterie = setTimeout(() => j === S.jeton && ailleurs?.lancer(q), tout ? 0 : 320);
  };
  ecran.chercher(e.q, true); if (!B || !L) Promise.all([lireBiblio(), lireLectures().catch(() => null)]).then(() => { if (j === S.jeton) ecran.chercher(ecran.q, true); }).catch(x => place.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))));
}
/* l'adresse d'une fiche de librairie ou de catalogue : on cherche le livre qu'elle désigne, il n'y a rien à y prendre */
const estFiche = q => /anilist\.co\/manga\/\d|books\.apple\.com\/|audible\.[a-z.]+\/|amazon\.[a-z.]+\/.*(?:dp|product)\/[\dB]|(?:^|\D)97[89]\d{10}(?:\D|$)/i.test(q);
/* on tape dans la barre : la page où l'on est dit où chercher */
let coupure = null;
S.chercher = (texte, entree) => {
  const q = texte.trim(), e = S.ecran; clearTimeout(coupure);
  if (estLien(q) && !estFiche(q) && modere()) { const { champ, effacer } = monter(); champ.value = ""; effacer.hidden = true; champ.blur(); return prendreLien({ url: q }); }  // une adresse collée dans la barre : on ouvre la page au lieu de la chercher
  if (q.length < 2) { if (e?.chercher) { e.taire?.(); if (!q) history.state?.tape ? history.back() : aller({ vue: e.vue === "chez" ? "collection" : "decouvrir" }, true); } return; }
  if (!e?.chercher) { const v = cherchePour(); return aller({ vue: v, q, genre: v === "recherche" ? S.genre : "tout", vif: !entree, tape: true }); }
  if (q === e.q && !entree) return;
  history.replaceState({ ...history.state, q, genre: S.genre }, "", e.vue === "chez" ? "#/chez/" + encodeURIComponent(q) : "#" + encodeURIComponent(q));
  e.chercher(q, entree);
};
Object.assign(S.vues, { collection: vueCollection, serie: vueSerie, chez: vueChez });
