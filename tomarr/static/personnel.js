import { LANGUE, changerLangue } from "./langue.js";
import { S, GENRES, MENU, auMenu, FONDS, PARLEES, parlee, h, api, annoncer, majuscule, icone, admin, allure, teinte, masquer, refaireMenu, oublierEcrans, pluriel, fenetre } from "./outils.js";
import { champ, formulaire, segments, bascule, porteVers, groupe } from "./compte.js";
import { rangement, aRanger, bouton } from "./organiser.js";
import { oublierRayons } from "./decouvrir.js";
import { oublierBiblio, lireCollection } from "./biblio.js";
import { oublierCalendrier } from "./calendrier.js";
import { suivre } from "./telechargements.js";
import { deChezToi, ecarter } from "./cartes.js";
import { direSesGouts } from "./quelire.js";

/* ---------- ce que chacun règle pour soi : l'allure de Tomarr, son accueil, ses goûts, sa façon de lire. Tout se voit aussitôt et s'enregistre derrière ---------- */
const dit = x => annoncer(majuscule(x.message), true);
async function poser(k) {
  const avant = S.etat.ecran; S.etat.ecran = { ...avant, ...k }; allure(); oublierEcrans(); if (k.menu || k.ordre || k.liens) { refaireMenu(); suivre(false); }
  try { const r = await api("moi", "PATCH", { ecran: k }); if (r.ecran) S.etat.ecran = r.ecran; return true; } catch (x) { S.etat.ecran = avant; allure(); refaireMenu(); dit(x); return false; }
}
const choix = (nom, options, valeur, f) => h("select", { class: "champ mince", "aria-label": nom, onchange: e => f(e.target.value) }, options.map(([v, n]) => h("option", { value: v, selected: v === valeur }, n)));
const rang = (nom, c, detail) => h("div", { class: "bascule haute" }, h("span", {}, nom, detail && h("small", {}, detail)), c);
/* des cases à toucher : allumée, on garde ; éteinte, on cache */
const cases = (nom, l, cache, f) => { const e = h("div", { class: "sortes", role: "group", "aria-label": nom }, l.map(([id, n, signe, g]) => h("button", { type: "button", "data-id": id, "data-g": g, "aria-pressed": String(!cache.includes(id)), onclick: v => f(id, v.currentTarget) }, icone(signe), n))); return e; };

/* ---------- apparence ---------- */
const TEINTES = [["sombre", "Sombre"], ["noir", "Noir"], ["clair", "Clair"], ["auto", "Comme l'appareil"]], NOMS_FONDS = { rouge: "Rouge", orange: "Orange", or: "Or", vert: "Vert", turquoise: "Turquoise", bleu: "Bleu", violet: "Violet", rose: "Rose" };
export function pageAllure(zone, u) {
  const e = u.ecran, vitrine = h("div", { class: "mur vitrine", inert: true });
  const teintes = h("div", { class: "teintes", role: "radiogroup", "aria-label": "Teinte" }, TEINTES.map(([v, n]) => h("label", {}, h("input", { type: "radio", name: "teinte", checked: v === u.theme, onchange: () => { u.theme = v; teinte(v); api("moi", "PATCH", { theme: v }).catch(dit); } }), h("span", { class: "mini " + v, "aria-hidden": "true" }, h("i"), h("i"), h("i"), h("i")), h("b", {}, n))));
  const couleurs = h("div", { class: "couleurs", role: "radiogroup", "aria-label": "Couleur" }, [["", "Aucune"], ...Object.entries(NOMS_FONDS)].map(([v, n]) => h("label", { title: n }, h("input", { type: "radio", name: "fond", "aria-label": n, checked: v === e.fond, onchange: () => { e.fond = v; poser({ fond: v }); } }), h("span", { style: v ? `background:oklch(.6 .15 ${FONDS[v]})` : "" }, !v && icone("croix")))));
  zone.append(teintes, h("div", { class: "bloc-reglages" }, rang("Couleur", couleurs)),
    groupe("Couvertures", h("div", { class: "cadre-vitrine" }, vitrine), rang("Taille des couvertures", segments("Taille des couvertures", [["petite", "Petites"], ["normale", "Normales"], ["grande", "Grandes"]], e.taille, v => { e.taille = v; poser({ taille: v }); })),
      rang("Sous les couvertures", segments("Sous les couvertures", [["tout", "Tout"], ["titre", "Titre"], ["rien", "Rien"]], e.sous, v => { e.sous = v; poser({ sous: v }); }))),
    groupe(null, rang("Langue de Tomarr", h("span", { translate: "no" }, segments("Langue", [["fr", "Français"], ["en", "English"]], LANGUE, async v => { try { await api("moi", "PATCH", { langue: v }); changerLangue(v); } catch (x) { dit(x); } })))));
  /* de vrais livres d'ici, pour voir ce que l'on choisit */
  lireCollection().then(b => {
    const l = [...b.series.filter(s => s.livres.length).map(s => ({ ...s.livres[0], serie: s.nom, n: s.recent })), ...b.seuls.map(x => ({ ...x, n: x.id }))].filter(x => x.image && x.genre !== "audio").sort((a, c) => c.n - a.n).slice(0, 16);
    if (!l.length) return vitrine.parentNode.remove(); vitrine.replaceChildren(...l.map(x => deChezToi({ ...x, tomes: 1, lire: x.id })));
  }).catch(() => vitrine.parentNode.remove());
}

