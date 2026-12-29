import { S, GENRES, moi, modere, admin, h, api, annoncer, majuscule, icone, couleur, cadre, aller, cacher, retour, visage, image, tirages, versGenre, oublierEcrans, teinteDe, fixe, lire, unites } from "./outils.js";
import { allees, choixGenre, piste, sansFin, derouler } from "./etal.js";
import { envies, voirListe, suivreEnvies, ronds } from "./envies.js";
import { lireCalendrier, jourDe, nomSortie, ouvrirSortie, dansCombien } from "./calendrier.js";
import { livre, mur, attente, lecture, ecarter, voulue, pasPourMoi, refaire } from "./cartes.js";
import { lireTout, repartir, tableau, toutRefuser, mienne } from "./demandes.js";
import { lireCollection, biblio, cleSerie, placeDe, lireLectures, ouvrirSerie, face, unLivre, nouveaute } from "./biblio.js";
import { suivre } from "./telechargements.js";

/* ---------- ce qui a déjà été lu, gardé dix minutes ---------- */
let garde = {};
export const oublierRayons = () => { garde = {}; };
suivreEnvies(() => { for (const c of Object.keys(garde)) if (/pourtoi|parceque|mix-toi/.test(c)) delete garde[c]; });  // tes suggestions changent avec tes goûts
function lu(chemin) {
  if (!garde.quand || garde.quand < Date.now() - 6e5) garde = { quand: Date.now() };
  return garde[chemin] ||= api(chemin).catch(x => { delete garde[chemin]; throw x; });
}
const figure = a => h("button", { type: "button", class: "figure", onclick: () => aller({ vue: "auteur", nom: a.nom, famille: a.famille, voix: a.voix, image: a.image }) }, visage(a.image, a.nom), h("span", { class: "nom" }, a.nom));

