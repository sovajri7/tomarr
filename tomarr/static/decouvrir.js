import { S, GENRES, lue, modere, h, api, annoncer, majuscule, icone, couleur, cadre, aller, cacher, retour, visage } from "./outils.js";
import { allees, attente, choixGenre } from "./etal.js";
import { suivreEnvies } from "./envies.js";
import { livre, mur, voulue } from "./cartes.js";

/* ---------- ce qui a déjà été lu, gardé dix minutes ---------- */
let garde = {};
export const oublierRayons = () => { garde = {}; };
export const oublierRayon = motif => { for (const c of Object.keys(garde)) if (motif.test(c)) delete garde[c]; };
/* ce que tu viens de demander l'est aussi dans les listes déjà lues */
export const noterDemande = (o, pareille) => { for (const p of Object.values(garde)) p?.then?.(r => r.oeuvres?.forEach(x => { if (pareille(x)) x.demande = o.demande; }), () => {}); };
suivreEnvies(() => oublierRayon(/pourtoi|parceque|mix-toi/));  // tes suggestions changent avec tes goûts
export function lu(chemin) {
  if (!garde.quand || garde.quand < Date.now() - 6e5) garde = { quand: Date.now() };
  return garde[chemin] ||= api(chemin).catch(x => { delete garde[chemin]; throw x; });
}
const figure = a => h("button", { type: "button", class: "figure", onclick: () => aller({ vue: "auteur", nom: a.nom, famille: a.famille, voix: a.voix, image: a.image }) }, visage(a.image, a.nom), h("span", { class: "nom" }, a.nom));

/* ---------- un mur sans fin : quand une liste est épuisée, la suivante prend le relais sous son nom ---------- */
function remplir(place, listes, { carres, vide } = {}) {
  const m = mur(attente(), carres), pied = h("div", { class: "mur-pied" }), vus = new Set();
  place.replaceChildren(m, pied);
  let page = 0, k = 0, pose = 0, occupe = false, fini = false, titre = null, avance = null, feuillette = false; const vides_ = attente(10), oter = () => vides_.forEach(x => x.remove());
  const lire = () => { const x = avance || listes[k].lire(page + 1); avance = null; return x; };
  const tot = () => { if (feuillette && !occupe && !fini && !avance && m.isConnected && !listes[k].attend) { avance = lire(); avance.catch(() => {}); } };
  addEventListener("scroll", () => { feuillette = true; tot(); }, { passive: true, once: true });  // dès qu'on feuillette, la page suivante se prépare
  const guetteur = new IntersectionObserver(v => v.some(x => x.isIntersecting) && pose + page && plus(), { rootMargin: "1400px 0px" });
  async function plus() {
    if (occupe || fini || !m.isConnected && page) return;
    occupe = true; const lent = setTimeout(() => pose && m.append(...vides_), 120);
    try {
      for (let vides = 0; vides < 12 && !fini; vides++) {  // des pages déjà vues : on saute plus loin sans attendre qu'on redescende
        if (listes[k].attend) pied.replaceChildren(h("span", { class: "dit" }, listes[k].attend));
        const r = await lire(); if (!m.isConnected && place.firstChild !== m) return;
        const neufs = r.oeuvres.filter(o => voulue(o) && !vus.has(o.id) && vus.add(o.id)).map(o => livre({ ...o }));
        if (!pose) m.replaceChildren(); else if (neufs.length) oter();
        if (neufs.length) { if (titre) { m.append(h("h2", { class: "relais" }, titre)); titre = null; } m.append(...neufs); pose += neufs.length; }
        page++;
        if (!r.suite) { page = 0; k++; if (k >= listes.length) fini = true; else titre = pose ? listes[k].nom : null; }
        if (neufs.length && m.lastChild.getBoundingClientRect().top > innerHeight) break;
      }
      clearTimeout(lent); oter(); if (!pose && fini) m.replaceWith(h("p", { class: "vide" }, vide || "Cette liste est vide pour l'instant."));
      pied.replaceChildren(); occupe = false;
      if (!fini) { guetteur.unobserve(pied); guetteur.observe(pied); tot(); }  // si le bas est encore en vue, la suite arrive aussitôt
    } catch (x) {
      clearTimeout(lent); oter(); occupe = false; if (!pose) m.replaceChildren(); guetteur.unobserve(pied);
      pied.replaceChildren(h("span", { class: "dit ko" }, majuscule(x.message)), h("button", { type: "button", class: "bouton doux", onclick: plus }, "Réessayer"));
    }
  }
  return plus();
}
const lireRayon = id => p => p === 1 ? lu("rayon/" + id) : api(`rayon/${id}?page=${p}`);

