import { S, h, api, icone, majuscule, annoncer, num } from "./outils.js";
import { tr, LOC } from "./langue.js";

/* ---------- ce que vit l'écran : ses erreurs et ses lenteurs partent dans le journal du serveur. Jamais un nom ni un texte tapé : la page, des durées, et ce qui a cassé ---------- */
const file = [], rythme = {}; let minuteur = null, dit = 0;
function partir() {
  clearTimeout(minuteur); minuteur = null; if (!file.length || S.hors || !S.etat?.connecte) return;
  fetch("/api/journal", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json", "X-Tomarr": "1" }, body: JSON.stringify({ lignes: file.splice(0, 20) }) }).catch(() => {});
}
export function raconter(sorte, quoi, plus) { if (file.length > 40 || ++dit > 300) return; file.push({ sorte, quoi, ...plus }); minuteur ??= setTimeout(partir, 5000); }
const bilan = () => { const l = Object.entries(rythme); if (!l.length) return; raconter("ecran", "Pages ouvertes", { ou: reseau(), pages: l.map(([vue, t]) => `${vue} : ${t.length} fois, ${Math.round(t.reduce((a, b) => a + b, 0) / t.length)} ms en moyenne, ${Math.round(Math.max(...t))} au plus`) }); for (const k in rythme) delete rythme[k]; };
setInterval(bilan, 6e5); addEventListener("pagehide", () => { bilan(); partir(); });
const reseau = () => location.protocol === "https:" ? "par internet" : "réseau privé";

const ANODINES = /ResizeObserver loop|AbortError|aborted|Load failed|Failed to fetch|NetworkError|Pas de connexion|Reconnecte-toi|view transition|Skipped/i;
addEventListener("error", e => {
  if (e.target?.tagName) return;  // une image absente : comptée avec la page
  if (e.message && !ANODINES.test(e.message)) raconter("erreur", "Écran : " + e.message, { page: S.ecran?.vue, ou: `${(e.filename || "").split("/").pop()}:${e.lineno}`, trace: String(e.error?.stack || "").slice(0, 1200) });
}, true);
addEventListener("unhandledrejection", e => { const t = String(e.reason?.message || e.reason || ""); if (t && !e.reason?.reseau && !e.reason?.code && !ANODINES.test(t)) raconter("erreur", "Écran : " + t, { page: S.ecran?.vue, trace: String(e.reason?.stack || "").slice(0, 1200) }); });

/* une page est finie quand plus rien n'attend dans ce que l'on voit : ni carte grise, ni couverture en chemin */
const PATIENCE = 1500; let tour = 0;
const VUES = { accueil: "Accueil", categorie: "Découvrir", collection: "Bibliothèque", fiche: "Page d'un livre", livre: "Livre de la bibliothèque", serie: "Page d'une série", liste: "Mes listes", laliste: "Une liste", chez: "Page d'un auteur", calendrier: "Calendrier", demandes: "Demandes", telechargements: "Téléchargements", communaute: "Communauté", profil: "Profil", reglages: "Réglages", recherche: "Recherche" };
/* le navigateur dit lui-même ce qui est en vue, à son prochain dessin : mesurer à sa place l'obligerait à remettre la page en forme */
const manquent = () => {
  const l = [...[...document.querySelectorAll(".fantome,.sans-image.arrive")].slice(0, 60), ...[...document.images].filter(i => !i.complete)]; if (!l.length) return 0;
  return new Promise(fini => { const o = new IntersectionObserver(v => { o.disconnect(); fini(v.filter(x => x.isIntersecting && x.boundingClientRect.width > 20).length); }); for (const e of l) o.observe(e); });
};
const chemin = u => new URL(u).pathname.replace(/^\/api\//, "");
S.mesurer = (vue, garde) => {
  const n = ++tour, premiere = n === 1, debut = premiere ? 0 : performance.now(); let avant = performance.now(), fige = 0, calme = 0, tard = false;
  if (!premiere) performance.clearResourceTimings?.();
  const finir = (ms, reste) => {
    vue = premiere ? "Première page" : VUES[vue] || vue; (rythme[vue] ||= []).push(ms); if (ms < PATIENCE && !reste) return;
    const r = performance.getEntriesByType("resource").filter(x => x.startTime >= debut && x.name.includes("/api/") && !x.name.endsWith("/api/journal")), images = r.filter(x => /\/api\/(image|couverture|photo|logo)\b/.test(x.name)), part = x => Math.round(x.serverTiming?.find(y => y.name === "tomarr")?.duration || 0);
    const l = r.filter(x => !images.includes(x)).sort((a, b) => b.duration - a.duration).slice(0, 5), pires = images.sort((a, b) => b.duration - a.duration);
    raconter("ecran", reste ? `${vue} : pas finie après 20 s` : vue, { ms: Math.round(ms), ou: reseau(), fige: fige > 300 ? Math.round(fige) : undefined, attend: reste || undefined, images: images.length || undefined,
      demandes: l.map(x => `${chemin(x.name)} : ${Math.round(x.duration)} ms, dont ${part(x)} de serveur`), image: pires[0] && pires[0].duration > 700 ? `la plus longue ${Math.round(pires[0].duration)} ms, dont ${part(pires[0])} de serveur` : undefined });
  };
  const voir = async () => {
    const t = performance.now(); if (t - avant > 320) fige += t - avant - 120; avant = t;
    if (document.hidden) tard = true; if (n !== tour || tard) return;  // déjà ailleurs, ou l'onglet dort : la mesure ne vaut plus rien
    const reste = await manquent(); if (n !== tour) return; if (!reste) { if (++calme > 1) return finir(t - debut - 240); } else calme = 0;
    if (t - debut > 20000) return finir(t - debut, reste); setTimeout(voir, 110);
  };
  setTimeout(voir, garde ? 60 : 120);
};

/* ---------- la page de l'admin ---------- */
const FILTRES = [["", "Tout"], ["erreur", "Erreurs"], ["lent", "Lenteurs"], ["recherche", "Recherches"], ["demande", "Demandes"], ["fichier", "Téléchargements"], ["site", "Sites"]];
const temps = ms => ms >= 1000 ? `${num((ms / 1000).toFixed(ms < 10000 ? 1 : 0))} s` : `${Math.round(ms)} ms`, CACHES = ["t", "sorte", "quoi", "ms", "trace", "grave", "rien"];
const NOMS = { adresse: "Adresse", requete: "Requête", ko: "Poids en Ko", dit: "Il dit", raisons: "Écartées", vues: "Versions vues", manque: "Manque", prochain: "Prochain essai", demandes: "Questions", fige: "Figé", ou: "Où", pendant: "Pendant ce temps", sur: "Sur", page: "Page", muets: "Muets", premier: "Premier résultat", categories: "Trouvé", auteurs: "Auteurs", pages: "Pages", les_plus_longues: "Les plus longues", sites: "Sites", image: "Image", images: "Images", etat: "Réponse", depuis: "Depuis", pour: "Pour", avant: "Répété avant" };
const ecrire = (k, v) => Array.isArray(v) ? v.join("\n") : typeof v === "object" ? Object.entries(v).map(([a, b]) => `${a} : ${typeof b === "object" ? Object.entries(b).map(([c, d]) => `${c} ${d}`).join(", ") : b}`).join("\n") : ["fige", "premier", "moitie", "neuf_sur_dix", "maxi"].includes(k) ? temps(v) : String(v);
function ligne(d) {
  const plus = Object.entries(d).filter(([k]) => !CACHES.includes(k)), genre = d.sorte === "erreur" ? "ko" : d.sorte === "lent" || d.sorte === "ecran" && d.ms ? "tiede" : d.rien ? "vide-trouve" : "";
  const tete = [h("time", {}, new Date(d.t * 1000).toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit", second: "2-digit" })), h("i", { class: genre }), h("span", {}, d.quoi), d.ms ? h("small", {}, temps(d.ms)) : ""];
  return plus.length || d.trace ? h("details", { class: "trait-journal" }, h("summary", {}, tete), h("dl", {}, plus.map(([k, v]) => [h("dt", {}, NOMS[k] || majuscule(k.replace(/_/g, " "))), h("dd", {}, ecrire(k, v))])), d.trace && h("pre", {}, d.trace)) : h("div", { class: "trait-journal" }, tete);
}
export async function pageJournal(zone, r, { vivant }) {
  let sorte = "", fin = 0, jour = "", occupe = false; const filtres = h("div", { class: "filtres-journal", role: "group", "aria-label": "Que montrer ?" }), liste = h("div", { class: "journal" }), pied = h("div", { class: "pied-journal" });
  const q = h("input", { type: "search", class: "champ", placeholder: "Un titre, un site", "aria-label": "Chercher dans le journal", autocomplete: "off", spellcheck: "false" }); let attente = null;
  q.addEventListener("input", () => { clearTimeout(attente); attente = setTimeout(() => charger(true), 300); });
  zone.append(h("div", { class: "tete-journal" }, q, h("a", { class: "bouton doux", href: "/api/journal/fichier", download: "" }, icone("telecharger"), "Télécharger")), filtres, liste, pied);
  const voir = new IntersectionObserver(l => { if (l.some(x => x.isIntersecting) && pied.dataset.suite) charger(); }, { rootMargin: "600px" }); voir.observe(pied);
  async function charger(neuf) {
    if (occupe && !neuf) return; occupe = true; const demande = charger.n = (charger.n || 0) + 1; let j;
    try { j = await api(`journal?sorte=${sorte}&q=${encodeURIComponent(q.value)}${neuf ? "" : "&avant=" + fin}`); } catch (x) { occupe = false; return annoncer(majuscule(x.message), true); }
    if (!vivant() || demande !== charger.n) return; occupe = false;
    if (neuf) { jour = ""; liste.replaceChildren(); filtres.replaceChildren(...FILTRES.map(([id, nom]) => h("button", { type: "button", "aria-pressed": String(id === sorte), onclick: () => { sorte = id; charger(true); } }, nom, id && j.compte[id] ? h("small", {}, num(j.compte[id])) : ""))); }
    for (const d of j.lignes) { const le = new Date(d.t * 1000).toLocaleDateString(LOC, { weekday: "long", day: "numeric", month: "long" }); if (le !== jour) liste.append(h("h2", {}, majuscule(jour = le))); liste.append(ligne(d)); fin = d.t; }
    pied.dataset.suite = j.suite ? "1" : ""; if (!liste.firstChild) liste.append(h("p", { class: "dit" }, tr("Rien à signaler.")));
  }
  await charger(true);
}