/* ---------- un mur sans fin : quand une liste est épuisée, la suivante prend le relais sous son nom ---------- */
function remplir(place, listes, { carres, vide } = {}) {
  const m = mur(attente(), carres), pied = h("div", { class: "mur-pied" }), vus = new Set();
  place.replaceChildren(m, pied);
  let page = 0, k = 0, pose = 0, occupe = false, fini = false, titre = null;
  const guetteur = new IntersectionObserver(v => v.some(x => x.isIntersecting) && pose + page && plus(), { rootMargin: "1400px 0px" });
  async function plus() {
    if (occupe || fini || !m.isConnected && page) return;
    occupe = true;
    try {
      for (let vides = 0; vides < 12 && !fini; vides++) {  // des pages déjà vues : on saute plus loin sans attendre qu'on redescende
        if (listes[k].attend) pied.replaceChildren(h("span", { class: "dit" }, listes[k].attend));
        const r = await listes[k].lire(page + 1); if (!m.isConnected && place.firstChild !== m) return;
        const neufs = r.oeuvres.filter(o => voulue(o) && !vus.has(o.id) && vus.add(o.id)).map(o => livre({ ...o }));
        if (!pose) m.replaceChildren();
        if (neufs.length) { if (titre) { m.append(h("h2", { class: "relais" }, titre)); titre = null; } m.append(...neufs); pose += neufs.length; }
        page++;
        if (!r.suite) { page = 0; k++; if (k >= listes.length) fini = true; else titre = pose ? listes[k].nom : null; }
        if (neufs.length && m.lastChild.getBoundingClientRect().top > innerHeight) break;
      }
      if (!pose && fini) m.replaceWith(h("p", { class: "vide" }, vide || "Cette liste est vide pour l'instant."));
      pied.replaceChildren(); occupe = false;
      if (!fini) { guetteur.unobserve(pied); guetteur.observe(pied); }  // si le bas est encore en vue, la suite arrive aussitôt
    } catch (x) {
      occupe = false; if (!pose) m.replaceChildren(); guetteur.unobserve(pied);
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
    onglets.replaceChildren(...l.map(x => bouton(x.nom, x === ici, () => montrer(x.id)))); onglets.hidden = l.length < 2;
    if (f) onglets.querySelector("[aria-pressed=true]")?.focus();
    if (ici.id === "visages") {
      place.replaceChildren(h("div", { class: "visages" }, attente(12)));
      return lu("galerie?genre=" + genre).then(r => { if (onglets.querySelector("[aria-pressed=true]")?.textContent === ici.nom) place.replaceChildren(h("div", { class: "visages" }, r.auteurs.map(figure))); }).catch(x => place.replaceChildren(h("p", { class: "vide" }, majuscule(x.message))));
    }
    /* après cette liste : les autres du même genre, puis les genres voisins */
    const c = carte.coins.find(x => x.id === coin), k = l.indexOf(ici), voisins = c ? carte.coins.filter(x => x !== c && x.famille === c.famille) : carte.coins;
    const suivantes = [...l.slice(k + 1), ...l.slice(0, k)].filter(x => x.id !== "visages"), plusLoin = voisins.map(x => ({ id: x.listes[0].id, nom: x.nom })), pris = new Set();
    remplir(place, [ici, ...suivantes, ...plusLoin].filter(x => !pris.has(x.id) && pris.add(x.id)).map(x => ({ nom: x.nom, lire: lireRayon(x.id) })), { carres: genre === "audio" });
  }
  peindre(); noter();
}

/* ---------- chez toi d'abord : ce que tu as commencé, puis ce qui vient d'arriver dans la bibliothèque ---------- */
const versBiblio = tri => { if (tri) localStorage.setItem("tomarr-tri-biblio", tri); for (const c of ["filtre", "genre", "coin", "plus"]) sessionStorage.removeItem("tomarr-biblio-" + c); oublierEcrans(); aller({ vue: "collection" }); };
function aReprendre() {
  const { p, e: fleches } = piste("lectures"), e = h("section", { class: "a-lire", hidden: true }, h("div", { class: "rangee-tete" }, h("h2", {}, "Reprendre"), fleches), p); let avant = "";
  e.maj = l => { const c = JSON.stringify(l); if (c === avant) return; avant = c; e.hidden = !l.length; derouler(p, l, lecture, null, 12); };
  return e;
}
function derniersAjouts() {
  const { p, e: fleches } = piste("grande"), onglets = h("div", { class: "onglets", role: "group", "aria-label": "Quelle catégorie ?" }), route = h("button", { type: "button", class: "etat-route", hidden: true, onclick: () => aller({ vue: "demandes" }) });
  const e = h("section", { class: "rangee derniers", hidden: true, "aria-label": "Derniers ajouts" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("button", { type: "button", onclick: () => versBiblio("recent"), title: "Ouvrir la bibliothèque" }, icone("collection"), "Derniers ajouts")), onglets, route, fleches), p);
  let l = [], g = localStorage.getItem("tomarr-derniers") || "", avant = "";
  function peindre() {
    const la = GENRES.filter(([id]) => l.some(x => x.genre === id)); if (!la.some(x => x[0] === g)) g = "";
    onglets.replaceChildren(...(la.length > 1 ? [["", "Tout"], ...la] : []).map(([id, nom]) => h("button", { type: "button", "aria-pressed": String(id === g), onclick: () => { g = id; localStorage.setItem("tomarr-derniers", g); p.scrollLeft = 0; peindre(); } }, nom)));
    p.classList.toggle("carres", g === "audio"); derouler(p, l.filter(x => !g || x.genre === g), nouveaute, h("button", { type: "button", class: "suite", onclick: () => versBiblio("recent") }, icone("collection"), "Toute la bibliothèque"));
  }
  e.maj = n => { const c = JSON.stringify(n); if (c === avant) return; avant = c; l = n; e.hidden = !l.length; peindre(); };
  e.route = n => { route.hidden = !n; route.replaceChildren(icone("disque"), `${n} en route`); };
  return e;
}
function maListe() {
  const { p, e: fleches } = piste(), e = h("section", { class: "rangee", hidden: true, "aria-label": "Ta liste de lecture" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("button", { type: "button", onclick: () => voirListe("liste"), title: "Tout voir" }, icone("signet"), "Ta liste de lecture")), fleches), p); let avant = "";
  e.maj = b => {
    const l = envies().filter(x => x.liste).sort((x, y) => y.liste - x.liste), c = JSON.stringify(l.map(x => [x.liste, x.oeuvre.id, x.serie, x.livre])); if (c === avant) return; avant = c; e.hidden = !l.length;
    derouler(p, l, x => { const { s, v } = placeDe(x, b); return s ? face(s) : v ? unLivre(v) : livre({ ...x.oeuvre, aime: !!x.aime, liste: true }); });
  };
  return e;
}

