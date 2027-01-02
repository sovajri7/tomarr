import { LOC, tr } from "./langue.js";
export const racine = document.getElementById("racine");
export const GENRES = [["tout", "Tout"], ["livre", "Livres"], ["bd", "BD"], ["comic", "Comics"], ["manga", "Mangas"], ["webtoon", "Webtoons"], ["audio", "Livres audio"]];
export const NOMS = { livre: "Livre", bd: "BD", comic: "Comic", manga: "Manga", webtoon: "Webtoon", audio: "Livre audio" };
/* les langues que l'on peut choisir pour ses livres */
export const PARLEES = [["fr", "Français"], ["en", "Anglais"], ["es", "Espagnol"], ["de", "Allemand"], ["it", "Italien"], ["pt", "Portugais"]];
export const parlee = c => (PARLEES.find(l => l[0] === c)?.[1] || "").toLowerCase(), laLangue = c => (/^[aei]/.test(parlee(c)) ? "l'" : "le ") + parlee(c), deLangue = c => (/^[aei]/.test(parlee(c)) ? "d'" : "de ") + parlee(c);
export const LANGUES = { fr: "Français", en: "Anglais", es: "Espagnol", it: "Italien", de: "Allemand", pt: "Portugais", nl: "Néerlandais", ro: "Roumain", pl: "Polonais", autre: "Autre langue" };
/* ce que toutes les pages partagent */
export const S = { genre: "tout", etat: {}, dernieres: [], jeton: 0, vues: {} };
export const doux = matchMedia("(prefers-reduced-motion: reduce)");