/* ---------- feuilleter une catégorie : ses genres, ses listes, un mur ---------- */
async function feuilleter(e, { onglets, colonne, choix, place, genre }) {
  let carte, coin = e.coin || "", liste = e.liste || "";
  try { carte = await lu("parcourir?genre=" + genre); } catch (x) { place.replaceChildren(h("p", { class: "vide" }, majuscule(x.message))); return; }
  const listes = () => carte.coins.find(c => c.id === coin)?.listes || carte.listes;
  const bouton = (nom, actif, f, signe) => h("button", { type: "button", "aria-pressed": String(actif), onclick: f }, signe && icone(signe), nom);
  function noter() { const s = { ...history.state, coin: coin || undefined, liste: liste || undefined, }; history.replaceState(s, "", "#/" + [genre, coin, liste].filter(Boolean).join("/")); }
  const prendre = id => { coin = id; montrer(""); if (scrollY > 200) scrollTo({ top: 0 }); };
  function montrer(id) { liste = id; noter(); peindre(); }
  function peindre() {
    if (!carte.coins.some(c => c.id === coin)) coin = "";
    const l = listes(), ici = l.find(x => x.id === liste) || l[0]; if (!ici) return;
    if (colonne && !colonne.firstChild) colonne.replaceChildren(...allees(carte.coins, coin, prendre));
    colonne?.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.coin === coin)));
    choix?.replaceChildren(choixGenre(carte.coins, coin, prendre));
    const f = onglets.contains(document.activeElement);
    onglets.replaceChildren(...l.map(x => bouton(x.nom, x === ici, () => montrer(x.id)))); onglets.dataset.ici = ici.id; onglets.hidden = l.length < 2;
    if (f) onglets.querySelector("[aria-pressed=true]")?.focus();
    if (ici.id === "visages") {
      place.replaceChildren(h("div", { class: "visages" }, attente(12)));
      return lu("galerie?genre=" + genre).then(r => { if (onglets.dataset.ici === ici.id) place.replaceChildren(h("div", { class: "visages" }, r.auteurs.map(figure))); }).catch(x => place.replaceChildren(h("p", { class: "vide" }, majuscule(x.message))));
    }
    /* après cette liste : les autres du même genre, puis les genres voisins */
    const c = carte.coins.find(x => x.id === coin), k = l.indexOf(ici), voisins = c ? carte.coins.filter(x => x !== c && x.famille === c.famille) : carte.coins;
    const suivantes = [...l.slice(k + 1), ...l.slice(0, k)].filter(x => x.id !== "visages"), plusLoin = voisins.map(x => ({ id: x.listes[0].id, nom: x.nom })), pris = new Set();
    remplir(place, [ici, ...suivantes, ...plusLoin].filter(x => !pris.has(x.id) && pris.add(x.id)).map(x => ({ nom: x.nom, lire: lireRayon(x.id) })), { carres: genre === "audio" });
  }
  peindre(); noter();
}