/* ---------- à lire maintenant, dans la bibliothèque : de grandes cartes qui disent pourquoi. La carte mène à la fiche, le bouton ouvre le livre, la croix l'écarte ---------- */
/* le résumé prend les lignes entières qui restent sous le titre, et finit par des points de suspension */
const lignes = new ResizeObserver(l => { for (const d of new Set(l.map(x => x.target.closest(".conseil-dit")))) {
  const s = d?.querySelector("small"); if (!s) continue; s.hidden = false;
  const n = Math.floor((parseFloat(getComputedStyle(d).maxHeight) - (s.offsetTop - d.offsetTop) + 1) / parseFloat(getComputedStyle(s).lineHeight)); s.style.setProperty("--n", n); s.hidden = n < 1;
} });
const idee = x => ({ genre: x.genre, serie: x.serie, titre: x.titre });  // ce que retient un « non »
function carteChezToi(x) {
  const nom = x.serie || x.titre, audio = x.genre === "audio", { s, v } = placeDe({ livre: x.serie ? null : x.id, serie: x.serie ? cleSerie(x.dessin, x.cle) : null }, biblio()), cible = s ? { s } : { x: v };
  const e = h("article", { class: "conseil", "data-g": x.genre }), fiche = () => s && x.tomes > 1 ? aller({ vue: "serie", dessin: x.dessin, nom: x.cle }) : aller({ vue: "livre", id: x.id });
  const vu = h("button", { type: "button", class: "conseil-quoi", onclick: fiche, "aria-label": `Voir la fiche de ${nom}` }, h("span", { class: "vignette" + (audio ? " carree" : "") }, image(x.image, nom, false, "petite", x.auteur)),
    h("span", { class: "conseil-dit" }, h("em", {}, x.raison), h("b", {}, nom), h("span", {}, x.tomes > 1 ? unites(x.tomes, x.titre) + (x.auteur ? `, ${x.auteur}` : "") : x.auteur), x.resume && h("small", {}, x.resume)));
  e.x = x;
  e.maj = () => refaire(e, vu, h("div", { class: "conseil-gestes" }, h("button", { type: "button", class: "bouton", "aria-label": `${audio ? "Écouter" : "Lire"} ${nom}`, onclick: () => lire(x.lire, x.genre) }, icone(audio ? "ecouter" : "lecture"), audio ? "Écouter" : "Lire"), cible.s || cible.x ? ronds(cible, () => e.maj()) : null,
    h("button", { type: "button", class: "rond", title: "Pas envie, ne plus me le proposer", "aria-label": `Ne plus me proposer ${nom}`, onclick: () => pasPourMoi(idee(x), e) }, icone("croix"))));
  e.maj(); lignes.observe(vu.lastChild); lignes.observe(vu.querySelector("b")); teinteDe(x.image).then(c => { if (c) { e.style.setProperty("--ct", c.t.toFixed(1)); e.style.setProperty("--ck", c.k.toFixed(3)); } });
  return e;
}
function chezToi() {
  const { p, e: fleches } = piste("grands-conseils"), onglets = h("div", { class: "onglets", role: "group", "aria-label": "Quelle catégorie ?" });
  const autres = h("button", { type: "button", class: "lien autres", onclick: async () => { autres.disabled = true; try { poser(await api("idees?autre=1")); p.scrollLeft = 0; } catch (x) { annoncer(majuscule(x.message), true); } autres.disabled = false; } }, icone("recharger"), "D'autres idées");
  const e = h("section", { class: "rangee choisis", hidden: true, "aria-label": "À lire maintenant" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("livre"), "À lire maintenant")), onglets, autres, fleches), p);
  let l = [], g = localStorage.getItem("tomarr-chezmoi") || "", avant = "";
  function peindre() {
    const la = GENRES.slice(1).filter(([id]) => l.some(x => x.genre === id)); if (!la.some(x => x[0] === g)) g = "";
    onglets.replaceChildren(...(la.length > 1 ? [["", "Tout"], ...la] : []).map(([id, nom]) => h("button", { type: "button", "aria-pressed": String(id === g), onclick: () => { g = id; try { localStorage.setItem("tomarr-chezmoi", g); } catch { /* navigation privée */ } p.scrollLeft = 0; peindre(); } }, nom)));
    derouler(p, l.filter(x => (!g || x.genre === g) && voulue(idee(x))), carteChezToi, null, 9);
  }
  const poser = r => { const c = JSON.stringify(r.idees); if (c === avant) return; avant = c; l = r.idees; e.hidden = !l.length; fixe(peindre); };
  e.maj = async () => poser(await api("idees"));
  return e;
}