/* ---------- outils ---------- */
export function h(balise, props, ...enfants) {
  const e = document.createElement(balise);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (k === "style") e.style.cssText = v;
    else if (k in e && !["list", "form"].includes(k) && typeof v !== "string") e[k] = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...enfants.flat(3).filter(x => x !== null && x !== undefined && x !== false).map(x => typeof x === "string" ? x.replace(/ (?=[?!:;»])/g, "\u00a0").replace(/« /g, "«\u00a0") : x));  // un « ? » ne passe jamais seul à la ligne
  return e;
}
/* cette page et ses fichiers portent un numéro d'édition ; quand le serveur en annonce un autre, on recharge au prochain changement de page */
export const fichier = nom => new URL(nom, import.meta.url).pathname;
const EDITION = import.meta.url.split("/v/")[1]?.split("/")[0];
const verifier = r => { const e = r.headers.get("x-edition"); if (EDITION && e && e !== EDITION) S.perime = true; return r; };
export async function api(chemin, methode = "GET", corps, signal) {
  let r; try { r = verifier(await fetch("/api/" + chemin, { method: methode, signal, keepalive: methode !== "GET" && (corps ? JSON.stringify(corps).length < 60000 : true), headers: { "X-Tomarr": "1", ...(corps ? { "Content-Type": "application/json" } : {}) }, body: corps ? JSON.stringify(corps) : undefined })); }
  catch (x) { if (x.name === "AbortError") throw x; S.perdu?.(); throw Object.assign(new Error("Pas de connexion. Réessaie quand elle est revenue."), { reseau: true }); }
  if (r.status === 401) { S.demarrer(); throw new Error("Reconnecte-toi."); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(typeof j.detail === "string" ? j.detail : "Le serveur a répondu une erreur " + r.status + "."), { code: r.status });
  return apprendre(j);
}
/* Grimmory lui-même, pour qui s'occupe de la maison : une autre fenêtre, on ne quitte pas Tomarr */
export const chezGrimmory = chemin => S.etat?.lecture && chemin ? `${S.etat.lecture}/${chemin}` : null;
/* ce que la personne connectée a le droit de faire */
export const moi = () => S.etat?.moi || {};
export const modere = () => moi().niveau >= 2, admin = () => moi().niveau >= 3;
/* ouvrir un livre : la page de lecture, ou l'écoute sans quitter la page */
export const lire = (id, genre) => genre === "audio" ? S.ecouter(id) : aller({ vue: "lire", id });
export const sansAccent = t => String(t ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/œ/g, "oe").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
/* une réponse qui arrive ligne par ligne */
export async function* fil(chemin, { corps, signal } = {}) {
  const r = await fetch("/api/" + chemin, { method: corps ? "POST" : "GET", signal, headers: { "X-Tomarr": "1", ...(corps ? { "Content-Type": "application/json" } : {}) }, body: corps ? JSON.stringify(corps) : undefined });
  if (r.status === 401) { S.demarrer(); throw new Error("Reconnecte-toi."); }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "La recherche a échoué (erreur " + r.status + ").");
  const lecteur = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let reste = "";
  try {
    for (;;) {
      const { value, done } = await lecteur.read();
      const lignes = (reste + (value || "")).split("\n"); reste = done ? "" : lignes.pop();
      const l = lignes.filter(Boolean).map(x => apprendre(JSON.parse(x)));
      if (l.length) yield l;  // un paquet peut s'arrêter au milieu d'une ligne : on attend la suite
      if (done) break;
    }
  } finally { lecteur.cancel().catch(() => {}); }
}
/* une connexion peut mourir sans prévenir (un tunnel, le wifi qui passe à la 4G) : au bout de `ms`, on arrête d'attendre */
export function delai(parent, ms) {
  const a = new AbortController(), stop = () => a.abort(); let tard = false; const t = setTimeout(() => { tard = true; stop(); }, ms);
  if (parent?.aborted) stop(); parent?.addEventListener("abort", stop);
  return { signal: a.signal, tard: () => tard, fin() { clearTimeout(t); parent?.removeEventListener("abort", stop); } };
}
export function annoncer(t, ko, geste, long) {  /* geste : [nom, fonction], le temps de se raviser */
  const d = h("div", { class: ko ? "ko" : "" }, t, geste && h("button", { type: "button", onclick: async () => { d.remove(); try { await geste[1](); } catch (x) { annoncer(majuscule(x.message), true); } } }, geste[0]));
  const la = document.getElementById("annonces"); la.append(d); for (const s of ["div:not(.ko)", "div.ko"]) [...la.querySelectorAll(s)].slice(0, -2).forEach(x => x.remove());  // les deux derniers suffisent
  setTimeout(() => d.remove(), ko || geste || long ? 7000 : 3500);
}
export const minuscule = t => t ? t[0].toLowerCase() + t.slice(1) : t;
/* « Parce que tu aimes Dune » : sur une carte étroite, c'est Dune qu'il faut pouvoir lire */
export const pourquoi = r => typeof r === "string" ? r.replace(/^Parce que t(?=u .)/, "T") : r;
export const majuscule = t => t && !t.startsWith("qBit") ? t[0].toUpperCase() + t.slice(1) : t;
export const taille = o => !o ? "taille inconnue" : o > 1e9 ? (o / 1e9).toFixed(1).replace(".", ",") + " Go" : Math.max(1, Math.round(o / 1e6)) + " Mo";
export const num = n => String(n).replace(".", ",");
export const duree = m => m ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}` : null;
export const jours = t => { const j = Math.floor((Date.now() / 1000 - t) / 86400); return j < 1 ? "aujourd'hui" : j === 1 ? "hier" : j < 31 ? `il y a ${j} jours` : j < 365 ? `il y a ${Math.round(j / 30)} mois` : `il y a ${Math.floor(j / 365)} an${j >= 730 ? "s" : ""}`; };
export const pluriel = (n, un, des) => `${n.toLocaleString("fr-FR")} ${n > 1 ? des || un + "s" : un}`;
export const dateFr = d => new Date(d + "T12:00:00").toLocaleDateString(LOC, { day: "numeric", month: "long", year: "numeric" });
/* un webtoon se lit par chapitres : leur titre, écrit au rangement, le dit */
export const mesure = titre => /- Chapitre \d/.test(titre || "") ? "Chapitre" : "Tome";
export const lettre = titre => mesure(titre) === "Tome" ? "T" : "Ch. ", unites = (n, titre) => pluriel(n, mesure(titre).toLowerCase());
export function tirages(l, lettre = "T") {  /* [1,2,3,7] donne « T1 à T3, T7 » */
  const r = [];
  for (const n of [...l].sort((a, b) => a - b)) { const d = r[r.length - 1]; if (d && n === d[1] + 1) d[1] = n; else r.push([n, n]); }
  const t = r.map(([a, b]) => a === b ? lettre + num(a) : `${lettre}${num(a)} à ${lettre}${num(b)}`);
  return t.slice(0, 4).join(", ") + (t.length > 4 ? "…" : "");
}
const TRACES = {
  deux: "M4 5.5h6.5v13H4zM13.5 5.5H20v13h-6.5z",
  telephone: "M8.5 2.8h7A1.7 1.7 0 0117.2 4.5v15a1.7 1.7 0 01-1.7 1.7h-7a1.7 1.7 0 01-1.7-1.7v-15A1.7 1.7 0 018.5 2.8zM11 18.2h2",
  liseuse: "M7.5 3.5h9A1.5 1.5 0 0118 5v14a1.5 1.5 0 01-1.5 1.5h-9A1.5 1.5 0 016 19V5a1.5 1.5 0 011.5-1.5zM9 8h6M9 11h6M9 14h3.5",

  lecture: "M8 5.5v13l10.5-6.5z", pauser: "M8.5 5.5v13M15.5 5.5v13", recule30: "M3.500 12.500a8.600 8.600 0 108.600-8.600 9 9 0 00-6.300 2.600L3.500 8.700M3.500 4v4.700h4.700", avance30: "M20.500 12.500a8.600 8.600 0 11-8.600-8.600 9 9 0 016.300 2.600l2.300 2.200M20.500 4v4.700h-4.700", recule: "M11 6L5 12l6 6M19 6l-6 6 6 6", avance: "M13 6l6 6-6 6M5 6l6 6-6 6",
  ecouter: "M4.5 15a7.5 7.5 0 0115 0M4.5 15v3.5h3V14h-3zM19.5 15v3.5h-3V14h3z", texte: "M4 18L8.5 6h1L14 18M5.8 14h6.4M15 18l2.8-7h.9L21.5 18M16.1 15.5h4.4",
  pleinecran: "M4.5 9V4.5H9M15 4.5h4.5V9M19.5 15v4.5H15M9 19.5H4.5V15", partager: "M12 15V4M8 7.5L12 4l4 3.5M6 11v8.5h12V11", personne: "M12 11.5a3.8 3.8 0 100-7.6 3.8 3.8 0 000 7.6zM4.5 20a7.5 7.5 0 0115 0", personnes: "M9 11.5a3.3 3.3 0 100-6.6 3.3 3.3 0 000 6.6zM2.8 19a6.3 6.3 0 0112.4 0M15.5 5.2a3.3 3.3 0 010 6.1M17.5 13.6a6.3 6.3 0 013.7 5.4",
  etagere: "M4 19.5h16M6 19.5v-13h3.5v13M9.5 8.5H13v11M14.2 9.3l3.2-.9 2.9 10.7", signet: "M7 4h10v16l-5-4-5 4z", listes: "M4.5 6.5h.01M9 6.5h10.5M4.5 12h.01M9 12h10.5M4.5 17.5h.01M9 17.5h10.5", cadenas: "M6.5 11h11v8.5h-11zM9 11V8.2a3 3 0 016 0V11M12 14.5v1.6", corriger: "M5 19l1-4L16.5 4.5l3 3L9 18z", telecharger: "M12 4v11M7.5 11L12 15.5 16.5 11M5 19.5h14", corbeille: "M5 7h14M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13M10.5 11v5M13.5 11v5",
  sommaire: "M8.5 6H20M8.5 12H20M8.5 18H20M4 6v.01M4 12v.01M4 18v.01", minuteur: "M12 20.5a7.5 7.5 0 100-15 7.5 7.5 0 000 15zM12 9v4l2.5 1.5M9.5 2.5h5", ajuster: "M4 7h9M17 7h3M4 17h3M11 17h9M15 9.5v-5M9 19.5v-5", sortir: "M14 5H5v14h9M10 12h10M17 8.5L20.5 12 17 15.5",
  calendrier: "M4.5 6h15v13.5h-15zM4.5 10.5h15M8.5 3.5V8M15.5 3.5V8M8.5 14.5h3",
  amphore: "M9 4h6M10 4v3c-3 1.5-4.5 4-4.5 6.5C5.5 17 8 20 12 20s6.5-3 6.5-6.5C18.5 11 17 8.5 14 7V4M6.2 11h11.6",
  arc: "M3.5 18a8.5 8.5 0 0117 0M7 18a5 5 0 0110 0M10.5 18a1.5 1.5 0 013 0",
  balance: "M12 4v16M8 20h8M5 7h14M5 7l-2.5 6.5a2.8 2.8 0 005 0zM19 7l-2.5 6.5a2.8 2.8 0 005 0z",
  berceau: "M4 10.5h16a8 8 0 01-16 0zM12 10.5V4.5a7.5 7.5 0 018 6M7 20.5c3.2 1.2 6.8 1.2 10 0",
  bougie: "M9 11h6v9H9zM6.5 20h11M12 8.5c-1.4 0-2.3-.9-2.3-2C9.7 5 12 3 12 3s2.3 2 2.3 3.5c0 1.1-.9 2-2.3 2zM12 8.5V11",
  cape: "M8.5 4.5h7M8.5 4.5C8 10 6.5 15 4.5 19.5c5-1.5 10-1.5 15 0C17.5 15 16 10 15.5 4.5M12 9v6.5",
  carte: "M4 6.5l5.5-2 5 2 5.5-2v13l-5.5 2-5-2-5.5 2zM9.5 4.5v13M14.5 6.5v13",
  casque: "M4.5 15a7.5 7.5 0 0115 0M3 15h18M8 15v2a4 4 0 008 0v-2",
  chapeau: "M3 14.5c2.5 3.7 15.5 3.7 18 0-1.5 0-3 .5-4 .8C16.5 11 16 7 14.5 6.5c-1-.3-1.5.7-2.5.7s-1.5-1-2.5-.7C8 7 7.5 11 7 15.3c-1-.3-2.5-.8-4-.8z",
  sorcier: "M13.5 3.5L8 16M13.5 3.5l3 12.5M3.5 18.2c4-2.7 13-2.7 17 0-4 2.2-13 2.2-17 0zM9.5 12.5c2 .7 4 .7 6 0",
  chauvesouris: "M12 8.5l1.2-2v2c2-2.3 5-3 8.3-2.5-1 2-1.2 4-.7 6-1.7-.7-3.1-.3-4.1 1-.9-.7-2-.5-2.7.5L12 17l-2-3.5c-.7-1-1.8-1.2-2.7-.5-1-1.3-2.4-1.7-4.1-1 .5-2 .3-4-.7-6 3.3-.5 6.3.2 8.3 2.5v-2z",
  couronne: "M4 18V7.5l4.5 4L12 5l3.5 6.5 4.5-4V18z",
  crane: "M12 4a7.5 7.5 0 00-7.5 7.5c0 2.5 1.2 4 3 5V20h9v-3.5c1.8-1 3-2.5 3-5A7.5 7.5 0 0012 4zM9 11.5v.01M15 11.5v.01M10.5 17.5V20M13.5 17.5V20",
  crayon: "M5 19l1-4.5L16.5 4 20 7.5 9.5 18zM14 6.5l3.5 3.5",
  pouls: "M3 12.5h4l2-5.5 3.5 11 2.5-7.5 1.5 2H21",
  courriel: "M4 6h16v12H4zM4.5 6.5L12 13l7.5-6.5", tasse: "M5 9h11v5.5a4.5 4.5 0 01-4.5 4.5h-2A4.5 4.5 0 015 14.5zM16 10.5h1.7a2.3 2.3 0 010 4.6H16M8.5 3v2.5M12.5 3v2.5",
  de: "M5 5h14v14H5zM9 9v.01M15 9v.01M12 12v.01M9 15v.01M15 15v.01",
  github: "M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12", kofi: "M11.351 2.715c-2.7 0-4.986.025-6.83.26C2.078 3.285 0 5.154 0 8.61c0 3.506.182 6.13 1.585 8.493 1.584 2.701 4.233 4.182 7.662 4.182h.83c4.209 0 6.494-2.234 7.637-4a9.5 9.5 0 0 0 1.091-2.338C21.792 14.688 24 12.22 24 9.208v-.415c0-3.247-2.13-5.507-5.792-5.87-1.558-.156-2.65-.208-6.857-.208m0 1.947c4.208 0 5.09.052 6.571.182 2.624.311 4.13 1.584 4.13 4v.39c0 2.156-1.792 3.844-3.87 3.844h-.935l-.156.649c-.208 1.013-.597 1.818-1.039 2.546-.909 1.428-2.545 3.064-5.922 3.064h-.805c-2.571 0-4.831-.883-6.078-3.195-1.09-2-1.298-4.155-1.298-7.506 0-2.181.857-3.402 3.012-3.714 1.533-.233 3.559-.26 6.39-.26m6.547 2.287c-.416 0-.65.234-.65.546v2.935c0 .311.234.545.65.545 1.324 0 2.051-.754 2.051-2s-.727-2.026-2.052-2.026m-10.39.182c-1.818 0-3.013 1.48-3.013 3.142 0 1.533.858 2.857 1.949 3.897.727.701 1.87 1.429 2.649 1.896a1.47 1.47 0 0 0 1.507 0c.78-.467 1.922-1.195 2.623-1.896 1.117-1.039 1.974-2.364 1.974-3.897 0-1.662-1.247-3.142-3.039-3.142-1.065 0-1.792.545-2.338 1.298-.493-.753-1.246-1.298-2.312-1.298",
  ecran: "M3.5 5h17v11.5h-17zM9 20h6M12 16.5V20",
  feuille: "M7 17.5C3.5 11 9 5 19.5 4.5 20 14.5 13.5 21 7 17.5zM4.5 20.5c1.7-4 4.5-7.2 8.5-9.5",
  foule: "M12 11.2a2.8 2.8 0 100-5.6 2.8 2.8 0 000 5.6zM7.5 19c0-3 1.8-4.8 4.5-4.8s4.5 1.8 4.5 4.8M5.7 11.5a2 2 0 010-4M18.3 11.5a2 2 0 000-4M2.7 17c0-1.7.8-2.9 2.3-3.3M21.3 17c0-1.7-.8-2.9-2.3-3.3",
  langues: "M3.5 5h10.5v8H9l-2.7 2.5V13H3.5zM17 9h3.5v8h-1.8v2.5L15.5 17H11v-1",
  lunettes: "M9.7 12.5c1.5-1 3.1-1 4.6 0M6.5 16a3.2 3.2 0 100-6.4 3.2 3.2 0 000 6.4zM17.5 16a3.2 3.2 0 100-6.4 3.2 3.2 0 000 6.4zM3.3 12.5L5 7M20.7 12.5L19 7",
  mallette: "M4 8h16v11H4zM9 8V5h6v3M4 12.5h16",
  manette: "M8 7.5h8a5 5 0 015 5.5c0 2.7-1 4.5-2.3 4.5-1.7 0-2-2.5-3.7-2.5H9c-1.7 0-2 2.5-3.7 2.5C4 17.5 3 15.7 3 13a5 5 0 015-5.5zM8 9.7v3.2M6.4 11.3h3.2M15.3 10v.01M17.2 12.2v.01",
  medaille: "M12 21a5.5 5.5 0 100-11 5.5 5.5 0 000 11zM9.2 10.7L6 3.5h4l2 4.5 2-4.5h4l-3.2 7.2",
  micro: "M12 14.5a3 3 0 003-3v-5a3 3 0 00-6 0v5a3 3 0 003 3zM6.5 11.5a5.5 5.5 0 0011 0M12 17v3.5M9 20.5h6",
  note: "M9 17.5V5.5l10-2v12M9 17.5a2.5 2.5 0 11-5 0 2.5 2.5 0 015 0zM19 15.5a2.5 2.5 0 11-5 0 2.5 2.5 0 015 0z",
  patte: "M12 12.5c-2.3 0-4.8 2.3-4.8 4.7 0 1.4 1 2.3 2.4 2.3 1 0 1.6-.5 2.4-.5s1.4.5 2.4.5c1.4 0 2.4-.9 2.4-2.3 0-2.4-2.5-4.7-4.8-4.7zM5.2 12.3v-1.1M9.3 8.3V6.9M14.7 8.3V6.9M18.8 12.3v-1.1",
  pieces: "M12 9.5c4 0 7-1.1 7-2.5s-3-2.5-7-2.5S5 5.6 5 7s3 2.5 7 2.5zM5 7v5c0 1.4 3 2.5 7 2.5s7-1.1 7-2.5V7M5 12v5c0 1.4 3 2.5 7 2.5s7-1.1 7-2.5v-5",
  poing: "M6 10.5V8a1.5 1.5 0 013 0V6.5a1.5 1.5 0 013 0V7a1.5 1.5 0 013 0v1a1.5 1.5 0 013 0v5.5c0 3.5-2 6-6 6s-6-2.5-6-5.5zM6 10.5c0 1.5 1 2 2.5 2H12M9 8v2M12 7v3M15 8v2",
  porte: "M6.5 20V5.5L16 3.5V20M4 20h16M12.8 12v.01",
  robot: "M5 9h14v10H5zM12 9V5M9 13v.01M15 13v.01M9.5 16h5M2.5 12.5v3M21.5 12.5v3",
  sabre: "M4 20l3.3-3.3M5.5 14.7l3.8 3.8M8.3 15.7C14 12.3 18 8.5 20.5 3.5c-5 2.3-9.5 6-13 11.2",
  soleil: "M12 16a4 4 0 100-8 4 4 0 000 8zM12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6L7 7M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4",
  tribune: "M6 10.5h12L16.5 20h-9zM12 10.5V7M12 7a1.7 1.7 0 100-3.4A1.7 1.7 0 0012 7zM9.5 14.5h5",
  filtre: "M4 6h16M7 12h10M10 18h4",
  poche: "M8 3h8a1.5 1.5 0 011.5 1.5v15A1.5 1.5 0 0116 21H8a1.5 1.5 0 01-1.5-1.5v-15A1.5 1.5 0 018 3zM12 7v7M9.3 11.5L12 14.2l2.7-2.7M9.5 17.5h5",
  nuage: "M7.5 18h9.2a3.8 3.8 0 00.8-7.5A5.6 5.6 0 0012.2 6c-1 0-2 .3-2.8.8M7 9.6A4.3 4.3 0 007.5 18M4 4l16 16",
  bas: "M6 9.5l6 6 6-6",
  glisser: "M9 6v.01M9 12v.01M9 18v.01M15 6v.01M15 12v.01M15 18v.01",
  points: "M6 12a1 1 0 11-2 0 1 1 0 012 0zM13 12a1 1 0 11-2 0 1 1 0 012 0zM20 12a1 1 0 11-2 0 1 1 0 012 0z", plus: "M12 5v14M5 12h14", copier: "M9 9h10.5v10.5H9zM15 9V4.5H4.5V15H9", coche: "M5 12.5l4.5 4.5L19 7.5", cloche: "M6 16.5V11a6 6 0 0112 0v5.5l1.5 2h-15zM10 21h4", loupe: "M10.5 17a6.5 6.5 0 100-13 6.5 6.5 0 000 13zM15.5 15.5L21 21",
  gauche: "M14.5 5.5L8 12l6.5 6.5", droite: "M9.5 5.5L16 12l-6.5 6.5", croix: "M6 6l12 12M18 6L6 18", recharger: "M19 12a7 7 0 1 1-2.05-4.95L19 9.1M19 4.6v4.5h-4.5",
  collection: "M4 5.5h4v14H4zM10 4.5h4v15h-4zM16.2 6.4l3.6-.9 3 13.2-3.6.9z", demandes: "M3.5 19.5h17M5 16.2a7 7 0 0114 0zM12 9.2V6.1M9.5 5.8h5", telechargements: "M12 4v11M7 10.5l5 5 5-5M5 20h14",
  livre: "M12 6.5C10 5 7 4.5 4 5v13.5c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5V5c-3-.5-6 0-8 1.5zM12 6.5V20", bd: "M4 4.5h16v15H4zM4 12h16M11 4.5V12M14.5 12v7.5", manga: "M6 4h12v16H6zM15 4v16M8.5 8h3.5M8.5 11.5h3.5",
  webtoon: "M8 3h8a1.5 1.5 0 011.5 1.5v15A1.5 1.5 0 0116 21H8a1.5 1.5 0 01-1.5-1.5v-15A1.5 1.5 0 018 3zM12 7.5V15M9.5 12.5L12 15l2.5-2.5", audio: "M4.5 15v-3a7.5 7.5 0 0115 0v3M4.5 14h3v6H6a1.5 1.5 0 01-1.5-1.5zM19.5 14h-3v6H18a1.5 1.5 0 001.5-1.5z",
  plume: "M5 19.5C5 10.5 10 5 19.5 4.5c0 9.5-5 14.5-14.5 15zM5 19.5l8-8", colonne: "M4 9l8-5 8 5zM6.5 11.5v5.5M12 11.5v5.5M17.5 11.5v5.5M4 20h16",
  enquete: "M4.5 14.5c.4-1.2.5-2 .5-3a7 7 0 0114 0c0 1.6-.1 3-.4 4.5M7.5 18c.9-2.2 1-4.3 1-6.5a3.5 3.5 0 017 0c0 3-.4 5.5-1.4 8M12 11.5c0 3.4-.5 6-1.7 8.5",
  planete: "M12 17.5a5.5 5.5 0 100-11 5.5 5.5 0 000 11zM7 14.3c-3 1.9-4.8 3.5-4.3 4.3.7 1.2 5.5-.7 10.7-4.2s8.7-7.2 8-8.4c-.5-.8-2.7-.3-5.7 1.1", coeur: "M12 20S4 15.2 4 9.7A4.2 4.2 0 0112 7.7a4.2 4.2 0 018 2C20 15.2 12 20 12 20z",
  eclair: "M13 3L5.5 13.5H11L10 21l8-11h-5.5z", ourson: "M12 20a7 7 0 100-14 7 7 0 000 14zM6.9 8.2A2.5 2.5 0 119.6 5.7M17.1 8.2a2.5 2.5 0 10-2.7-2.5M9.7 11.5v.01M14.3 11.5v.01M10 15.2c1.2 1 2.8 1 4 0",
  masque: "M5 5c4.5 1.6 9.5 1.6 14 0v7c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9zM8.5 10.5h2M13.5 10.5h2M9 14.5c1.8 1.7 4.2 1.7 6 0", portrait: "M5 4h14v16H5zM12 12.5a2.6 2.6 0 100-5.2 2.6 2.6 0 000 5.2zM7.8 17.3c.6-2 2.2-3 4.2-3s3.6 1 4.2 3",
  sablier: "M7 4h10M7 20h10M8 4c0 4 2 5.5 4 8-2 2.5-4 4-4 8M16 4c0 4-2 5.5-4 8 2 2.5 4 4 4 8", bouclier: "M12 3.5c2.5 1.8 5 2.6 8 2.7 0 7-2.5 11.8-8 14.3-5.5-2.5-8-7.3-8-14.3 3-.1 5.5-.9 8-2.7zM12 8.5l1.2 2.5 2.8.3-2 1.9.5 2.8-2.5-1.4L9.5 16l.5-2.8-2-1.9 2.8-.3z", comic: "M12 2.5l2 3.8 4-1.8-.6 4.2 4.1.8-3 3 3 3-4.1.8.6 4.2-4-1.8-2 3.8-2-3.8-4 1.8.6-4.2-4.1-.8 3-3-3-3 4.1-.8L6 4.5l4 1.8z",
  monter: "M12 19V6M6.5 11.5L12 6l5.5 5.5", descendre: "M12 5v13M6.5 12.5L12 18l5.5-5.5", disque: "M12 4v10M8 10.5l4 4 4-4M4 15.5V20h16v-4.5", ranger: "M4 4.5h4v15H4zM10 4.5h4v15h-4zM16 8.5l3.7-1 3 11-3.7 1z", horloge: "M12 20.5a8.5 8.5 0 100-17 8.5 8.5 0 000 17zM12 7.5V12l3.2 2",
  bulle: "M4 5.5h16v11h-8.5L7.5 20v-3.5H4z", tete: "M9 20.5v-3H7.5A1.5 1.5 0 016 16v-2.2H4.5L6 10.5C6 6.5 8.8 4 12.5 4S19 6.8 19 10.5c0 2.5-1.2 4.2-2.5 5.5v4.5M12.5 8v5M10 10.5h5",
  atome: "M12 12v.01M12 8c5 0 9 1.8 9 4s-4 4-9 4-9-1.8-9-4 4-4 9-4zM8.5 10c2.5-4.3 6-6.9 7.9-5.8s1.6 5.5-.9 9.8-6 6.9-7.9 5.8S6 14.3 8.5 10z", courbe: "M4 4v16h16M7.5 15l3.5-4 3 2.5 5-6M15.5 7.5H19V11",
  prise: "M9 3.5v4M15 3.5v4M6.5 7.5h11V11a5.5 5.500 0 01-11 0zM12 16.5v4", marmite: "M5 10h14v6a3.5 3.5 0 01-3.5 3.5h-7A3.5 3.5 0 015 16zM3 10h18M9.5 4c-1 1.2 1 1.8 0 3M14.5 4c-1 1.2 1 1.8 0 3", palette: "M12 4a8 8 0 100 16c1.5 0 2-.9 1.6-2-.5-1.5.4-2.5 1.9-2.5H17a3 3 0 003-3C20 7.5 16.4 4 12 4zM8 12.5v.01M9.5 8.5v.01M14.2 8v.01",
  boussole: "M12 20.5a8.5 8.5 0 100-17 8.5 8.5 0 000 17zM15.5 8.5l-2 5-5 2 2-5z", maison: "M4 11.5L12 5l8 6.5M6 10v9.5h12V10M10 19.5V14h4v5.5", appareil: "M4 8h3.5l1.6-2.5h5.8L16.5 8H20v11H4zM12 16.5a3.4 3.4 0 100-6.8 3.4 3.4 0 000 6.8z", etincelle: "M11 5l1.9 5.1L18 12l-5.1 1.9L11 19l-1.9-5.1L4 12l5.1-1.9zM18.5 3.5v4M16.5 5.5h4", etoile: "M12 4l2.4 5 5.5.7-4 3.8 1 5.5-4.9-2.7L7.1 19l1-5.5-4-3.8L9.6 9z",
  sourire: "M12 20.5a8.5 8.5 0 100-17 8.5 8.5 0 000 17zM9 10v.01M15 10v.01M8.5 14c2 2.2 5 2.2 7 0", rose: "M12 20.5v-7M12 13.5c-3.5 0-5-2.5-5-6V5l2.5 2L12 4l2.5 3L17 5v2.5c0 3.5-1.5 6-5 6zM12 19c-2.5 0-4-1.2-4.5-3M12 19c2.5 0 4-1.2 4.5-3",
  ballon: "M12 20.5a8.5 8.5 0 100-17 8.5 8.5 0 000 17zM12 8.5l3.3 2.4-1.3 3.9h-4l-1.3-3.9zM12 8.5V3.7M15.3 10.9l4.7-1.5M14 14.8l2.9 4M10 14.8l-2.9 4M8.7 10.9L4 9.4", epee: "M19.5 4.5H15L7.5 12l4.5 4.5L19.5 9zM5.5 11.5l7 7M8.7 15.3l-4.2 4.2",
  tomarr: "M12 4.875C9.375 1.875 5.25 1.125.75 2.25V6c4.5-1.125 8.625-.375 11.25 2.25C14.625 5.625 18.75 4.875 23.25 6V2.25C18.75 1.125 14.625 1.875 12 4.875zM9.863 6.375V23.25L12 21.075l2.137 2.175V6.375z",
  fantome: "M6 20v-9a6 6 0 0112 0v9l-2-1.8-2 1.8-2-1.8-2 1.8-2-1.8zM10 10.5v.01M14 10.5v.01", cadeau: "M4 9h16v4H4zM5.5 13v7h13v-7M12 9v11M12 9C9 9 7.5 7.8 7.5 6.3S10 4 12 9c2-5 4.5-4.2 4.5-2.7S15 9 12 9z",
  oeil: "M3 12c2.5-4.5 5.5-6.5 9-6.5s6.5 2 9 6.5c-2.5 4.5-5.5 6.5-9 6.5S5.5 16.5 3 12zM12 14.8a2.8 2.8 0 100-5.6 2.8 2.8 0 000 5.6z", masquer: "M4 4l16 16M9.5 6c.8-.3 1.6-.5 2.5-.5 3.5 0 6.5 2 9 6.5-.9 1.6-1.9 2.9-3 3.9M6.5 7.5C5.2 8.5 4 10 3 12c2.5 4.5 5.5 6.5 9 6.5 1.5 0 3-.4 4.3-1.2M10 10a2.8 2.8 0 004 4",
  cle: "M14.5 13a4.5 4.5 0 10-4.2-2.9L4 16.4V20h3.6v-2.2h2.2v-2.2h1.6l1.5-1.5M15.7 7.9v.01",
  depot: "M4 13.5L6.5 5h11l2.5 8.5V19H4zM4 13.5h4.5L10 16h4l1.5-2.5H20",
  sources: "M4 7h16M4 12h16M4 17h16M8 5v4M15 10v4M10 15v4", reglages: "M10.3 5.1L10.6 2.5L13.4 2.5L13.7 5.1L15.7 5.9L17.7 4.3L19.7 6.3L18.1 8.3L18.9 10.3L21.5 10.6L21.5 13.4L18.9 13.7L18.1 15.7L19.7 17.7L17.7 19.7L15.7 18.1L13.7 18.9L13.4 21.5L10.6 21.5L10.3 18.9L8.3 18.1L6.3 19.7L4.3 17.7L5.9 15.7L5.1 13.7L2.5 13.4L2.5 10.6L5.1 10.3L5.9 8.3L4.3 6.3L6.3 4.3L8.3 5.9zM12 15.2a3.2 3.2 0 100-6.4 3.2 3.2 0 000 6.4z",
};
/* chaque genre a sa couleur, la même d'une catégorie à l'autre */
const TEINTES = {enquete: 262, planete: 285, coeur: 8, eclair: 92, ourson: 62, masque: 332, plume: 78, colonne: 48, epee: 160, fantome: 302, carte: 112, couronne: 86, arc: 342, sourire: 96, sablier: 42, foule: 200, amphore: 36, tete: 322, tribune: 250, pieces: 98, balance: 238, bulle: 214, bougie: 66, atome: 224, feuille: 145, ecran: 194, crayon: 80, portrait: 26, palette: 352, note: 312, livre: 72, soleil: 90, pouls: 16, marmite: 32, berceau: 12, maison: 70, patte: 54, ballon: 132, de: 4, boussole: 184, langues: 206, courbe: 158, etoile: 92, medaille: 86, cadeau: 350, chapeau: 46, lunettes: 242, casque: 120, micro: 190, bouclier: 246, cape: 22, crane: 318, sorcier: 292, rose: 2, poing: 38, porte: 276, robot: 230, sabre: 18, chauvesouris: 306, manette: 270, mallette: 64, loupe: 240};
export const signal = nom => h("span", { class: "signal", style: `--s:${TEINTES[nom] ?? 80}` }, icone(nom));
export function icone(nom) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), t = document.createElementNS("http://www.w3.org/2000/svg", "path");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); t.setAttribute("d", TRACES[nom]); s.append(t); return s;
}
/* un résumé comme il se lit : sans les signes de mise en forme des catalogues, ni ligne vide */
export const lisse = t => (t || "").replace(/(^|[\s('"«])([_*]{1,3})(?=\S)([^_*\n]+?)\2(?=$|[\s.,;:!?)'"»…-])/g, "$1$3").replace(/[ \t]*\n\s*/g, "\n").trim();
export function fenetre(titre, attrs = {}) {
  const d = h("dialog", { "aria-label": titre, onclose: () => d.remove(), onclick: e => { if (e.target === d) d.close(); }, ...attrs });
  document.body.append(d); return d;
}

/* sous une couverture : deux noms quand ils tiennent, sinon le premier, entier */
export const signataires = (l, place = 19) => { const noms = typeof l === "string" ? l.split(", ") : l || [], deux = noms.slice(0, 2).join(", "); return deux.length > place ? noms[0] : deux; };

/* ---------- images ---------- */
/* toutes les images passent par Tomarr, déjà à la bonne taille : rien ne part d'ici vers un autre site.
   timbre : une ligne. petite : une étagère. moyenne : une carte. grande : la page du livre */
const TAILLES = { mini: 3, timbre: 3, petite: 0, moyenne: 2, grande: 1 };
export function vignette(u, t) {
  if (!u) return u; const g = TAILLES[t] || 0;
  if (u.startsWith("/api/couverture/")) return g === 1 || g === 2 ? `${u}&g=${g}` : u;
  if (/^https:/.test(u)) u = "/api/image?u=" + encodeURIComponent(u);
  return u.startsWith("/api/image?") && g ? `${u}&g=${g}` : u;
}
/* ce que le serveur sait de la forme de chaque couverture : elle prend sa place avant même d'arriver, et rien ne bouge ensuite */
const formes = new Map();
export const savoir = (u, r) => { formes.set(u, r); if (formes.size > 12000) formes.delete(formes.keys().next().value); };
export function apprendre(o) {
  if (Array.isArray(o)) { for (const x of o) if (x && typeof x === "object") apprendre(x); else if (x !== null) break; return o; }
  if (o && typeof o === "object") { if (o.aspect > 0 && o.image) savoir(o.image, o.aspect); for (const k in o) if (o[k] && typeof o[k] === "object") apprendre(o[k]); } return o;
}
/* Une couverture garde sa forme, partout, et entière. Dans une rangée, toutes ont la même hauteur et le même écart : c'est la largeur de chacune qui suit sa forme, comme sur une étagère.
   Un livre audio, lui, reste un carré de la largeur d'un livre ordinaire, posé sur la même ligne : il n'est jamais agrandi à la hauteur des autres.
   Une rangée qui défile (`seule`) n'a qu'une hauteur, celle de la feuille de style. Un mur pose ses livres ligne par ligne, autant qu'il en faut pour tomber juste au bord : l'écart s'ajuste d'abord, la hauteur ensuite, et de très peu.
   Tant qu'une image n'est pas là, sa forme est supposée. Quand elle arrive, sa ligne se resserre d'un rien avec les mêmes livres : aucun ne change de ligne sous les yeux */
const SUPPOSEES = { audio: 1, bd: 1.34, webtoon: 1.33, manga: 1.48, comic: 1.53 }, groupes = new Set(), borne = (a, x, b) => Math.max(a, Math.min(b, x)), milieu = l => l.sort((a, b) => a - b)[l.length >> 1]; let prevu = 0;
/* Mesurer l'écran juste après l'avoir modifié oblige le navigateur à tout remettre en forme, à chaque fois : on lit tout d'abord, puis on écrit tout, une seule fois par dessin */
const egaliser = g => { groupes.add(g); prevu ||= requestAnimationFrame(() => { prevu = 0; const l = [...groupes]; groupes.clear(); l.map(x => x()).forEach(poser => poser?.()); }); };
/* la taille de couverture choisie par la personne, et le nombre de livres par ligne qu'elle donne : elle le change toujours, sur un téléphone aussi. Les mêmes nombres que dans app.css */
export const ECHELLES = { petite: .78, grande: 1.32 }, echelle = () => ECHELLES[document.documentElement.dataset.taille] || 1;
let largeur = innerWidth; addEventListener("resize", () => { largeur = innerWidth; }, { passive: true });
/* jusqu'où la page a défilé, tenu à jour par le défilement lui-même : le demander au navigateur l'oblige à tout remettre en forme */
let hauteur = 0; addEventListener("scroll", () => { hauteur = scrollY; }, { passive: true }); const defiler = y => { hauteur = y; window.scrollTo(0, y); };
/* la largeur d'un mur est celle du mur d'avant au même endroit, d'une visite à l'autre aussi. Quand elle se trompe, il se range une seconde fois, avant que l'écran se dessine.
   Les couvertures d'une rangée sont-elles petites ? Su d'avance de la même façon : elle naît avec les bonnes tailles */
const larges = new Map(), minces = new Map(); let aGarder = 0;
try { const g = JSON.parse(localStorage.getItem("tomarr-places") || "{}"); if (g.e === EDITION) { for (const [k, v] of g.l) larges.set(k, v); for (const [k, v] of g.m) minces.set(k, v); } } catch { /* illisible : tout se mesure comme la première fois */ }
function tenir(m, k, v) {
  m.delete(k); m.set(k, v); if (m.size > 60) m.delete(m.keys().next().value);
  aGarder ||= setTimeout(() => { aGarder = 0; try { localStorage.setItem("tomarr-places", JSON.stringify({ e: EDITION, l: [...larges], m: [...minces] })); } catch { /* plus de place */ } }, 2000);
}
export function parLigne(L, base, g, gr) {
  const n = Math.max(2, Math.floor((L + g + .2) / (base + g))), k = Math.round((L + g) / ((L - (n - 1) * g) / n * gr + g));
  return gr < 1 ? Math.max(n + 1, k) : gr > 1 ? Math.max(2, Math.min(n - 1, k)) : n;
}
/* une ligne du mur, à partir du i-ième livre : combien, leur hauteur, leur écart. H et g : ce que l'on vise. L : la place. n : le nombre habituel. tenu : le nombre déjà à l'écran, qui ne change plus */
function ligne(p, i, H, g, L, n, tenu) {
  const essai = k => { let s = 0; for (let j = 0; j < k; j++) s += H / p[i + j]; const e = k > 1 ? borne(g * .7, (L - s) / (k - 1), g * 1.5) : g, l = k > 1 ? (L - e * (k - 1)) * H / s : Math.min(H, L * p[i]); return { k, l, e, pleine: true, ecart: Math.abs(l / H - 1) + Math.abs(e / g - 1) * .08 + (k === n ? 0 : .02) + (k > 1 ? 0 : 2 - 2 * l / p[i] / L) }; };  // seul sur sa ligne : seulement s'il la remplit
  let k = 0, s = 0; while (i + k < p.length && s + H / p[i + k] + k * g <= L) s += H / p[i + k++];
  let r = essai(tenu || k || 1); if (!tenu && k && i + k < p.length) { const un = essai(k + 1); if (un.ecart < r.ecart) r = un; }
  return i + r.k === p.length && (r.k < 2 || r.l > H * 1.04) ? { ...r, l: Math.min(H, r.l), e: g, pleine: false } : r;  // la dernière n'est pas pleine : elle garde la hauteur et l'écart des autres
}
export function niveler(e, seule) {
  const prevues = new WeakMap(), mises = new WeakMap(), connue = c => +c.style.getPropertyValue("--r") || c.querySelector(".dos>*")?.forme || 0; let forme = 0, tete = null, melange = false, carree = false, rangs = new Map();
  /* la forme de chaque carte : la vraie, sinon celle que les autres ont ici, sinon l'usage */
  const formesDe = l => {
    const ici = e.closest("[data-g]")?.dataset.g || "", audio = e.matches(".carres"), m = {}, g = l.map(c => audio || c.matches(".carre") ? "audio" : c.dataset.g || ici);
    l.forEach((c, i) => { const r = connue(c); if (r) { (m[g[i]] ||= []).push(r); (m.tous ||= []).push(r); } }); for (const k in m) m[k] = m[k].length > 2 ? milieu(m[k]) : 0;
    const f = l.map((c, i) => { const f = +borne(.7, connue(c) || prevues.get(c) || m[g[i]] || !c.dataset.g && m.tous || SUPPOSEES[g[i]] || 1.5, 1.9).toFixed(3); prevues.set(c, f); return f; });
    /* `type` : la forme d'un livre ordinaire dans cette rangée. 0 s'il n'y a que de l'audio, qui prend alors toute sa place */
    const sons = g.map(x => x === "audio"), livres = f.filter((_, i) => !sons[i]); return { f, sons, type: livres.length && livres.length < f.length ? borne(1.3, milieu(livres.slice(0, 40)), 1.6) : 0 };
  };
  const caseDe = (f, son, type) => son ? Math.max(f, type) : f;  // la place d'un livre audio est celle d'un livre
  /* de petites couvertures : tous les titres de la rangée se resserrent, ou aucun. En « Petites », ou sur un téléphone étroit : le titre prend la largeur et le bouton passe sur la couverture */
  const serrer = l => { e.classList.toggle("menue", l < 128); e.classList.toggle("infime", document.documentElement.dataset.taille === "petite" || l < (largeur > 820 ? 96 : 108)); };
  const sorte = () => `${e.matches(".grande")} ${e.matches(".carres")} ${document.documentElement.dataset.taille} ${largeur} ${!!e.closest(".a-completer")}`;
  /* la hauteur d'une rangée ne change qu'avec l'écran ou les réglages : lue une fois la page en forme, quand cela ne coûte rien */
  const jauger = () => { const haut = e.querySelector(".livre .dos")?.offsetHeight; if (haut && !e.matches(".peu")) { const l = haut / (e.matches(".carres") ? 1 : 1.5); if (minces.get(sorte()) !== l) tenir(minces, sorte(), l); serrer(l); } };
  const endroit = () => { const p = e.parentElement; return `${e.className.replace(/ ?\b(?:menue|infime)\b/g, "")} | ${p?.className} | ${p?.parentElement?.className} | ${p?.closest("dialog")?.className} ${document.documentElement.dataset.taille} ${largeur}`; };
  const lire_ = neuves => {
    const mettre = (c, t, f) => mises.get(c) === t ? null : () => { mises.set(c, t); f(c.style); };
    if (seule) {
      const l = [...e.children].filter(c => c.matches(".livre")), rienQueAudio = l.length > 0 && l.every(c => c.matches(".carre"));
      if (rienQueAudio ? !e.matches(".carres") : carree) { carree = rienQueAudio; e.classList.toggle("carres", carree); }  // rien que de l'audio : une étagère de carrés, même si personne ne l'a dit
      const { f, sons, type } = formesDe(l), q = f.map((x, i) => caseDe(x, sons[i], type).toFixed(3)), faire = q.map((x, i) => mettre(l[i], x, s => s.setProperty("--f", x))), su = l.length && minces.get(sorte());
      return () => { if (su) serrer(su); faire.forEach(f => f?.()); };
    }
    if (!e.isConnected || !e.firstElementChild) return;
    const voile = document.body.matches(".masquer") && !!e.closest(".categorie,.accueil"), l = [...e.children].filter(c => !c.hidden && !(voile && c.matches(".livre.complet"))), cartes = l.filter(c => c.matches(".livre,.tome,.gout,.fantome")); if (!cartes.length) return;
    const { f, sons, type } = formesDe(cartes), vraie = new Map(cartes.map((c, i) => [c, f[i]])), audio = new Set(cartes.filter((_, i) => type && sons[i])); if (tete !== cartes[0] || !!type !== melange) { tete = cartes[0]; melange = !!type; forme = type || borne(1, milieu(f.slice(0, 40)), 1.6); }
    const p = new Map(cartes.map((c, i) => [c, caseDe(f[i], audio.has(c), forme)]));
    const ou = endroit(); let la = larges.get(ou);
    if (!la) { if (!e.offsetWidth) return; const st = getComputedStyle(e), v = (k, d = 0) => parseFloat(st.getPropertyValue(k)) || d; tenir(larges, ou, la = { g: v("--ecart", 20), L: v("width") - v("padding-left") - v("padding-right") - .1, base: v("--base", 136) }); }
    const { g, L } = la, n = parLigne(L, la.base, g, echelle()), cle = `${n} ${Math.round(L)}`;
    const lc = (L - (n - 1) * g) / n, H = Math.round(lc * forme), faire = [], suite = new Map(), pc = x => (x / L * 99.99).toFixed(4) + "%", lots = [[]]; for (const c of l) p.has(c) ? lots.at(-1).push(c) : lots.push([]);  // un titre au milieu du mur coupe la ligne
    /* une ligne déjà posée garde ses livres. Seule celle dont une forme vient de changer demande où elle est : plus bas que l'écran, elle peut encore se refaire */
    const tenue = (lot, i, q) => { const t = rangs.get(lot[i]), n = t?.c.length; return t?.cle === cle && (t.pleine || i + n === lot.length) && t.c.every((c, j) => c === lot[i + j]) && (neuves || t.q === q.slice(i, i + n).join() || lot[i].getBoundingClientRect().top < innerHeight) ? n : 0; };
    for (const lot of lots) for (let i = 0, q = lot.map(c => p.get(c)); i < lot.length;) {
      const { k, l: haut, e: ecart, pleine } = ligne(q, i, H, g, L, n, tenue(lot, i, q)); suite.set(lot[i], { c: lot.slice(i, i + k), q: q.slice(i, i + k).join(), cle, pleine });
      const rang = lot.slice(i, i + k), h = rang.every(c => audio.has(c)) ? haut * Math.max(...rang.map((c, j) => vraie.get(c) / q[i + j])) : haut, hh = h.toFixed(2) + "px";  // une ligne d'audio seulement n'est pas plus haute que ses carrés
      rang.forEach((c, j) => { const r = q[i + j], w = pc(haut / r), m = j ? pc(ecart) : "0", x = (r * h / haut).toFixed(3); faire.push(mettre(c, w + m + hh + x, s => { s.width = w; s.marginLeft = m; s.setProperty("--l", hh); s.setProperty("--f", x); })); }); i += k;
    }
    rangs = suite; return () => { serrer(lc); e.style.setProperty("--wc", lc.toFixed(2) + "px"); faire.forEach(f => f?.()); };
  };
  e.ranger = () => lire_()?.(); e.asseoir = (c, r) => { if (Math.abs((prevues.get(c) || 0) - borne(.7, r, 1.9)) > .004) egaliser(lire_); };
  /* des cartes toutes neuves dans un mur : elles se rangent avant que l'écran se dessine, on ne les voit jamais en vrac. Le reste attend le prochain dessin, tous les murs ensemble */
  const neuve = c => !c.style.width && !c.hidden && c.matches(".livre,.tome,.gout,.fantome");
  const bouge = () => !seule && e.isConnected && [...e.children].some(neuve) ? lire_(true)?.() : egaliser(lire_);
  new MutationObserver(bouge).observe(e, { childList: true });
  new ResizeObserver(([x]) => {
    if (seule) return jauger();
    const ou = endroit(), la = larges.get(ou), L = x.contentRect.width - .1; if (!la || L <= 0 || Math.abs(la.L - L) < .6) return;
    larges.delete(ou); lire_(true)?.();
  }).observe(e);
  egaliser(lire_); return e;
}
/* un choix change ce que l'on regarde : on revient au début des résultats quand on l'a dépassé, jamais plus haut */
export const auDebut = e => { if (e.getBoundingClientRect().top < parseFloat(getComputedStyle(e).scrollMarginTop) - 2) e.scrollIntoView({ block: "start", behavior: "instant" }); };
/* ce qui est plus bas que l'écran se met en forme après ce que l'on voit, un morceau par dessin : la page s'affiche sans attendre sa fin. Une page que l'on retrouve à mi-hauteur se fait d'un coup, pour tomber juste */
export function apresLEcran(l) {
  if (S.remonte || l.length < 1) return; for (const e of l) e.classList.add("plus-bas");
  const suite = [...l], lever = () => { const e = suite.shift(); if (!e) return; e.classList.remove("plus-bas"); requestAnimationFrame(() => setTimeout(lever)); };
  requestAnimationFrame(() => setTimeout(lever, 60));
}
/* tout de suite, avant de remettre la page où elle était */
export const ranger = (ou = document) => ou.querySelectorAll(".mur,.tomes").forEach(e => e.ranger?.());
export function asseoir(i, r = i.naturalHeight / i.naturalWidth) {
  if (!(r > 0)) return; const f = borne(.5, r, 2.4).toFixed(3);
  const c = i.closest(".livre,.tome,.gout"); i.style.setProperty("--r", f); if (c) { c.style.setProperty("--r", f); c.parentNode?.asseoir?.(c, +f); } i.parentNode?.former?.(+f);
}
/* la place d'un mot dans la police des titres, en part de sa taille : un « m » en vaut trois « i », un signe japonais deux lettres */
const large = m => [...m].reduce((n, c) => n + (c.charCodeAt(0) > 0x2fff ? 1 : /[iljI'’.,:;!|()[\]]/.test(c) ? .26 : /[tfrJ1 -]/.test(c) ? .35 : /[mwMWœŒæÆ@%]/.test(c) ? .76 : /[\p{Lu}&]/u.test(c) ? .55 : .49), 0);
/* combien de lignes prennent ces mots quand leur taille vaut `f`, en part de la largeur */
const enLignes = (mots, f) => { let n = 1, x = 0; for (const m of mots) { if (x && x + m > 1 / f) { n++; x = 0; } x += m + .2; } return n; };
/* un livre sans couverture reçoit une reliure de toile, avec son auteur et son titre : aussi grand que possible, sans couper un mot ni déborder */
export function sansImage(texte, qui) {
  let s = 0; for (const c of texte) s = (s * 31 + c.charCodeAt(0)) >>> 0;
  const mots = texte.replace(/[\u3000-\uffef]/g, " $& ").split(/[\s-]+/).filter(Boolean).map(large); let f = Math.max(.085, Math.min(.3, .96 / Math.max(1, ...mots)));
  while (f > .09 && enLignes(mots, f) * 1.06 * f > .94) f -= .01;
  return h("span", { class: "sans-image", style: `--s:${s % 12 * 30 + 10};--f:${f.toFixed(3)}` }, h("b", { translate: "no" }, texte), qui && h("small", { translate: "no" }, qui));
}
/* une couverture en chemin n'est qu'une place. Son titre ne s'y écrit que si elle tarde, ou si elle n'existe pas : mis en forme d'avance, pour personne, il coûtait plus cher que tout le reste de la page */
const tardives = new Map(); let tard = 0;
const guetterTard = () => { tard ||= setTimeout(() => { tard = 0; const t = performance.now(); for (const [e, quand] of tardives) if (!e.dire || !e.isConnected && t - quand > 5000) tardives.delete(e); else if (e.isConnected && t - quand > 600) { tardives.delete(e); e.dire(); } if (tardives.size) guetterTard(); }, 300); };
const enChemin = (texte, qui) => { const e = h("span", { class: "sans-image arrive" }); e.dire = () => { e.dire = null; const plein = sansImage(texte, qui); for (const k of ["--s", "--f"]) e.style.setProperty(k, plein.style.getPropertyValue(k)); e.append(...plein.childNodes); }; return e; };
/* l'étiquette d'une couverture. Elle se mesure elle-même : ses mots de trop s'effacent quand elle est étroite */
export const obi = (classe, texte, titre) => h("span", { class: "obi " + classe, title: titre || null }, h("span", {}, texte));
/* `src` : une adresse, ou plusieurs par ordre de préférence */
export function image(src, texte, tot, t = "petite", qui = "") {
  const l = [...new Set([src].flat().filter(Boolean).map(u => vignette(u, t)))]; if (!l.length) return sansImage(texte, qui);
  const attente = dejaVue(src, t) || enChemin(texte, qui);
  /* le titre tient la place. L'image se pose dès qu'elle est là ; si le catalogue ne répond pas, on redemande deux fois, plus tard, sans le montrer */
  const chercher = async (tour = 0) => {
    let peut = false; if (attente.dire) { tardives.set(attente, performance.now()); guetterTard(); }
    for (const u of l) {
      try { const i = await charger(u, attente); vues.set(u, i.naturalHeight / i.naturalWidth); if (vues.size > 4000) vues.delete(vues.keys().next().value); return poser(attente, i); }
      catch (x) { peut ||= x !== "vide"; }
    }
    attente.classList.remove("arrive"); attente.dire?.();
    if (peut && tour < 2) setTimeout(() => attente.isConnected ? chercher(tour + 1) : enVue(attente, () => chercher(tour + 1)), [5000, 25000][tour]);
  };
  const la = l.find(u => vues.has(u));
  if (la) {  // déjà montrée depuis l'ouverture de Tomarr : le navigateur l'a sous la main
    const i = h("img", { alt: "", decoding: "async", src: la }); i.forme = vues.get(la); queueMicrotask(() => asseoir(i, i.forme));  // `forme` : connue tout de suite, avant même que la carte soit montée. Au retour sur une page, la hauteur des rangées est ainsi la même qu'au départ
    i.addEventListener("error", () => { vues.delete(la); i.replaceWith(attente); chercher(); }, { once: true }); return i;
  }
  const connue = [src].flat().map(u => formes.get(u)).find(Boolean); if (connue && attente.matches(".sans-image")) { attente.forme = connue; queueMicrotask(() => asseoir(attente, connue)); }
  tot ? chercher() : enVue(attente, () => chercher()); return attente;
}
const vues = new Map();
/* la grande se fait attendre ? la petite, déjà à l'écran un instant plus tôt, tient sa place */
function dejaVue(src, t) {
  const u = t !== "petite" && [src].flat().filter(Boolean).map(u => vignette(u, "petite")).find(u => vues.has(u)); if (!u) return null;
  const i = h("img", { alt: "", decoding: "async", src: u }); i.forme = vues.get(u); queueMicrotask(() => asseoir(i, i.forme)); return i;
}
/* une image toute neuve prend la place de ce qui l'attendait, même si la page n'est pas encore montée */
function poser(attente, i, reste = 40) {
  if (attente.parentNode) { attente.replaceWith(i); if (!i.matches(".logo,.visage")) asseoir(i); } else if (reste) setTimeout(() => poser(attente, i, reste - 1), 120);
}
/* ---------- chacune son tour : un navigateur n'ouvre que six liaisons vers Tomarr. Les images n'en prennent jamais plus de quatre, et l'application répond toujours ---------- */
const PLACES = location.protocol === "https:" ? 10 : 4, file = []; let prises = 0;
const avancer = () => { while (prises < PLACES && file.length) { prises++; const k = file.findIndex(x => x.e?.vue); file.splice(k < 0 ? 0 : k, 1)[0].partir(); } };
/* ce que l'on a sous les yeux passe devant ce que l'on n'a pas encore atteint */
const oeil = new IntersectionObserver(l => { for (const { target: e, isIntersecting } of l) e.vue = isIntersecting; });
/* l'image prête à montrer. Sinon "vide" (il n'y en a pas), "rate" ou "long" */
export function charger(u, e) {
  const i = h("img", { alt: "", decoding: "async" });
  return new Promise((ok, non) => {
    const partir = () => {
      let t = 0; const finir = (f, x) => { if (!t) return; clearTimeout(t); t = 0; i.onload = i.onerror = null; prises--; avancer(); f(x); };
      i.onload = () => i.naturalWidth < 20 && !u.startsWith("/api/logo") ? finir(non, "vide") : finir(ok, i);  // un point vide : le catalogue n'a rien
      i.onerror = () => finir(non, "rate"); t = setTimeout(() => { finir(non, "long"); i.removeAttribute("src"); }, 11000);
      if (e) { oeil.unobserve(e); if (e.vue) i.fetchPriority = "high"; }
      i.src = u;
    };
    if (e && prises >= PLACES) oeil.observe(e); file.push({ partir, e }); avancer();
  });
}
/* rien ne se charge avant d'approcher de l'écran. Dans une rangée, les suivantes partent avec elle : on ne les voit jamais arriver */
const guettes = new WeakMap(), partez = e => { const f = guettes.get(e); if (!f) return; guettes.delete(e); guet.unobserve(e); f(); };
const guet = new IntersectionObserver(l => { for (const { target: e, isIntersecting } of l) if (isIntersecting) {
  partez(e); let c = e.closest(".piste>*"); for (let n = 0; c && n < 8; n++) { c = c.nextElementSibling; c?.querySelectorAll(".arrive").forEach(partez); }
} }, { rootMargin: "1200px 200px", scrollMargin: "0px 900px" });
export function enVue(e, f) { guettes.set(e, f); guet.observe(e); }

/* le logo d'un site, ou son initiale quand il n'en a pas */
export function logo(chemin, nom) {
  let s = 0; for (const c of nom) s = (s * 31 + c.charCodeAt(0)) >>> 0;
  const lettre = () => h("span", { class: "logo t" + s % 5, "aria-hidden": "true" }, nom[0].toUpperCase());
  const e = lettre(); if (chemin) enVue(e, () => charger("/api/logo/" + chemin.split("/").map(encodeURIComponent).join("/")).then(i => { i.className = "logo"; poser(e, i); }, () => {})); return e;
}
/* un visage, ou les initiales */
export function visage(src, nom) {
  const e = h("span", { class: "visage" }, nom.split(/\s+/).map(m => m[0]).filter(c => /\p{L}/u.test(c)).slice(0, 2).join("").toUpperCase());
  if (src) enVue(e, () => charger(vignette(src, "petite")).then(i => { i.className = "visage"; poser(e, i); }, () => {})); return e;
}
export const masquer = oui => { S.etat.masquer = oui; document.body.classList.toggle("masquer", !!oui); ranger(); };
/* clair, sombre, ou comme l'appareil ; retenu ici aussi pour que la page s'ouvre tout de suite dans la bonne teinte */
export const teinte = t => { document.documentElement.dataset.theme = t; try { localStorage.setItem("tomarr-teinte", t); } catch { /* navigation privée */ } };

/* ---------- couleur de la page : celle de la catégorie, ou celle du livre que l'on regarde ---------- */
const FAMILLES = { livre: [66, .46], bd: [246, .43], comic: [27, .45], manga: [356, .45], webtoon: [160, .41], audio: [298, .43] };
/* t : la teinte. k : sa force, de 0 à 1. l : la clarté du grand aplat ; au-delà de .68 on y écrit en noir. */
export function teindre(c) {
  S.teint = c; const r = document.documentElement, { t = 0, k = 0, l = .3, fort = 1 } = c || S.fond || {};
  r.style.setProperty("--t", t.toFixed(1)); r.style.setProperty("--k", k.toFixed(3)); r.style.setProperty("--l", l.toFixed(3)); r.style.setProperty("--p", (k * fort).toFixed(3));
  r.classList.toggle("aplat-clair", l > .68); poserTete();
}
/* l'allure que la personne a choisie : la couleur du fond quand la page n'en a pas une à elle, la taille des couvertures, et ce qu'on lit dessous. Retenue ici aussi : la page s'ouvre tout de suite ainsi (teinte.js) */
export const FONDS = { rouge: 25, orange: 52, or: 88, vert: 150, turquoise: 195, bleu: 252, violet: 298, rose: 352 };
export function allure() {
  const r = document.documentElement, e = S.etat?.ecran || {}; S.fond = e.fond in FONDS ? { t: FONDS[e.fond], k: .5, l: .3, fort: 1.1 } : null;
  r.dataset.taille = e.taille || "normale"; r.dataset.sous = e.sous || "tout"; if (!S.teint) teindre(null);
  try { localStorage.setItem("tomarr-ecran", JSON.stringify({ t: S.fond?.t, taille: r.dataset.taille, sous: r.dataset.sous })); } catch { /* navigation privée */ }
  ranger();
}
/* les catégories que la personne lit : les autres ne lui sont ni proposées ni rangées */
export const lue = g => !S.etat?.ecran?.sans.includes(g);
/* tout en haut d'une page en couleur, la recherche est posée sur l'aplat. La page, son en-tête et la barre du navigateur changent dans le même geste : jamais l'un après l'autre */
let encre = "", pinceau = null;
export function poserTete() {
  const r = document.documentElement, n = S.ecran?.noeud, tete = coquille?.main.isConnected && document.querySelector(".tete");
  r.classList.toggle("aplatie", !!tete && hauteur <= 90 && !!n && (n.matches(".fiche") || !!n.querySelector(".enseigne")));
  if (tete) bordure ||= requestAnimationFrame(() => setTimeout(teindreBord));
}
/* le bord de la fenêtre prend la couleur de l'en-tête, une fois la page dessinée : la demander plus tôt la ferait calculer deux fois */
let bordure = 0; function teindreBord() {
  bordure = 0; const tete = document.querySelector(".tete"); if (!tete) return;
  const c = getComputedStyle(tete).backgroundColor; if (c === encre) return; encre = c;
  pinceau ||= Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true });
  pinceau.fillStyle = c; pinceau.fillRect(0, 0, 1, 1); document.querySelector("meta[name=theme-color]").content = `rgb(${[...pinceau.getImageData(0, 0, 1, 1).data].slice(0, 3).join(",")})`;
}
/* les couleurs d'une couverture, pour un seul morceau de l'écran */
export const colorer = (e, c) => { if (c) for (const k of ["t", "k", "l"]) e.style.setProperty("--" + k, c[k].toFixed(3)); e.classList.toggle("clair", c?.l > .68); };
export function couleur(genre, src) {
  S.couleur = genre && genre !== "tout" ? genre : ""; document.body.dataset.g = S.couleur;
  const f = FAMILLES[S.couleur]; teindre(sues.get(vignette([src].flat()[0], "petite")) || f && { t: f[0], k: 1, l: f[1] });
}
/* la couleur d'une couverture : la teinte qui y tient le plus de place, et sa vivacité. Une fois connue elle est retenue, et la page s'ouvre avec elle */
const lues = new Map(), SUES = "tomarr-couleurs", sues = new Map((() => { try { return JSON.parse(localStorage.getItem(SUES)) || []; } catch { return []; } })()); let aNoter = 0;
function retenirTeinte(u, c) {
  sues.delete(u); sues.set(u, c); while (sues.size > 300) sues.delete(sues.keys().next().value);
  clearTimeout(aNoter); aNoter = setTimeout(() => { try { localStorage.setItem(SUES, JSON.stringify([...sues])); } catch { /* navigation privée, ou plus de place */ } }, 900); return c;
}
export function teinteDe(src) {
  const u = vignette(src, "mini"), c = sues.get(vignette(src, "petite")); if (!u) return Promise.resolve(null); if (c) return Promise.resolve(c);
  if (!lues.has(u)) {
    if (lues.size > 200) lues.delete(lues.keys().next().value);
    lues.set(u, charger(u).then(i => retenirTeinte(vignette(src, "petite"), peser(i))).catch(() => { lues.delete(u); return null; }));
  }
  return lues.get(u);
}
/* la couverture que l'on touche est déjà là : sa couleur se lit avant que la page change */
addEventListener("click", e => {
  const i = e.target.closest?.("button,a")?.querySelector(".dos img,.vignette img,img.jaquette"), u = i?.complete && i.naturalWidth && i.getAttribute("src")?.replace(/&g=\d$/, "");
  if (u && /^\/api\/(image|couverture)/.test(u) && !sues.has(u)) try { retenirTeinte(u, peser(i)); } catch { /* la page la lira elle-même */ }
}, true);
/* un titre prend la place qu'il y a : sa largeur pour un corps de 1, sur une ligne (--un) et coupé en deux au mieux (--deux). Le reste est dans la feuille de style */
let regle = null;
export function titrer(h1) {
  regle ||= h("h1", { class: "regle", "aria-hidden": "true" }); regle.textContent = h1.textContent; document.body.append(regle);
  const mots = regle.textContent.split(" "), n = regle.firstChild, r = document.createRange(), large = (a, b) => { r.setStart(n, a); r.setEnd(n, b); return r.getBoundingClientRect().width / 100; };
  if (n) { const un = large(0, n.length); let deux = un, k = 0; for (const m of mots.slice(0, -1)) { k += m.length + 1; deux = Math.min(deux, Math.max(large(0, k - 1), large(k, n.length))); } h1.style.setProperty("--un", un.toFixed(3)); h1.style.setProperty("--deux", deux.toFixed(3)); }
  regle.remove(); return h1;
}
document.fonts?.ready.then(() => document.querySelectorAll(".propos h1").forEach(titrer));
function peser(i) {
  const L = 20, H = 30, c = Object.assign(document.createElement("canvas"), { width: L, height: H }).getContext("2d", { willReadFrequently: true });
  c.drawImage(i, 0, 0, L, H);
  const d = c.getImageData(0, 0, L, H).data, cases = Array.from({ length: 24 }, () => [0, 0, 0, 0, 0]), lin = v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4;
  for (let n = 0; n < d.length; n += 4) {
    const r = lin(d[n]), v = lin(d[n + 1]), b = lin(d[n + 2]);
    const l = Math.cbrt(.4122 * r + .5363 * v + .0815 * b), m = Math.cbrt(.2119 * r + .6807 * v + .1074 * b), s = Math.cbrt(.0883 * r + .2817 * v + .63 * b);
    const clair = .2105 * l + .7936 * m - .0041 * s, x = 1.978 * l - 2.4286 * m + .4506 * s, y = .0259 * l + .7828 * m - .8087 * s, vif = Math.hypot(x, y);
    if (vif < .035 || clair < .18) continue;
    const q = cases[Math.floor((Math.atan2(y, x) / Math.PI + 1) * 12) % 24]; q[0] += vif; q[1] += x; q[2] += y; q[3] += clair * vif; q[4]++;
  }
  const voisins = k => [23, 0, 1].map(v => cases[(k + v) % 24]), poids = k => voisins(k).reduce((s, q) => s + q[0], 0);
  let k = 0; for (let n = 1; n < 24; n++) if (poids(n) > poids(k)) k = n;
  const [w, x, y, cl, n] = [0, 1, 2, 3, 4].map(z => voisins(k).reduce((s, q) => s + q[z], 0));
  if (n < L * H * .05) return { t: 250, k: .12, l: .36 };  // une couverture en noir et blanc
  const clair = cl / w, t = (Math.atan2(y, x) * 180 / Math.PI + 360) % 360, vif = Math.min(1, w / n / .13);
  const leger = clair > .72 && vif > .5;
  return { t, k: Math.max(leger ? .8 : .35, vif), l: leger ? .83 : t > 60 && t < 125 ? .5 : .45 };
}

/* ---------- cadre : le menu et la recherche restent, seule la page change ---------- */
export const MENU = [["accueil", "Accueil", "maison"], ["decouvrir", "Découvrir", "boussole"], ["collection", "Bibliothèque", "collection"], ["liste", "Mes listes", "signet"], ["hors", "Téléchargés", "telecharger"], ["calendrier", "Calendrier", "calendrier"], ["demandes", "Demandes", "demandes"], ["communaute", "Communauté", "foule"]];
/* le menu de chacun : son ordre, et ses liens à la suite */
export function auMenu() {
  const e = S.etat.ecran || {}, par = new Map([...MENU.map(([id, nom, signe]) => [id, { id, nom, signe }]), ...(e.liens || []).map(x => [x.id, { ...x, lien: true }])]);
  return [...(e.ordre || par.keys())].map(id => par.get(id)).filter(x => x && !(x.id === "communaute" && moi().seul)).map(x => ({ ...x, vu: x.id === "accueil" || !e.menu?.includes(x.id) }));
}
const REGLAGES = { id: "reglages", nom: "Réglages", signe: "reglages" };
/* dans quelle partie du menu vit chaque page, et où l'on y cherche */
const PARTIES = { accueil: "accueil", decouvrir: "decouvrir", categorie: "decouvrir", auteur: "decouvrir", recherche: "decouvrir", fiche: "decouvrir", collection: "collection", chez: "collection", serie: "collection", livre: "collection", hors: "hors", liste: "liste", laliste: "communaute", profil: "profil", calendrier: "calendrier", demandes: "demandes", "a-la-main": "demandes", communaute: "communaute", reglages: "reglages", "premiers-pas": "reglages" };
/* ce que dit la barre de recherche, du plus long au plus court : elle montre le premier qui tient, jamais un texte coupé */
const CHEZ = ["Dans la bibliothèque : titre, auteur, ISBN", "Dans la bibliothèque", "Bibliothèque"], INVITES = { decouvrir: ["À ajouter : titre, auteur, ISBN, EAN", "À ajouter : titre, auteur", "Titre ou auteur"], collection: CHEZ, liste: CHEZ, "": ["Titre, auteur, ISBN ou EAN", "Titre, auteur ou ISBN", "Titre ou auteur"] };
const toise = document.createElement("canvas").getContext("2d"); let place = 0;
const inviter = c => { c.placeholder = place ? c.dits.find(t => toise.measureText(tr(t)).width <= place) || c.dits.at(-1) : c.dits[0]; };
/* un ISBN ou l'EAN d'un livre, avec ou sans tirets, avec ou sans les petits chiffres à droite du code-barres : toujours rendu à treize chiffres, ou rien */
export function isbnDe(q) {
  if (!/^[\s\w:.-]*$/.test(q) || !/^(?:\s*(?:isbn|ean)[\s:-]*(?:1[03](?=[\s:-])[\s:-]*)?)?[\dxX\s.-]+$/i.test(q)) return "";
  const n = q.replace(/^\s*(?:isbn|ean)[\s:-]*(?:1[03](?=[\s:-]))?/i, "").toUpperCase().replace(/[^\dX]/g, ""); if (/^97[89]\d{10}(\d{2}|\d{5})?$/.test(n)) return n.slice(0, 13);
  if (!/^\d{9}[\dX]$/.test(n) || [...n].reduce((s, c, k) => s + (10 - k) * (c === "X" ? 10 : +c), 0) % 11) return "";
  const c = "978" + n.slice(0, 9); return c + (10 - [...c].reduce((s, x, k) => s + +x * (k % 2 ? 3 : 1), 0) % 10) % 10;
}
export const cherchePour = () => PARTIES[S.ecran?.vue] === "decouvrir" ? "recherche" : "chez";
let coquille = null, compteur = 0;
const ecrans = new Map();  // les pages quittées : revenir en arrière les retrouve telles quelles
const GARDEES = ["accueil", "recherche", "chez", "categorie", "auteur", "collection", "serie", "calendrier", "liste", "laliste", "profil", "communaute", "demandes"];  // une fiche et un livre aussi, une fois complets : `pret`
/* une porte du menu rend sa page comme on l'a laissée ; la toucher encore remonte en haut, puis la renouvelle. `dedans` : une page plus loin, derrière la même porte */
const PORTES = { accueil: "accueil", decouvrir: "categorie", collection: "collection", liste: "liste", calendrier: "calendrier", demandes: "demandes", communaute: "communaute", profil: "profil" }, laissee = vue => [...ecrans.values()].findLast(x => x.vue === vue && !x.dedans);
export const versGenre = id => id === "tout" || id === "accueil" ? { vue: "accueil" } : { vue: "categorie", genre: id };
/* un interrupteur qui cache ce que tu possèdes en entier, là où l'on flâne */
export function cacher() {
  const i = h("input", { type: "checkbox", role: "switch", class: "inter", checked: !!S.etat.masquer, onchange: async () => {
    const oui = i.checked; masquer(oui);
    try { await api("moi", "PATCH", { masquer: oui }); } catch (x) { masquer(!oui); i.checked = !oui; annoncer(majuscule(x.message), true); }
  } });
  return h("label", { class: "cacher" }, "Cacher ce que j'ai", i);
}
export const initiales = nom => (nom || "?").split(/\s+/).map(m => [...m][0]).filter(c => /[\p{L}\p{N}]/u.test(c || "")).slice(0, 2).join("").toUpperCase() || "?";
/* une couleur par personne, toujours la même */
export const pastille = (nom, classe = "", sienne) => {
  let s = 0; for (const c of nom || "") s = (s * 31 + c.charCodeAt(0)) >>> 0;
  const e = h("span", { class: "pastille " + classe, style: `--s:${s % 12 * 30 + 10}`, "aria-hidden": "true" }, initiales(nom)), photo = sienne || S.etat?.photos?.[nom];
  if (photo) { const i = h("img", { src: photo, alt: "", decoding: "async" }); i.addEventListener("error", () => i.remove()); e.append(i); }
  return e;
};
export function monter() {
  if (coquille?.main.isConnected) return coquille;
  const champ = h("input", { type: "search", id: "q", autocomplete: "off", spellcheck: "false", enterkeyhint: "search" }); champ.dits = INVITES[""];
  new ResizeObserver(([x]) => { const s = getComputedStyle(champ); toise.font = `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`; place = x.contentRect.width - 2; inviter(champ); }).observe(champ); document.fonts?.ready.then(() => inviter(champ));
  const effacer = h("button", { type: "button", class: "effacer", "aria-label": "Effacer la recherche", hidden: true, onclick: () => { champ.value = ""; champ.dispatchEvent(new Event("input")); champ.focus(); } }, icone("croix"));
  const quete = h("form", { class: "quete", role: "search", onsubmit: e => { e.preventDefault(); S.chercher(champ.value, true); if (matchMedia("(hover:none)").matches) champ.blur(); } }, icone("loupe"), champ, h("kbd", { "aria-hidden": "true" }, "/"), effacer);
  champ.addEventListener("input", () => { effacer.hidden = !champ.value; S.chercher(champ.value); });
  const porte = ({ id, nom, signe, lien, url }) => { const dedans = [h("i", {}, typeof signe === "string" ? icone(signe) : signe), h("span", lien && { translate: "no" }, nom), id === "demandes" && h("b", { class: "compte", id: "compte", hidden: true }), id === "hors" && h("b", { class: "compte en-chemin", hidden: true })]; return lien ? h("a", { "data-vue": id, title: nom, href: url, target: "_blank", rel: "noopener noreferrer" }, dedans) : h("button", { type: "button", "data-vue": id, title: nom, onclick: () => aller({ vue: id }) }, dedans); };
  /* au téléphone, six portes tiennent en bas ; au-delà, les dernières attendent derrière « Plus » */
  const autres = l => h("button", { type: "button", class: "plus-menu", "data-plus": l.map(x => x.id).join(" "), title: "Plus", onclick: () => {
    const d = fenetre("Menu", { class: "suite-menu" }), un = x => { const dedans = [h("i", {}, icone(x.signe)), h("span", {}, h("b", x.lien && { translate: "no" }, x.nom)), icone("droite")]; return x.lien ? h("a", { class: "vers", href: x.url, target: "_blank", rel: "noopener noreferrer", onclick: () => d.close() }, dedans) : h("button", { type: "button", class: "vers", onclick: () => { d.close(); aller({ vue: x.id }); } }, dedans); };
    d.append(h("header", {}, h("h2", {}, "Menu"), h("button", { type: "button", class: "rond", "aria-label": "Fermer", onclick: () => d.close() }, icone("croix"))), h("div", { class: "corps" }, l.map(un))); d.showModal();
  } }, h("i", {}, icone("points")), h("span", {}, "Plus"));
  /* son visage mène à son profil ; les réglages ont leur propre porte, juste dessous */
  const chezMoi = h("button", { type: "button", class: "chez-moi", title: "Mon profil", "aria-label": "Mon profil", onclick: () => aller({ vue: "profil" }) }, pastille(moi().nom));  // au téléphone, en haut à droite
  const chezLui = h("button", { type: "button", class: "vers-hors", title: "Téléchargements", "aria-label": "Téléchargements", onclick: () => aller({ vue: "hors" }) }, icone("telecharger"), h("b", { class: "compte en-chemin", hidden: true }));  // au téléphone, à côté
  const nav = h("nav", { class: "pages", "aria-label": "Menu" }), remplir = () => {
    const l = auMenu().filter(x => x.vu), petits = l.filter(x => x.id !== "hors"), trop = petits.length > 6 ? petits.length - 5 : 0, reste = petits.filter(x => x.id !== "demandes").slice(petits.length - trop - (petits.some(x => x.id === "demandes") ? 1 : 0)).slice(0, trop);  // les demandes portent un compteur : elles restent en vue
    nav.replaceChildren(...l.map(x => { const e = porte(x); if (reste.includes(x)) e.classList.add("apres-coup"); return e; }), ...(reste.length ? [autres([...reste, REGLAGES])] : []), h("div", { class: "bas" }, porte({ id: "profil", nom: "Profil", signe: pastille(moi().nom) }), porte(REGLAGES)));
  }; remplir();
  const main = h("main", {});
  racine.replaceChildren(h("aside", { class: "menu" }, h("button", { type: "button", class: "marque", "aria-label": "Tomarr, accueil", onclick: () => aller({ vue: "accueil" }) }, h("img", { src: fichier("logo.svg"), alt: "" })), nav),
    h("div", { class: "toile" }, h("header", { class: "tete" }, quete, chezLui, chezMoi), main));
  return coquille = { main, champ, quete, nav, effacer, remplir };
}
export const refaireMenu = () => { if (!coquille) return; coquille.remplir(); situer(S.ecran.vue); };
export const demonter = () => { coquille = null; ecrans.clear(); };
export const oublierEcrans = vue => { for (const [cle, x] of ecrans) if (!vue || x.vue === vue) ecrans.delete(cle); };
export function situer(vue) {
  const { nav, champ, effacer } = coquille, ici = PARTIES[vue] || "";
  for (const b of nav.querySelectorAll("button")) b.dataset.vue === ici || b.dataset.plus?.split(" ").includes(ici) ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
  nav.classList.toggle("en-reglages", ici === "reglages"); for (const [q, x] of [[".vers-hors", "hors"], [".chez-moi", "profil"]]) document.querySelector(q)?.toggleAttribute("aria-current", ici === x);
  champ.dits = INVITES[ici] || INVITES[""]; inviter(champ); champ.setAttribute("aria-label", champ.dits[0]);
  if (!["recherche", "chez"].includes(vue) && document.activeElement !== champ) { champ.value = ""; effacer.hidden = true; }
}
export function cadre(vue, ...contenu) {
  monter();
  S.jeton = ++compteur;
  S.ecran = { vue, noeud: h("div", { class: "ecran " + ({ serie: "fiche chez-soi", livre: "fiche chez-soi" }[vue] || vue) }, ...contenu), jeton: S.jeton, genre: S.genre };
  coquille.main.replaceChildren(S.ecran.noeud); situer(vue); poserTete();
  return S.jeton;
}
/* sortie de la page, une rangée revient à son début : on note celles qui ont bougé, pour les remettre où elles étaient */
document.addEventListener("scroll", e => { const t = e.target; if (t.nodeType === 1 && S.ecran?.noeud.contains(t)) (S.ecran.rangs ||= new Set()).add(t); }, { capture: true, passive: true });
function memoriser(etat) {
  if (S.cle && S.ecran && (GARDEES.includes(S.ecran.vue) || S.ecran.pret) && !document.querySelector(".liseuse")) {
    const places = [...S.ecran.rangs || []].filter(t => t.isConnected).map(t => [t, t.scrollLeft, t.scrollTop]);
    ecrans.delete(S.cle); ecrans.set(S.cle, Object.assign(S.ecran, { cle: S.cle, etat: etat || S.ecran.etat, places, y: scrollY, couleur: S.couleur, teint: S.teint, quand: Date.now(), texte: coquille?.champ.value }));
    if (ecrans.size > 14) { const portes = Object.values(PORTES).map(laissee); ecrans.delete([...ecrans].find(([, x]) => !portes.includes(x))?.[0]); }
  }
}
/* une page qui n'est plus gardée se refait : elle redescend où on l'avait laissée dès qu'elle est assez longue, sauf si on l'a touchée avant */
function redescendre(y) {
  const cle = S.cle, touches = ["wheel", "touchstart", "pointerdown", "keydown"], stop = () => { S.remonte = false; veille.disconnect(); clearTimeout(fin); touches.forEach(t => removeEventListener(t, stop)); };
  const voir = () => { if (S.cle !== cle) return stop(); if (document.documentElement.scrollHeight - innerHeight >= y - 4) { defiler(y); stop(); } }, veille = new ResizeObserver(voir), fin = setTimeout(stop, 8000);
  touches.forEach(t => addEventListener(t, stop, { passive: true })); veille.observe(racine);
}
const noterY = () => { if (S.cle && history.state?.cle === S.cle) history.replaceState({ ...history.state, y: Math.round(scrollY) }, ""); };
/* une page ouverte par quelqu'un d'autre sur cet appareil ne revient pas */
export const sienne = e => !e || !e.de || e.de === moi().id ? e : history.replaceState(null, "", "/");
/* rechargée, ou retrouvée après un autre site : la même place aussi */
addEventListener("pagehide", () => { try { sessionStorage.setItem("tomarr-place", `${S.cle} ${Math.round(hauteur)}`); } catch { /* navigation privée */ } });
const placeDe = e => { let l = []; try { l = (sessionStorage.getItem("tomarr-place") || "").split(" "); sessionStorage.removeItem("tomarr-place"); } catch { /* navigation privée */ } return e.vue === "lire" ? 0 : l[0] === e.cle ? +l[1] : e.y || 0; };
/* une page remplace l'autre d'un coup : deux pages en transparence l'une sur l'autre se lisent mal. Seule la couverture que l'on ouvre glisse jusqu'à sa fiche, et en revient */
const choisie = n => n?.querySelector("[style*=view-transition-name]"), glisse = (e, garde) => document.startViewTransition && !doux.matches && document.visibilityState === "visible" && (garde ? S.ecran?.vue === "fiche" && choisie(garde.noeud) : e.vue === "fiche" && choisie(S.ecran?.noeud));
function adresse(e) {
  const x = encodeURIComponent;
  return e.vue === "recherche" ? "#" + x(e.q) : e.vue === "chez" ? "#/chez/" + x(e.q) : e.vue === "accueil" ? "/" : e.vue === "categorie" ? "#/" + [e.genre, e.coin, e.liste].filter(Boolean).join("/") : ["fiche", "auteur"].includes(e.vue) ? "#" + e.vue
    : e.vue === "serie" ? `#/serie/${e.dessin}/${x(e.nom)}` : ["livre", "lire"].includes(e.vue) ? `#/${e.vue}/${e.id}` : e.vue === "collection" ? "#/bibliotheque" : e.vue === "liste" ? "#/ma-liste" + (e.sorte && e.sorte !== "liste" ? "/" + e.sorte : "") : e.vue === "laliste" ? "#/liste/" + e.id : e.vue === "reglages" && e.partie ? "#/reglages/" + e.partie : e.vue === "communaute" && e.qui ? "#/communaute/" + e.qui : "#/" + e.vue;
}
export function aller(e, remplacer) {
  const porte = Object.keys(e).length === 1 && PORTES[e.vue], ici = porte && S.ecran?.vue === porte && !S.ecran.dedans;
  if (ici && scrollY > 60 && !document.querySelector(".liseuse")) return scrollTo({ top: 0, behavior: doux.matches ? "auto" : "smooth" });
  noterY(); memoriser(history.state?.cle === S.cle ? history.state : null);
  let ancien = porte && !ici ? laissee(porte) : null; if (ancien?.quand < Date.now() - 9e5) ancien = null;  // au-delà d'un quart d'heure, une page neuve
  e = ancien ? { ...ancien.etat || e, cle: ancien.cle } : { ...e, de: moi().id, cle: `${Date.now()}-${++compteur}` };
  history[remplacer ? "replaceState" : "pushState"](e, "", adresse(e));
  if (S.perime) return location.reload();
  afficher(e, !!ancien);
}
export function afficher(e, retour) {
  e ||= {};
  if (!e.cle) { e = { vue: "accueil", ...e, de: moi().id, cle: `${Date.now()}-${++compteur}` }; history.replaceState(e, ""); }  // la toute première page se retrouve aussi
  const garde = retour && ecrans.get(e.cle);
  S.fermerLecture?.();  // le livre ouvert par-dessus se referme avant que la page change
  const changer = () => {
    S.cle = e.cle; S.mesurer?.(garde?.vue || e.vue, !!garde);
    if (garde) {
      S.ecran = garde; S.jeton = garde.jeton; S.genre = garde.genre;
      monter().main.replaceChildren(garde.noeud); situer(garde.vue);
      if (["recherche", "chez"].includes(garde.vue)) { coquille.champ.value = garde.texte || garde.q || e.q; coquille.effacer.hidden = false; }
      couleur(garde.couleur); if (garde.teint) teindre(garde.teint);
      for (const [t, left, top] of garde.places) t.scrollTo({ left, top, behavior: "instant" });
      defiler(garde.y); poserTete(); S.ecran.revenir?.(); return;
    }
    defiler(0);
    if (S.hors) e = S.sansReseau(e);
    const y = placeDe(e); S.remonte = y > 0; (S.vues[e.vue] || S.vues.accueil)(e); if (y > 0) redescendre(y);
  };
  if (!glisse(e, garde)) return changer(); const t = document.startViewTransition(changer); t.ready.catch(() => {}); t.finished.catch(() => {});  // un navigateur qui renonce à l'effet change quand même de page
}
/* ce que l'on regarde reste sous les yeux : quand une rubrique apparaît, disparaît ou grandit au-dessus, la page suit d'autant. On tient d'abord ce que le doigt vient de toucher */
addEventListener("pointerdown", e => { if (S.ecran?.noeud.contains(e.target)) S.ecran.doigt = [".livre,.conseil,li", "section"].map(s => e.target.closest(s)).filter(Boolean); }, { capture: true, passive: true });
export function fixe(f) {
  const la = S.ecran?.noeud; if (!la?.isConnected) return f();
  const vu = e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.bottom > 80 && r.top < innerHeight - 40; };
  const reperes = (S.ecran.doigt || []).filter(e => la.contains(e) && vu(e)); if (hauteur > 80) reperes.push(...[...la.querySelectorAll(".page>*,section")].filter(vu).sort((a, b) => Math.abs(a.getBoundingClientRect().top - 80) - Math.abs(b.getBoundingClientRect().top - 80)).slice(0, 4));
  const avant = reperes.map(e => e.getBoundingClientRect().top), r = f(); if (reperes.length) ranger(); const k = reperes.findIndex(e => e.isConnected && e.offsetHeight);
  if (k >= 0) { const d = reperes[k].getBoundingClientRect().top - avant[k]; if (Math.abs(d) >= 1) scrollBy({ top: d, behavior: "instant" }); }
  return r;
}
export const quitter = () => memoriser();
export const partout = f => { for (const x of [S.ecran, ...ecrans.values()]) if (x) x.noeud.querySelectorAll(".livre,.conseil").forEach(f); };
export const retour = texte => h("button", { type: "button", class: "retour", onclick: () => history.length > 1 ? history.back() : aller({ vue: "accueil" }) }, icone("gauche"), texte || "Retour");
