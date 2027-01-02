import { S, GENRES, h, api, fil, annoncer, majuscule, icone, couleur, cadre, monter, aller, modere, visage, pluriel, sansAccent } from "./outils.js";
import { livre, mur, attente } from "./cartes.js";
import { piste, derouler } from "./etal.js";
import { champ as saisie, formulaire } from "./compte.js";
import { deuxPortees, trouver, lireBiblio, biblio } from "./biblio.js";

/* ---------- recherche : on tape, ça s'affiche ---------- */
const NOMS_G = Object.fromEntries(GENRES);
let coupe = null, minuterie = null;

/* ceux dont c'est le nom : un clic ouvre toute leur œuvre */
const portraits = new Map();
export function desAuteurs(l) {
  if (!l?.length) return null;
  return h("section", { class: "auteurs-trouves", "aria-label": "Auteurs" }, l.map(a => {
    const v = h("span", { class: "rond-visage" }, visage(a.image || portraits.get(a.nom), a.nom)), b = h("button", { type: "button", class: "auteur-trouve", onclick: () => aller({ vue: "auteur", nom: a.nom, famille: a.famille, ref: a.ref || undefined, image: a.image || portraits.get(a.nom) || undefined }) }, v, h("span", {}, h("b", {}, a.nom), h("small", {}, a.chez ? `${pluriel(a.chez, "livre")} dans la bibliothèque` : "Toute son œuvre")));
    if (!a.image && a.chez && !portraits.has(a.nom)) { portraits.set(a.nom, null); api(`portrait?nom=${encodeURIComponent(a.nom)}&famille=${a.famille}`).then(r => { if (r.image) { portraits.set(a.nom, r.image); v.replaceChildren(visage(r.image, a.nom)); } }).catch(() => {}); }
    return b;
  }));
}
/* son nom est tapé en entier : ses livres sont là tout de suite */
function lignee(a) {
  const audio = a.famille === "audio", { p: rang, e: fleches } = piste(audio ? "carres" : ""), voir = () => aller({ vue: "auteur", nom: a.nom, famille: a.famille, ref: a.ref || undefined, image: a.image || portraits.get(a.nom) || undefined });
  const s = h("section", { class: "rangee", "aria-label": `Les livres de ${a.nom}` }, h("div", { class: "rangee-tete" }, h("h2", {}, h("button", { type: "button", onclick: voir, title: "Tout voir" }, `Les livres ${/^[aeiouàâéèêîïôû]/i.test(a.nom) ? "d'" : "de "}${a.nom}`)), fleches), rang); rang.append(...attente().slice(0, 12)); s.qui = a.nom + a.famille;
  const u = `auteur?nom=${encodeURIComponent(a.nom)}&famille=${a.famille}&ref=${a.ref || ""}`;
  api(u).then(r => r.oeuvres.length || audio ? r : api(u + "&page=2")).then(r => r.oeuvres.length ? derouler(rang, r.oeuvres, o => livre(o)) : s.remove()).catch(() => s.remove());
  return s;
}
function page() {  /* tout ce qui appartient à une page de résultats */
  const p = { place: h("div", { class: "resultats" }), dit: h("p", { class: "sr", role: "status" }), cartes: new Map(), sections: new Map(), q: "", debut: 0, gens: h("div", { class: "gens" }), rien: h("p", { class: "rien-la", hidden: true }) };
  p.absent = h("p", { class: "absent", hidden: true }, "Il n'y est pas ?", h("button", { type: "button", class: "lien", onclick: () => decrire(p) }, "Ajoute-le à la main"));
  p.filtres = h("div", { class: "coins", role: "group", "aria-label": "Chercher dans" }, GENRES.map(([id, nom]) => h("button", { type: "button", "data-id": id, onclick: () => changer(p, id) }, id !== "tout" && icone(id), nom)));
  for (const e of ["pointermove", "pointerdown", "focusin"]) p.place.addEventListener(e, x => { if (e !== "pointermove" || x.movementX || x.movementY) p.touche = true; }, { passive: true });
  return p;
}
const RIEN = { livre: "Aucun livre", bd: "Aucune BD", comic: "Aucun comic", manga: "Aucun manga", webtoon: "Aucun webtoon", audio: "Aucun livre audio" };
const cocher = p => p.filtres.childNodes.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.id === S.genre)));
/* deux rangées par catégorie ; « Tout voir » ouvre la catégorie, où la recherche va bien plus loin */
function section(genre, plus) {
  const rang = mur([], genre === "audio"), nom = h("h2", {}, icone(genre), NOMS_G[genre]), tout = h("button", { type: "button", class: "lien", hidden: true, onclick: () => { rang.classList.remove("court"); tout.hidden = true; plus(); } });
  const s = h("section", { class: "groupe", "data-g": genre }, h("div", { class: "groupe-tete" }, nom, tout), rang); rang.classList.add("court"); s.rang = rang;
  s.compter = () => { const n = getComputedStyle(rang).gridTemplateColumns.split(" ").length * 2, c = rang.children.length; rang.style.setProperty("--max", n); [...rang.children].forEach((x, i) => x.classList.toggle("trop", i >= n)); tout.hidden = !rang.classList.contains("court") || c <= n; tout.textContent = `Tout voir (${c})`; };
  return s;
}
function changer(p, id) {
  S.genre = id; S.ecran.genre = id; couleur(id); cocher(p);
  if (S.ecran.vue === "recherche") history.replaceState({ ...history.state, genre: id }, "");
  lancer(p, p.q, true);
}
/* un livre qu'aucun catalogue ne connaît : son titre suffit, et il se demande comme les autres */
function decrire(p, numero) {
  const genre = h("select", { class: "champ" }, GENRES.slice(1).map(([id, nom]) => h("option", { value: id, selected: id === (S.genre === "tout" ? "livre" : S.genre) }, nom)));
  const [titre, t] = saisie("Titre", numero ? "" : majuscule(p.q), { required: true, maxlength: 200, autofocus: true, large: true }), [auteur, a] = saisie("Auteur", "", { maxlength: 200 }), [isbn, i] = saisie("ISBN, au dos du livre", numero || "", { inputmode: "numeric", maxlength: 24, placeholder: "Facultatif, donne la couverture" });
  formulaire("Ajouter un livre", null, [t, a, h("label", {}, "Catégorie", genre), i], async () => {
    const r = await api("catalogue", "POST", { titre: titre.value, auteurs: auteur.value, genre: genre.value, isbn: isbn.value });
    setTimeout(() => aller({ vue: "fiche", numero: null, oeuvre: r.oeuvre })); return "Livre ajouté, tu peux le demander";
  }, "Ajouter");
  titre.select();
}
const DITS = { isbn: "cet ISBN", ean: "ce code-barres", asin: "ce code Audible", anilist: "cette fiche AniList", apple: "cette fiche Apple Books" };
function peindre(p, m) {
  let gens = m.identifiant ? [] : m.auteurs; p.absent.hidden = p.vite || m.reste > 0 || !!m.provisoire || !!m.identifiant || !Object.keys(m.rayons).length;
  if (gens && !/\S\s+\S/.test(p.q.trim())) {  // « dune » ou « germinal » est d'abord un titre : un homonyme ne se montre que s'il a écrit un de ces livres
    const l = Object.values(m.rayons).flat(), eux = new Set(l.flatMap(o => o.auteurs.map(sansAccent)));
    if (l.length || m.reste > 0) gens = gens.filter(x => x.chez || eux.has(sansAccent(x.nom)));
  }
  if (gens) {
    const a = !p.vite && gens.find(x => x.exact), signe = JSON.stringify([!!a, gens.map(x => [x.nom, x.image])]);
    if (signe !== p.signe && (!p.touche || p.gens.firstChild)) { p.signe = signe; if (p.lignee?.qui !== (a ? a.nom + a.famille : "")) p.lignee = a ? lignee(a) : null; p.gens.replaceChildren(...[desAuteurs(gens), p.lignee].filter(Boolean)); }
  }
  const g = Object.entries(m.rayons).filter(([, l]) => l.length);
  const attend = m.reste > 0, seul = S.genre !== "tout" && g.length > 0 && !attend && !p.vite && !m.rayons[S.genre]?.length;
  p.rien.hidden = !seul; if (seul) p.rien.textContent = `${RIEN[S.genre]} à ce nom. Voici ce qui existe ailleurs.`;
  if (!g.length) {
    if (attend) return;
    p.sections.clear(); p.cartes.clear();
    if (m.court) { p.place.replaceChildren(h("p", { class: "vide" }, "Un ISBN a dix ou treize chiffres. Continue, la recherche partira toute seule.")); return; }
    if (m.identifiant) { p.place.replaceChildren(h("div", { class: "vide" }, h("h2", {}, m.faux ? "Cet ISBN n'est pas juste" : `Aucun livre connu avec ${DITS[m.identifiant]}`), h("p", {}, m.faux ? "Un de ses chiffres ne va pas avec les autres. Vérifie-le au dos du livre." : m.pannes.length ? "Un catalogue ne répond pas en ce moment. Réessaie dans un instant, ou cherche le titre." : "Les catalogues ne le connaissent pas. Cherche son titre, ou ajoute-le toi-même."), !m.faux && h("button", { type: "button", class: "bouton", onclick: () => decrire(p, m.identifiant === "isbn" ? p.q : " ") }, "L'ajouter à la main"))); p.dit.textContent = "Aucun résultat"; return; }
    if (p.gens.firstChild) { p.place.replaceChildren(h("p", { class: "vide" }, "Aucun titre à ce nom.")); p.dit.textContent = "Des auteurs répondent à ce nom"; return; }
    const ici = S.genre !== "tout";  // le titre existe peut-être dans une autre catégorie que celle qui est cochée
    p.place.replaceChildren(h("div", { class: "vide" }, h("h2", {}, ici ? `${RIEN[S.genre]} à ce nom` : `Rien au nom de « ${p.q} »`), h("p", {}, ici ? "La recherche n'a regardé que cette catégorie." : "Aucun catalogue ne le connaît. Ajoute-le à la main, et il se demande comme les autres."),
      ici && h("button", { type: "button", class: "bouton", onclick: () => changer(p, "tout") }, "Chercher partout"),
      h("button", { type: "button", class: ici ? "bouton doux" : "bouton", onclick: () => decrire(p) }, "L'ajouter à la main"),
      !ici && modere() && h("button", { type: "button", class: "bouton doux", onclick: () => aller({ vue: "fiche", numero: null, oeuvre: { id: "libre", source: "", genre: S.genre === "tout" ? "livre" : S.genre, titre: majuscule(p.q), auteurs: [], alias: [], serie: null, numero: null, est_serie: false, resume: "", image: null, libre: true } }) }, "Chercher sur mes sources")));
    p.dit.textContent = "Aucun résultat"; return;
  }
  // dès qu'on s'en sert, ce qui est à l'écran ne bouge plus : les réponses tardives s'ajoutent à la fin
  const fige = !m.provisoire && p.sur && (p.touche || scrollY > 40) && performance.now() - p.debut > 1000;
  const ordre = [];
  for (const [genre, l] of g) {
    let s = p.sections.get(genre);
    if (!s) { s = section(genre, () => S.genre !== genre && (changer(p, genre), scrollTo({ top: 0 }))); p.sections.set(genre, s); }
    let neuves = l.map(o => {
      const k = genre + (o.est_serie ? "|" + o.serie.toLowerCase() + "|" + (o.auteurs[0] || "") : o.id), a = p.cartes.get(k);  // une série garde sa carte, même quand un catalogue plus lent lui trouve un premier tome
      if (a && (a.o.id === o.id || a.o.image === o.image || p.touche)) return a;
      const c = livre(o, m.numero); p.cartes.set(k, c); return c;
    });
    if (fige) { const la = [...s.rang.children], nouvelles = new Set(neuves); neuves = [...la.filter(c => nouvelles.has(c)), ...neuves.filter(c => !la.includes(c))]; }
    if (s.rang.children.length !== neuves.length || neuves.some((c, i) => s.rang.children[i] !== c)) { s.rang.replaceChildren(...neuves); s.neuf = true; }
    ordre.push(s);
  }
  for (const [k] of p.sections) if (!m.rayons[k]?.length) p.sections.delete(k);
  const suite = fige ? [...[...p.place.children].filter(s => ordre.includes(s)), ...ordre.filter(s => s.parentNode !== p.place)] : ordre;
  if (p.place.children.length !== suite.length || suite.some((s, i) => p.place.children[i] !== s)) p.place.replaceChildren(...suite);
  for (const s of ordre) { if (S.genre !== "tout" && (Object.keys(m.rayons).length === 1 || s === p.sections.get(S.genre))) s.rang.classList.remove("court"); if (s.neuf) { s.compter(); s.neuf = false; } }
  if (!m.provisoire) p.sur = true;
  if (!attend) p.dit.textContent = pluriel(g.reduce((n, [, l]) => n + l.length, 0), "résultat");
}
async function lire(p, q, vite) {
  coupe?.abort(); const c = coupe = new AbortController(), { quete } = monter();
  p.vite = !!vite;
  if (!vite) { quete.classList.add("cherche"); if (p.place.querySelector(":scope > .vide") || !p.place.firstChild && /\d{9}/.test(q)) p.place.replaceChildren(h("p", { class: "vide" }, "Recherche en cours…")); }
  try {
    for await (const l of fil(`recherche?q=${encodeURIComponent(q)}&genre=${S.genre}${vite ? "&vite=true" : ""}`, { signal: c.signal })) {
      if (c !== coupe) return;
      const m = l[l.length - 1];  // une seule peinture par paquet reçu
      if (m.erreur) throw new Error(m.erreur);
      m.auteurs ??= l.findLast(x => x.auteurs)?.auteurs;  // les noms n'arrivent que sur une des lignes
      peindre(p, m);
    }
  } catch (x) { if (c !== coupe || x.name === "AbortError") return; p.place.firstChild ? annoncer("La recherche s'est interrompue, voici ce qui était déjà arrivé.", true) : p.place.replaceChildren(h("p", { class: "vide" }, "La recherche n'a pas abouti. Réessaie dans un instant.")); }
  finally { if (c === coupe) quete.classList.remove("cherche"); }
}
function lancer(p, q, tout) {
  clearTimeout(minuterie); clearTimeout(lancer.vite);
  p.rien.hidden = p.absent.hidden = true; p.q = q; p.sur = p.touche = false; p.debut = performance.now(); p.cartes = new Map();
  if (tout) return lire(p, q);
  lancer.vite = setTimeout(() => lire(p, q, true), 40);
  minuterie = setTimeout(() => { p.debut = performance.now(); lire(p, q); }, 380);
}
/* la même recherche, posée dans la page de la bibliothèque quand elle n'a rien */
export function chercherAilleurs() { S.genre = "tout"; const p = page(); cocher(p); return { noeud: h("div", {}, p.filtres, p.gens, p.rien, p.place, p.absent), lancer: q => lancer(p, q, true) }; }
S.vues.recherche = e => {
  if (e.genre) S.genre = e.genre;
  const p = page(), tete = h("div"), ecran = (cadre("recherche", p.dit, h("div", { class: "page" }, tete, p.filtres, p.gens, p.rien, p.place, p.absent)), S.ecran); couleur(S.genre); cocher(p);
  const { champ, effacer } = monter(), portees = q => { ecran.q = q; tete.replaceChildren(deuxPortees(q, "recherche", biblio() ? trouver(q).n : null)); };
  if (document.activeElement !== champ) champ.value = e.q; effacer.hidden = false;
  ecran.chercher = (q, tout) => { portees(q); lancer(p, q, tout); };
  ecran.taire = () => { clearTimeout(minuterie); clearTimeout(lancer.vite); coupe?.abort(); monter().quete.classList.remove("cherche"); };
  ecran.chercher(e.q, !e.vif); if (!biblio()) lireBiblio().then(() => ecran.noeud.isConnected && portees(ecran.q)).catch(() => {});
};