/* ---------- choisi pour toi, chez les libraires : une rangée comme les autres, chaque couverture dit pourquoi ---------- */
function choisis() {
  const { p, e: fleches } = piste(), onglets = h("div", { class: "onglets", role: "group", "aria-label": "Quelle catégorie ?" });
  const e = h("section", { class: "rangee", hidden: true, "aria-label": "Choisi pour toi" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("etincelle"), "Choisi pour toi")), onglets, fleches), p);
  let g = localStorage.getItem("tomarr-choisis") || "", tour = 0, avant = "";
  const la = GENRES.slice(1).filter(x => x[0] !== "audio"); if (!la.some(x => x[0] === g)) g = "";
  e.maj = async () => {
    const n = ++tour, chemin = "pourtoi" + (g && "-" + g), vus = new Set();
    onglets.replaceChildren(...[["", "Tout"], ...la].map(([id, nom]) => h("button", { type: "button", "aria-pressed": String(id === g), onclick: () => { g = id; try { localStorage.setItem("tomarr-choisis", g); } catch { /* navigation privée */ } avant = ""; e.maj(); } }, nom)));
    let r; try { r = await lu("rayon/" + chemin); } catch { return; } if (n !== tour) return;
    const c = r.oeuvres.map(o => o.id).join(); if (c === avant) return; avant = c;
    const poser = q => q.oeuvres.filter(o => voulue(o) && !vus.has(o.id) && vus.add(o.id)).map(o => livre({ ...o }, null, true)), l = poser(r); let suite = r.suite;
    fixe(() => { p.scrollLeft = 0; p.replaceChildren(...(l.length ? l : [h("p", { class: "vide" }, "Lis, aime ou demande quelques titres : les conseils viendront d'eux-mêmes.")])); if (l.length || g) e.hidden = false; });
    sansFin(p, async k => { if (!suite) return null; const q = await api(`rayon/${chemin}?page=${k + 1}`); suite = q.suite; return poser(q); });
  };
  return e;
}