/* ---------- découvrir : une catégorie à la fois, la dernière que tu as regardée ---------- */
const vueDecouvrir = () => { const g = localStorage.getItem("tomarr-decouvrir"), k = GENRES.some(x => x[0] === g && g !== "tout" && lue(g)) ? g : S.etat.ordre?.[0] || "livre"; history.replaceState({ ...history.state, vue: "categorie", genre: k }, "", "#/" + k); vueCategorie({ genre: k }); };
function vueCategorie(e) {
  const g = GENRES.find(x => x[0] === e.genre && x[0] !== "tout"); if (!g) return S.vues.accueil({});
  S.genre = g[0]; try { localStorage.setItem("tomarr-decouvrir", g[0]); } catch { /* navigation privée */ }
  const portes = h("div", { class: "sortes grandes", role: "group", "aria-label": "Catégorie" }, GENRES.slice(1).filter(([id]) => lue(id) || id === e.genre).map(([id, nom]) => h("button", { type: "button", "data-g": id, "data-id": id, "aria-pressed": String(id === g[0]), onclick: () => id !== g[0] && aller({ vue: "categorie", genre: id }) }, icone(id), nom)));
  const colonne = h("nav", { class: "allees", "aria-label": "Genres" }), choix = h("div", { class: "choix" }), onglets = h("div", { class: "onglets", role: "group", "aria-label": "Que montrer ?" }), place = h("div", {}, mur(attente(), g[0] === "audio"));
  cadre("categorie", h("div", { class: "enseigne" }, h("div", { class: "titre" }, h("h1", {}, "Découvrir"), cacher()), portes), h("div", { class: "page rayonnages" }, colonne, h("div", { class: "contenu-rayon" }, choix, onglets, place))); couleur(g[0]);
  portes.querySelector("[aria-pressed=true]").scrollIntoView({ block: "nearest", inline: "center" });
  feuilleter(e, { onglets, colonne, choix, place, genre: g[0] });
}

/* ---------- un auteur ---------- */
async function vueAuteur(e) {
  const actions = h("div", { class: "pied" }), tete = visage(e.image, e.nom), place = h("div");
  cadre("auteur", h("div", { class: "page" }, retour(), h("div", { class: "titre auteur-tete" }, tete, h("div", {}, h("h1", { translate: "no" }, e.nom), actions)), place)); couleur({ livre: "livre", audio: "audio" }[e.famille]);
  if (!e.image) api(`portrait?nom=${encodeURIComponent(e.nom)}&famille=${e.famille}`).then(r => { if (r.image) tete.replaceWith(visage(r.image, e.nom)); }).catch(() => {});
  const bouton = (id, ref) => {
    if (!modere()) return [];
    const b = h("button", { type: "button", class: "bouton" + (id ? " doux" : ""), onclick: async () => {
      b.disabled = true;
      try {
        if (id) { await api("auteurs/" + id, "DELETE"); annoncer(`Tu ne suis plus ${e.nom}`); actions.replaceChildren(...bouton(null, ref)); }
        else { const r = await api("auteurs", "POST", { nom: e.nom, famille: e.famille, ref }); annoncer(`Tu suis ${e.nom}`); actions.replaceChildren(...bouton(r.id, ref)); }
      } catch (x) { annoncer(majuscule(x.message), true); b.disabled = false; }
    } }, id ? "Ne plus suivre" : "Suivre cet auteur");
    return [b, h("span", { class: "dit" }, id ? "Ses nouveautés s'ajoutent toutes seules à tes demandes." : "Ses prochains livres s'ajouteront tout seuls à tes demandes.")];
  };
  await remplir(place, [{ lire: async () => {
    const r = await api(`auteur?nom=${encodeURIComponent(e.nom)}&famille=${e.famille}&ref=${e.ref || ""}${e.voix ? "&voix=true" : ""}`);
    actions.replaceChildren(...(e.voix ? [h("span", { class: "dit" }, "Ce que cette voix a enregistré.")] : bouton(r.suivi, r.ref)));
    return { ...r, suite: false };
  } }, ...(e.voix || e.famille === "audio" ? [] : [{ nom: "Aussi en librairie", attend: "Recherche de ses livres papier à la Bibliothèque nationale…", lire: async () => ({ ...await api(`auteur?nom=${encodeURIComponent(e.nom)}&famille=${e.famille}&ref=${e.ref || ""}&page=2`), suite: false }) }])],
  { carres: e.famille === "audio", vide: "Aucun livre trouvé à ce nom dans les catalogues français." });
}
Object.assign(S.vues, { decouvrir: vueDecouvrir, categorie: vueCategorie, auteur: vueAuteur });