/* ---------- accueil et menu ---------- */
export function pageAccueil(zone, u) {
  const e = u.ecran, x = rangement(() => zone.querySelector(".sections-accueil").scrollIntoView({ behavior: "smooth" })); let envoi = Promise.resolve();
  const garder = k => envoi = envoi.then(async () => { const ok = await poser(k); montrer(); return ok; });  // les gestes partent dans l'ordre où ils sont faits
  const menu = aRanger(l => garder({ ordre: l.map(y => y.id), menu: l.filter(y => !y.vu).map(y => y.id) }), y => y.lien && (!y.tous || admin()) ? [bouton("corriger", `Modifier ${y.nom}`, () => lien(y, garder))] : []);
  const montrer = () => menu.poser(auMenu().map(y => ({ ...y, icone: y.signe, fixe: y.id === "accueil" })));
  zone.append(groupe(null, rang("Tomarr s'ouvre sur", choix("Tomarr s'ouvre sur", MENU.map(([id, n]) => [id, n]), e.depart, v => { e.depart = v; poser({ depart: v }); })), bascule("GitHub et Ko-fi, en bas de l'accueil", null, u.soutien, async v => { await api("moi", "PATCH", { soutien: v }); S.etat.soutien = u.soutien = v; oublierEcrans(); })),
    h("div", { class: "sous avec" }, h("h2", { class: "sous" }, "Le menu"), h("button", { type: "button", class: "lien", onclick: () => lien(null, garder) }, "Ajouter un lien")), h("div", { class: "bloc-reglages ranger-ici" }, menu.liste),
    h("div", { class: "sous avec sections-accueil" }, h("h2", { class: "sous" }, "Les sections de l'accueil"), h("button", { type: "button", class: "lien", onclick: () => x.garder(null) }, "Remettre comme au début")), h("div", { class: "bloc-reglages ranger-ici" }, x.liste), x.ajout);
  montrer(); x.lire().catch(dit);
}
/* un lien à soi dans le menu ; l'admin peut le montrer à tous */
const SIGNES = ["planete", "ecran", "manette", "note", "bulle", "foule", "livre", "coeur", "etoile", "cadeau"];
function lien(l, garder) {
  const [nom, ln] = champ("Nom", l?.nom, { maxlength: "24", required: true, placeholder: "Films et séries" }), [url, lu] = champ("Adresse", l?.url, { inputmode: "url", required: true, large: true, placeholder: "https://…" }), pris = () => (S.etat.ecran.liens || []);
  let signe = l?.signe || SIGNES[0]; const tous = h("input", { type: "checkbox", role: "switch", class: "inter", checked: !!l?.tous });
  const signes = h("div", { class: "signes large", role: "radiogroup", "aria-label": "Icône" }, SIGNES.map(s => h("label", {}, h("input", { type: "radio", name: "signe", "aria-label": s, checked: s === signe, onchange: () => { signe = s; } }), icone(s))));
  const d = formulaire(l ? "Modifier ce lien" : "Ajouter un lien", null, [ln, lu, signes, admin() && h("label", { class: "bascule large" }, h("span", {}, "Dans le menu de tout le monde"), tous)], async () => {
    const n = { id: l?.id, nom: nom.value, url: url.value, signe, tous: tous.checked }, r = await api("moi", "PATCH", { ecran: { liens: l ? pris().map(y => y.id === l.id ? n : y) : [...pris(), n] } });
    S.etat.ecran = r.ecran; refaireMenu(); suivre(false); garder({}); return l ? "Enregistré" : `${nom.value.trim()} est au menu`;
  }, l ? "Enregistrer" : "Ajouter");
  if (l) d.querySelector("footer").append(h("button", { type: "button", class: "lien ko", onclick: () => { d.close(); garder({ liens: pris().filter(y => y.id !== l.id) }); } }, "Retirer"));
}