/* ---------- une rangée par catégorie : une liste ou un genre au choix, et le choix est retenu ---------- */
function rangee([genre, nom]) {
  const cle = "tomarr-rangee-" + genre, { p, e: fleches } = piste(genre === "audio" ? "carres" : ""), onglets = h("div", { class: "onglets", role: "group", "aria-label": "Que montrer ?" }), choix = h("span");
  let carte, { coin = "", liste = "" } = JSON.parse(localStorage.getItem(cle) || "{}"), tour = 0;
  const ouvrir = () => aller({ ...versGenre(genre), coin: coin || undefined, liste: liste || undefined });
  const e = h("section", { class: "rangee", "data-g": genre, "aria-label": nom }, h("div", { class: "rangee-tete" }, h("h2", {}, h("button", { type: "button", onclick: ouvrir, title: "Tout voir" }, icone(genre), nom)), onglets, choix, fleches), p);
  p.replaceChildren(...attente(10));
  const prendre = (c, l) => { coin = c; liste = l; try { localStorage.setItem(cle, JSON.stringify({ coin, liste })); } catch { /* navigation privée */ } peindre(); };
  async function peindre() {
    if (!carte.coins.some(c => c.id === coin)) coin = "";
    const l = (carte.coins.find(c => c.id === coin)?.listes || carte.listes).filter(x => x.id !== "visages"), ici = l.find(x => x.id === liste) || l[0], n = ++tour; if (!ici) return e.remove();
    choix.replaceChildren(choixGenre(carte.coins, coin, id => prendre(id, "")));
    onglets.replaceChildren(...l.map(x => h("button", { type: "button", "aria-pressed": String(x === ici), onclick: () => prendre(coin, x.id) }, x.nom)));
    if (p.firstChild?.className !== "fantome") p.replaceChildren(...attente(10)); p.scrollLeft = 0;
    try {
      const r = await lu("rayon/" + ici.id); if (n !== tour) return;
      const vus = new Set(), poser = q => q.oeuvres.filter(o => !o.complet && voulue(o) && !vus.has(o.id) && vus.add(o.id)).map(o => livre({ ...o }, null, true)), l = poser(r), bout = h("button", { type: "button", class: "suite", onclick: ouvrir }, icone("droite"), "Tout voir"); let suite = r.suite;
      p.suite?.(); if (l.length) sansFin(p, async k => { if (!suite) return null; const q = await api(`rayon/${ici.id}?page=${k + 1}`); suite = q.suite; return poser(q); }, bout);
      p.replaceChildren(...(l.length ? [...l, bout] : [h("p", { class: "vide" }, r.oeuvres.length ? "Tu as déjà tout ce qui est ici." : "Cette liste est vide pour l'instant.")]));
    } catch (x) { if (n === tour) p.replaceChildren(h("div", { class: "vide" }, h("p", {}, majuscule(x.message)), h("button", { type: "button", class: "bouton doux", onclick: peindre }, "Réessayer"))); }
  }
  /* une rangée ne se remplit qu'en approchant de l'écran */
  const guetteur = new IntersectionObserver(async v => {
    if (!v.some(x => x.isIntersecting)) return; guetteur.disconnect();
    try { carte = await lu("parcourir?genre=" + genre); peindre(); } catch (x) { p.replaceChildren(h("p", { class: "vide" }, majuscule(x.message))); }
  }, { rootMargin: "350px 0px" }); guetteur.observe(e);
  return e;
}

/* ---------- les séries à compléter : oui les demande, non les laisse ainsi pour de bon ---------- */
function aCompleter() {
  const { p, e: fleches } = piste(), n = h("span", { class: "nombre" }), e = h("section", { class: "rangee a-completer", hidden: true, "aria-label": "Il te manque" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("button", { type: "button", onclick: () => { sessionStorage.setItem("tomarr-biblio-filtre", "manque"); oublierEcrans(); aller({ vue: "collection" }); }, title: "Tout voir" }, icone("collection"), "Il te manque")), n, fleches), p);
  let total = 0; const compter = l => { total = l; n.textContent = l; e.hidden = !l; };
  function carte(s) {
    const c = h("div", { class: "livre a-prendre", "data-g": s.genre }), partir = () => { c.remove(); compter(total - 1); };
    const oui = h("button", { type: "button", class: "bouton doux", onclick: async () => {
      oui.disabled = true;
      try { await api("demandes", "POST", { oeuvre: s.oeuvre, choix: "tout", numeros: [], suivre: !!s.demande?.suivre, priorite: s.demande?.priorite ?? 1, suivre_auteurs: [] }); partir(); lireCollection(true).catch(() => {}); annoncer(`${s.nom} : ${tirages(s.manque)} demandé${s.manque.length > 1 ? "s" : ""}`); S.vues.accueil.rafraichir(); } catch (x) { annoncer(majuscule(x.message), true); oui.disabled = false; }
    } }, "Demander");
    const non = h("button", { type: "button", class: "rond", title: "Laisser cette série ainsi", "aria-label": `Laisser ${s.nom} ainsi`, onclick: async () => {
      const suivante = c.nextSibling; partir();
      try { await ecarter("serie", s.genre, s.nom); lireCollection(true).catch(() => {}); annoncer(`${s.nom} reste comme elle est`, false, ["Annuler", async () => { await ecarter("serie", s.genre, s.nom, false); lireCollection(true).catch(() => {}); p.insertBefore(c, suivante?.isConnected ? suivante : null); compter(total + 1); }]); } catch (x) { annoncer(majuscule(x.message), true); }
    } }, icone("croix"));
    c.append(h("button", { type: "button", class: "ouvrir", onclick: () => ouvrirSerie(s) }, h("span", { class: "dos" }, image(s.image, s.nom, false, "petite", s.auteur), h("span", { class: "obi partie" }, s.manque.length > 1 ? `Manque ${s.manque.length} tomes` : `Manque ${tirages(s.manque)}`)), h("span", { class: "nom" }, s.nom), h("span", { class: "qui" }, tirages(s.manque))), h("div", { class: "choisir" }, oui, non));
    return c;
  }
  e.maj = c => { const l = c.series.filter(s => s.manque?.length && s.oeuvre && !s.demande?.attend).sort((a, b) => a.manque.length - b.manque.length); derouler(p, l, carte); compter(l.length); };
  return e;
}
/* ---------- ce qui sort bientôt et qui te regarde ---------- */
function bientot() {
  let avant = ""; const l = h("ul", { class: "dates" }), e = h("section", { class: "rangee", hidden: true, "aria-label": "Bientôt" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("button", { type: "button", onclick: () => aller({ vue: "calendrier" }), title: "Ouvrir le calendrier" }, icone("calendrier"), "Bientôt")), h("button", { type: "button", class: "lien", onclick: () => aller({ vue: "calendrier" }) }, "Tout le calendrier")), l);
  e.maj = r => {
    const auj = jourDe(new Date()), s = r.sorties.filter(x => x.date >= auj && x.sorte !== "autre" && !x.eu), mieux = [...s.filter(x => x.sorte === "serie"), ...s.filter(x => x.sorte === "auteur"), ...s.filter(x => x.sorte === "gout")].slice(0, 8).sort((a, b) => a.date < b.date ? -1 : 1); e.hidden = !mieux.length;
    const c = auj + JSON.stringify(mieux); if (c === avant) return; avant = c;  // les mêmes dates : on ne recharge pas leurs images
    l.replaceChildren(...mieux.map(x => { const d = new Date(x.date + "T12:00:00"); return h("li", { "data-g": x.oeuvre.genre }, h("button", { type: "button", onclick: () => ouvrirSortie(x) }, h("time", { dateTime: x.date }, h("b", {}, String(d.getDate())), d.toLocaleDateString("fr-FR", { month: "short" })), h("span", { class: "vignette" }, image([x.image, x.oeuvre.image], x.titre, false, "timbre")), h("span", {}, h("b", {}, nomSortie(x)), h("small", {}, dansCombien(x.date) ? majuscule(dansCombien(x.date)) : x.mot)))); }));
  };
  return e;
}