/* ---------- mes goûts ---------- */
const toutOublier = () => { oublierRayons(); oublierEcrans(); oublierBiblio(); oublierCalendrier(true); };
export function pageGouts(zone, u, relire) {
  const e = u.ecran, genres = cases("Ce que je lis", GENRES.slice(1).map(([id, n]) => [id, n, id, id]), e.sans, async (id, b) => {
    const la = e.sans.includes(id), sans = la ? e.sans.filter(y => y !== id) : [...e.sans, id]; if (sans.length === GENRES.length - 1) return annoncer("Garde au moins une catégorie", true);
    e.sans = sans; b.setAttribute("aria-pressed", String(la)); if (await poser({ sans })) toutOublier();
  });
  zone.append(groupe(null, rang("Ce que je lis", genres, "Le reste n'est plus proposé. La bibliothèque le garde."),
      porteVers("coeur", "Dire ce que j'aime", "Pour des conseils plus justes", direSesGouts), porteVers("oeil", "Ce que j'ai écarté", u.ecartes.length ? pluriel(u.ecartes.length, "titre") : "Rien pour l'instant", () => revoir(u.ecartes, relire))),
    groupe("Recherche", rang("Langue de recherche", choix("Langue de recherche", [["", `Comme le serveur : ${parlee(u.maison)}`], ...PARLEES], u.livres, async v => { try { await api("moi", "PATCH", { livres: v }); u.livres = v; await S.relireEtat(); oublierEcrans(); } catch (x) { dit(x); } }), "Les éditions que Tomarr cherche pour toi. Rien n'est traduit."),
      bascule("Cacher ce que j'ai", "Dans Découvrir seulement.", u.masquer, async v => { await api("moi", "PATCH", { masquer: v }); u.masquer = v; masquer(v); }),
      admin() && bascule("Contenu pour adultes", null, u.adulte, async v => { await api("moi", "PATCH", { adulte: v }); u.adulte = v; toutOublier(); })));
}
function revoir(l, fini) {  /* changer d'avis sur un titre écarté */
  const d = fenetre("Ce que j'ai écarté");
  d.append(h("header", {}, h("h2", {}, "Ce que j'ai écarté")), !l.length && h("p", { class: "corps dit" }, "Les titres que tu refuses se retrouvent ici."), h("ul", { class: "corps sites", hidden: !l.length }, l.map(x => { const [sorte, famille] = x.cle.split("|"), e = h("li", { class: "site" }, h("div", {}, h("h3", { translate: "no" }, x.nom), h("p", { class: "dit" }, sorte === "serie" ? "Série laissée incomplète" : "N'est plus proposé")), h("button", { type: "button", class: "bouton doux", onclick: async () => { try { await ecarter(sorte, famille === "dessin" ? "manga" : famille, x.nom, false); e.remove(); toutOublier(); fini(); } catch (y) { dit(y); } } }, "Remettre")); return e; })), h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
  d.showModal();
}

/* ---------- ma façon de lire : ce qui vaut pour tout livre que l'on n'a pas réglé en le lisant ---------- */
export const TEXTE = { taille: 100, police: "livre", inter: "normal", fond: "auto", mode: "pages" }, POLICES = { livre: "", serif: "Georgia, 'Iowan Old Style', 'Times New Roman', serif", sans: "Bricolage, system-ui, sans-serif" }, PAPIERS = { nuit: ["#141414", "#c8c6c2"], papier: ["#fbfaf7", "#1d1c1a"], sepia: ["#f2e6cf", "#3a2d1e"] }, INTER = { serre: 1.4, normal: 1.6, aere: 1.85 };
export const papierDe = fond => { const t = document.documentElement.dataset.theme; return fond !== "auto" ? fond : t === "clair" || t === "auto" && matchMedia("(prefers-color-scheme:light)").matches ? "papier" : "nuit"; };
/* « page à page, vers la gauche, page entière » : ce qui convient à chaque catégorie quand personne n'a rien choisi */
export function faconDe(texte, genre) { const [mode, sens, cadrage] = (texte || "").split(","); return { mode: mode || (genre === "webtoon" ? "defile" : "auto"), sens: sens || (genre === "manga" ? "dg" : "gd"), cadrage: cadrage || "entiere" }; }
const extrait = "Longtemps, je me suis couché de bonne heure. Parfois, à peine ma bougie éteinte, mes yeux se fermaient si vite que je n'avais pas le temps de me dire : « Je m'endors. »";
export function pageLecture(zone, u) {
  const g = { ...TEXTE, ...u.texte }, page = h("p", { class: "page-essai", translate: "no", lang: "fr" }, extrait), pct = h("b", {}, `${g.taille} %`); let k = "manga";
  const peindre = () => { const [fond, encre] = PAPIERS[papierDe(g.fond)]; page.style.cssText = `background:${fond};color:${encre};font-size:${(19 * g.taille / 100).toFixed(1)}px;line-height:${INTER[g.inter]};font-family:${POLICES[g.police] || POLICES.serif}`; };
  const garder = (cle, v) => { g[cle] = v; peindre(); api("moi", "PATCH", { texte: g }).catch(dit); }, seg = (nom, cle, l) => rang(nom, segments(nom, l, g[cle], v => garder(cle, v)));
  const plus = v => () => { garder("taille", Math.max(70, Math.min(220, g.taille + v))); pct.textContent = `${g.taille} %`; };
  const dessins = h("div", { class: "bloc-reglages" });
  function planches() {
    const f = faconDe(u.lecteurs["toujours " + k], k), poserF = (cle, v) => { f[cle] = v; const t = [f.mode, f.sens, f.cadrage].join(","); u.lecteurs["toujours " + k] = t; api("moi", "PATCH", { lecteurs: { ["toujours " + k]: t } }).catch(dit); if (cle === "mode") planches(); };
    dessins.replaceChildren(rang("Pour les", segments("Pour les", [["manga", "Mangas"], ["bd", "BD"], ["comic", "Comics"], ["webtoon", "Webtoons"]], k, v => { k = v; planches(); })),
      rang("Pages", segments("Pages", [["auto", "Auto"], ["une", "Une"], ["deux", "Deux"], ["defile", "Défiler"]], f.mode, v => poserF("mode", v))),
      ...(f.mode !== "defile" ? [rang("Sens de lecture", segments("Sens de lecture", [["gd", "Vers la droite"], ["dg", "Vers la gauche"]], f.sens, v => poserF("sens", v)))] : []),
      rang("Cadrage", segments("Cadrage", [["entiere", f.mode === "defile" ? "Confortable" : "Page entière"], ["largeur", "Toute la largeur"]], f.cadrage, v => poserF("cadrage", v))));
  }
  zone.append(h("section", { class: "groupe-reglages" }, h("h2", {}, "Les livres"), h("div", { class: "deux-colonnes essai-lecture" }, h("div", { class: "bloc-reglages" }, rang("Taille du texte", h("div", { class: "pas" }, h("button", { type: "button", class: "bouton doux", "aria-label": "Plus petit", onclick: plus(-10) }, "A"), pct, h("button", { type: "button", class: "bouton doux grand", "aria-label": "Plus grand", onclick: plus(10) }, "A"))),
    seg("Fond", "fond", [["auto", "Auto"], ["papier", "Papier"], ["sepia", "Sépia"], ["nuit", "Nuit"]]), seg("Police", "police", [["livre", "Du livre"], ["serif", "Classique"], ["sans", "Moderne"]]), seg("Lignes", "inter", [["serre", "Serrées"], ["normal", "Normales"], ["aere", "Aérées"]]), seg("Lecture", "mode", [["pages", "Par pages"], ["defile", "En défilant"]])), page)),
    h("section", { class: "groupe-reglages" }, h("h2", {}, "Les images"), dessins));
  peindre(); planches();
}