/* ---------- le seuil : qui tu es, le moment de la journée, et ce qui a changé depuis la dernière fois ---------- */
function seuil() {
  const H = new Date().getHours(), bonjour = H < 5 ? "Bonne nuit" : H < 18 ? "Bonjour" : "Bonsoir", nom = /^admin$/i.test(moi().nom || "") ? "" : moi().nom;
  const dit = h("p", { class: "seuil-dit" }), e = h("header", { class: "seuil" }, h("div", {}, h("h1", {}, bonjour, nom && h("span", {}, ` ${nom}`)), dit), h("time", { dateTime: new Date().toISOString().slice(0, 10) }, h("b", {}, String(new Date().getDate())), h("span", {}, new Date().toLocaleDateString("fr-FR", { weekday: "long" }), h("br"), new Date().toLocaleDateString("fr-FR", { month: "long" }))));
  const lien = (t, f) => h("button", { type: "button", class: "lien", onclick: f }, t);
  /* une phrase, faite seulement de ce qui est vrai ce matin-là */
  e.dire = ({ nouveaux: n = 0, depuis, decider = 0, route = 0, arrives = 0, reprendre = [] }) => {
    const l = [];
    if (arrives) l.push([lien(arrives > 1 ? `${arrives} de tes demandes sont arrivées` : "Une de tes demandes est arrivée", () => aller({ vue: "demandes" }))]);
    if (n) l.push([lien(n > 1 ? `${n} nouveaux livres` : "Un nouveau livre", () => versBiblio("recent")), `${n > 1 ? " sont arrivés" : " est arrivé"} ${depuis === "visite" ? "depuis ta dernière visite" : "cette semaine"}`]);
    if (decider) l.push([lien(decider > 1 ? `${decider} choix t'attendent` : "Un choix t'attend", () => aller({ vue: "demandes" }))]);
    if (route) l.push([lien(route > 1 ? `${route} téléchargements` : "Un téléchargement", () => aller({ vue: "demandes" })), " en route"]);
    const x = reprendre[0];
    dit.replaceChildren(...(l.length ? l.slice(0, 3).flatMap((m, k) => [...(k ? [k === Math.min(3, l.length) - 1 ? " et " : ", "] : []), ...m.map((y, z) => k && z === 0 && y.textContent ? (y.textContent = y.textContent[0].toLowerCase() + y.textContent.slice(1), y) : y)]).concat(".") : [x ? `Tout est calme. ${x.serie || x.titre} t'attend.` : "Tout est calme. Une envie de lecture ?"]));
  };
  return e;
}

/* ---------- l'accueil : lire, trancher, puis découvrir rangée par rangée ---------- */
function vueAccueil() {
  S.genre = "tout";
  const reprendre = aReprendre(), chezMoi = chezToi(), conseils = choisis(), derniers = derniersAjouts(), liste = maListe(), bloc = tableau(), entree = seuil(), decider = h("div", { class: "a-decider", hidden: true }), appel = h("div", {}), manque = aCompleter(), dates = bientot(), rang = S.etat.ordre || [], rangees = GENRES.slice(1).sort((a, b) => rang.indexOf(a[0]) - rang.indexOf(b[0])).map(rangee);
  const relie = S.etat.indexeurs && S.etat.qbit;
  if (!relie && admin()) appel.append(h("div", { class: "appel" }, h("p", {}, "Pour télécharger, relie Tomarr à " + (!S.etat.indexeurs && !S.etat.qbit ? "tes sources et à qBittorrent." : !S.etat.indexeurs ? "tes sources." : "qBittorrent.")), h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "premiers-pas" }) }, "Terminer l'installation")));
  cadre("accueil", h("div", { class: "page" }, entree, appel, reprendre, chezMoi, derniers, decider, liste, dates, modere() && manque, conseils, ...rangees)); couleur(null);
  S.ecran.maj = async neuf => {
    const chez = Promise.all([lireCollection(neuf), lireLectures().catch(() => null)]).then(([c]) => c); chez.then(c => fixe(() => { manque.maj(c); liste.maj(c); })).catch(() => {});
    chez.catch(() => null).then(() => chezMoi.maj()).catch(() => {}); lireCalendrier().then(r => fixe(() => dates.maj(r))).catch(() => {}); conseils.maj().catch(() => {});
    const [r, d] = await Promise.all([api("alire").catch(() => ({ reprendre: [], neufs: [] })), modere() ? lireTout() : api("souhaits")]);
    fixe(() => reprendre.maj(r.reprendre)); chez.catch(() => null).then(() => fixe(() => derniers.maj(r.neufs)));
    if (!modere()) {  // un ami voit où en sont les siennes
      const l = d.miens.filter(s => ["attente", "cherche", "route"].includes(s.ou) || s.neuf), b = bloc("miennes", "Tes demandes", l.slice(0, 3).map(s => ["m" + s.id, s, mienne]), { signe: "demandes", total: l.length, outil: h("button", { type: "button", class: "lien", onclick: () => aller({ vue: "demandes" }) }, "Tout voir") });
      fixe(() => { decider.hidden = !l.length; if (b.parentNode !== decider) decider.replaceChildren(b); });
      return entree.dire({ ...r, arrives: d.miens.filter(s => s.neuf && s.ou === "arrive").length });
    }
    S.ecran.montrer = x => fixe(() => trancher(x, r)); S.ecran.montrer(d);
  };
  const trancher = (d, r) => {
    const { decider: l, route } = repartir(d);
    derniers.route(route.length); decider.hidden = !l.length; entree.dire({ ...r, decider: l.length, route: route.length });
    const b = bloc("decider", "À toi de décider", l.slice(0, 2), { signe: "bulle", total: l.length, outil: h("span", { class: "outils" }) });
    b.querySelector(".outils").replaceChildren(...[toutRefuser(l), l.length > 2 && h("button", { type: "button", class: "lien", onclick: () => aller({ vue: "demandes" }) }, `Voir les ${l.length}`)].filter(Boolean));
    if (b.parentNode !== decider) decider.replaceChildren(b);
  };
  S.ecran.revenir = () => S.ecran?.maj?.().catch(() => {});
  S.ecran.maj().catch(x => { appel.append(h("p", { class: "dit ko" }, majuscule(x.message))); }); suivre();
}
vueAccueil.rafraichir = neuf => S.ecran?.maj?.(neuf === true).catch(() => {});

/* ---------- découvrir : une catégorie à la fois, la dernière que tu as regardée ---------- */
const vueDecouvrir = () => { const g = localStorage.getItem("tomarr-decouvrir"), k = GENRES.some(x => x[0] === g && g !== "tout") ? g : S.etat.ordre?.[0] || "livre"; history.replaceState({ ...history.state, vue: "categorie", genre: k }, "", "#/" + k); vueCategorie({ genre: k }); };
function vueCategorie(e) {
  const g = GENRES.find(x => x[0] === e.genre && x[0] !== "tout"); if (!g) return vueAccueil({});
  S.genre = g[0]; try { localStorage.setItem("tomarr-decouvrir", g[0]); } catch { /* navigation privée */ }
  const portes = h("div", { class: "sortes grandes", role: "group", "aria-label": "Catégorie" }, GENRES.slice(1).map(([id, nom]) => h("button", { type: "button", "data-g": id, "data-id": id, "aria-pressed": String(id === g[0]), onclick: () => id !== g[0] && aller({ vue: "categorie", genre: id }) }, icone(id), nom)));
  const colonne = h("nav", { class: "allees", "aria-label": "Genres" }), choix = h("div", { class: "choix" }), onglets = h("div", { class: "onglets", role: "group", "aria-label": "Que montrer ?" }), place = h("div", {}, mur(attente(), g[0] === "audio"));
  cadre("categorie", h("div", { class: "enseigne" }, h("div", { class: "titre" }, h("h1", {}, "Découvrir"), cacher()), portes), h("div", { class: "page rayonnages" }, colonne, h("div", { class: "contenu-rayon" }, choix, onglets, place))); couleur(g[0]);
  portes.querySelector("[aria-pressed=true]").scrollIntoView({ block: "nearest", inline: "center" });
  feuilleter(e, { onglets, colonne, choix, place, genre: g[0] });
}

/* ---------- un auteur ---------- */
async function vueAuteur(e) {
  const actions = h("div", { class: "pied" }), tete = visage(e.image, e.nom), place = h("div");
  cadre("auteur", h("div", { class: "page" }, retour(), h("div", { class: "titre auteur-tete" }, tete, h("div", {}, h("h1", {}, e.nom), actions)), place)); couleur({ livre: "livre", audio: "audio" }[e.famille]);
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
Object.assign(S.vues, { accueil: vueAccueil, decouvrir: vueDecouvrir, categorie: vueCategorie, auteur: vueAuteur });
