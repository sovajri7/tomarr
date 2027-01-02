import { S, GENRES, NOMS, h, api, fil, annoncer, majuscule, cadre, couleur, icone, logo, aller, pluriel, taille, admin, moi, pastille, image, PARLEES, parlee, laLangue, sansAccent, LANGUES } from "./outils.js";
import { tr, LOC } from "./langue.js";
import { sources, reglerFlare } from "./sources.js";
import { champ, dire, formulaire, segments, bascule, porteVers, groupe, enDeux, choixLangues, pageMoi, pagePersonnes } from "./compte.js";
import { pageAllure, pageAccueil, pageContenu, pageLecture } from "./personnel.js";
import { reglerCourriel, pageLiseuses } from "./liseuses.js";
import { pageJournal } from "./carnet.js";

/* chaque choix s'enregistre dès qu'on y touche */
async function garder(r, cle, valeur) {
  try { Object.assign(r, await api("reglages", "PUT", { [cle]: valeur })); return true; } catch (x) { annoncer(majuscule(x.message), true); return false; }
}
const ligne = (nom, detail, c, marque) => Object.assign(h("div", { class: "reglage" + (marque ? " propre" : "") }, h("span", {}, nom, detail && h("small", {}, detail)), h("div", { class: "reglage-choix" }, marque && h("button", { type: "button", class: "lien", onclick: marque }, "Comme pour tout"), c)), { nom });
const choix = (nom, options, valeur, f) => { const s = h("select", { class: "champ", "aria-label": nom, onchange: () => f(s.value) }, options.map(([v, n]) => h("option", { value: String(v), selected: String(v) === String(valeur) }, n))); return s; };
const avec = (l, v, dire_) => l.some(x => x[0] === v) ? l : [...l, [v, dire_(v)]].sort((a, b) => a[0] - b[0]);

/* ---------- ce que Tomarr prend ---------- */
export const DEPARTS = [["equilibre", "Équilibré", "Le bon compromis"], ["beau", "Belle qualité", "Les scans les plus fins"], ["leger", "Léger", "De petits fichiers"], ["main", "Je choisis", "Rien ne part sans ton accord"]];
const TAILLES = [[0, "Pas de limite"], [50, "50 Mo"], [100, "100 Mo"], [200, "200 Mo"], [500, "500 Mo"], [1000, "1 Go"], [2000, "2 Go"]], MINIS = [[0, "Pas de minimum"], [1, "1 Mo"], [5, "5 Mo"], [10, "10 Mo"], [30, "30 Mo"], [60, "60 Mo"]];
const EFFETS = [["exiger", "Obligatoire"], ["preferer", "Préféré"], ["eviter", "À éviter"], ["refuser", "Interdit"]], FORMATS = { dessin: ["cbz", "cbr", "epub", "pdf"], livre: ["epub", "azw3", "mobi", "pdf"], audio: ["m4b", "mp3"] };
const groupeDe = g => g === "audio" ? "audio" : g === "livre" ? "livre" : "dessin";
function pagePrendre(zone, r) {
  let g = sessionStorage.getItem("tomarr-regle") || ""; const departs = h("div", { class: "departs", role: "radiogroup", "aria-label": "Départs tout prêts" }), portes = h("div", { class: "sortes", role: "group", "aria-label": "Règle pour" }), regles = h("div", { class: "bloc-reglages" }), motsZone = h("div", { class: "bloc-reglages" }), essai = simulateur();
  const plus = h("div", { class: "bloc-reglages" }), repli = h("details", { class: "repli", open: sessionStorage.getItem("tomarr-plus-regles") === "1", ontoggle: () => sessionStorage.setItem("tomarr-plus-regles", repli.open ? "1" : "") }, h("summary", {}, "Plus de règles"), plus, motsZone);
  zone.append(departs, portes, h("div", { class: "deux-colonnes" }, h("div", {}, regles, repli), essai.noeud));
  const poser = async v => { const ok = await garder(r, "choix", g ? { par: { [g]: v } } : v); peindre(); if (ok) essai.relancer(); return ok; };
  /* l'ordre des formats : le premier gagne, celui qui est barré n'est jamais pris */
  function ordre(pris, tous, f) {
    return h("span", { class: "ordre" }, [...pris, ...tous.filter(x => !pris.includes(x))].map(x => {
      const i = pris.indexOf(x), oui = i >= 0, F = x.toUpperCase();
      return h("span", { class: "format" + (oui ? "" : " non") }, h("button", { type: "button", title: !oui ? `Accepter ${F}` : i ? `Faire passer ${F} avant ${pris[i - 1].toUpperCase()}` : `${F} est préféré`, onclick: () => { if (!oui) return f([...pris, x]); if (!i) return; const n = [...pris];[n[i - 1], n[i]] = [n[i], n[i - 1]]; f(n); } }, F), oui && pris.length > 1 && h("button", { type: "button", class: "oter", title: `Refuser ${F}`, "aria-label": `Refuser ${F}`, onclick: () => f(pris.filter(y => y !== x)) }, icone("croix")));
    }));
  }
  function peindre() {
    const c = r.choix, x = c.par[g] || {}, v = k => x[k] ?? c[k], rendre = k => g && x[k] !== undefined ? () => poser({ [k]: null }) : null;
    departs.replaceChildren(...DEPARTS.map(([id, n, d]) => h("button", { type: "button", role: "radio", "aria-checked": String(r.depart === id), onclick: async () => { try { Object.assign(r, await api("depart", "POST", { nom: id })); annoncer(`${n} : c'est réglé`); peindre(); essai.relancer(); } catch (y) { annoncer(majuscule(y.message), true); } } }, h("b", {}, n), h("span", {}, d))));
    portes.replaceChildren(...[["", "Pour tout"], ...GENRES.slice(1)].map(([id, n]) => h("button", { type: "button", "data-g": id, "data-id": id, "aria-pressed": String(id === g), onclick: () => { g = id; sessionStorage.setItem("tomarr-regle", g); peindre(); } }, id && icone(id), n, id && Object.keys(c.par[id] || {}).length > 0 && h("i", { class: "point", title: "A ses propres règles" }))));
    const fam = g && groupeDe(g), l = [
      ligne("Quand une version convient", null, segments("Quand une version convient", [[true, "La prendre"], [false, "Me demander"]], v("auto"), y => poser({ auto: y })), rendre("auto")),
      ligne("Langue recherchée", v("langue").includes("-") ? `${majuscule(laLangue(v("langue").split("-")[1]))}, seulement après ton accord.` : null, choixLangues(v("langue"), y => poser({ langue: y })), rendre("langue")),
      g !== "livre" && ligne("Qualité", null, segments("Qualité", [["leger", "Légère"], ["", "Normale"], ["beau", "Belle"]], v("poids"), y => poser({ poids: y })), rendre("poids")),
      ligne("Taille d'un tome", "Maximum, puis minimum.", h("span", { class: "paire" }, choix("Taille au plus", avec(TAILLES, v("taille_max"), y => `${y} Mo`), v("taille_max"), y => poser({ taille_max: +y })), choix("Taille au moins", avec(MINIS, v("taille_min"), y => `${y} Mo`), v("taille_min"), y => poser({ taille_min: +y }))), rendre("taille_max") || rendre("taille_min") ? () => poser({ taille_max: null, taille_min: null }) : null),
      ligne("Seeds au minimum", "En dessous, Tomarr n'y touche pas.", choix("Seeds au minimum", avec([[1, "1 seed"], [2, "2 seeds"], [3, "3 seeds"], [5, "5 seeds"], [10, "10 seeds"], [20, "20 seeds"]], v("sources_min"), y => `${y} seeds`), v("sources_min"), y => poser({ sources_min: +y })), rendre("sources_min")),
      ligne("Pour une série", null, segments("Pour une série", [["", "Au mieux"], ["entiers", "Lots d'abord"], ["seuls", "Tome par tome"]], v("lots"), y => poser({ lots: y })), rendre("lots")),
      ...(g ? [ligne("Formats", "Le premier est préféré.", ordre(x.formats || c.formats[fam], FORMATS[fam], y => poser({ formats: y })), rendre("formats"))]
        : [["dessin", "Formats des BD et mangas"], ["livre", "Formats des livres"], ["audio", "Formats des livres audio"]].map(([f, n], k) => ligne(n, k ? null : "Le premier est préféré.", ordre(c.formats[f], FORMATS[f], y => poser({ formats: { ...c.formats, [f]: y } }))))),
    ];
    const deux = k => l.filter(Boolean).filter(e => ["Taille d'un tome", "Pour une série"].includes(e.nom) || e.nom.startsWith("Formats") ? k : !k);
    regles.replaceChildren(...deux(false)); plus.replaceChildren(...deux(true)); peindreMots(c, x);
  }
  /* un mot du nom de la version, et ce qu'il change : une équipe, une édition, « couleur », « intégrale »… */
  function peindreMots(c, x) {
    const l = (g ? x.mots : c.mots) || [], herites = g ? c.mots.filter(m => !l.some(y => y.mot.toLowerCase() === m.mot.toLowerCase())) : [], foyer = motsZone.contains(document.activeElement);
    const mot = h("input", { class: "champ", placeholder: "Un mot, une équipe, une édition", "aria-label": "Mot à reconnaître", maxlength: "60", autocomplete: "off" }), effet = choix("Effet", EFFETS, sessionStorage.getItem("tomarr-effet") || "preferer", v => sessionStorage.setItem("tomarr-effet", v));
    motsZone.replaceChildren(h("div", { class: "mots-tete" }, h("b", {}, "Mots dans le nom d'une version")),
      h("form", { class: "ajout-mot", onsubmit: async e => { e.preventDefault(); const t = mot.value.trim(), f = e.currentTarget, geler = oui => { for (const x of f.elements) x.disabled = oui; }; if (!t) return; geler(true);  // le suivant attend que celui-ci soit gardé
        await poser({ mots: [...l.filter(m => m.mot.toLowerCase() !== t.toLowerCase()), { mot: t, effet: effet.value }] }); geler(false); motsZone.querySelector(".ajout-mot input")?.focus({ preventScroll: true }); } }, mot, effet, h("button", { class: "bouton doux" }, "Ajouter")),
      ...EFFETS.map(([e, n]) => { const a = l.filter(m => m.effet === e), b = herites.filter(m => m.effet === e); return a.length + b.length ? h("div", { class: "mots " + e }, h("span", {}, n), h("div", {}, a.map(m => h("span", { class: "puce-mot" }, m.mot, h("button", { type: "button", "aria-label": `Enlever ${m.mot}`, onclick: () => poser({ mots: l.filter(y => y !== m) }) }, icone("croix")))), b.map(m => h("span", { class: "puce-mot herite", title: "Vient de « Pour tout »" }, m.mot)))) : null; }).filter(Boolean));
    if (foyer) mot.focus();
  }
  peindre();
}
/* « Et là, tu prendrais quoi ? » : une vraie recherche, sans rien télécharger */
function simulateur() {
  const q = h("input", { type: "search", class: "champ", placeholder: "Essaie avec un titre", "aria-label": "Titre à essayer", autocomplete: "off" }), idees = h("ul", { class: "idees" }), sortie = h("div", { class: "essai-sortie" }), noeud = h("aside", { class: "essai" }, h("h2", {}, "Essaie tes règles"), h("p", { class: "dit" }, "Rien ne sera téléchargé."), h("form", { onsubmit: e => { e.preventDefault(); idees.querySelector("button")?.click(); } }, q), idees, sortie);
  let choisi = null, numero = null, coupe = null, attente = null;
  q.addEventListener("input", () => { clearTimeout(attente); const t = q.value.trim(); if (t.length < 2) return idees.replaceChildren(); attente = setTimeout(async () => { try { let l = []; for await (const m of fil(`recherche?q=${encodeURIComponent(t)}`)) { l = Object.values(m[m.length - 1].rayons || {}).flat().slice(0, 6); if (q.value.trim() !== t) return; proposer(l); if (l.length > 4) break; } } catch { /* la prochaine lettre réessaiera */ } }, 260); });
  const proposer = l => idees.replaceChildren(...l.map(o => h("li", {}, h("button", { type: "button", onclick: () => { choisi = o; numero = o.est_serie ? null : o.numero; idees.replaceChildren(); q.value = o.serie || o.titre; lancer(); } }, h("span", { class: "vignette" }, image(o.image, o.titre)), h("span", {}, h("b", {}, o.titre), h("small", {}, [NOMS[o.genre], o.auteurs[0]].filter(Boolean).join(", ")))))));
  async function lancer() {
    if (!choisi) return; coupe?.abort(); const c = coupe = new AbortController(), l = []; let total = 0, faits = 0;
    const nums = choisi.est_serie && choisi.genre !== "audio" && h("div", { class: "segments" }, [[null, "Toute la série"], [1, "Tome 1"]].map(([v, n]) => h("label", {}, h("input", { type: "radio", name: "essai-tome", checked: v === numero, onchange: () => { numero = v; lancer(); } }), h("span", {}, n))));
    const peindre = fini => {
      const tri = [...l].sort((a, b) => b.poids - a.poids), bon = tri.find(v => !v.non), sec = !bon && tri.find(v => v.secours), reste = tri.filter(v => v !== (bon || sec));
      const carte = v => h("div", { class: "verdict" }, h("b", { translate: "no" }, v.titre), h("small", {}, [v.tomes > 1 && `${v.tomes} tomes`, v.taille && taille(v.taille), v.direct ? "direct" : `${pluriel(v.sources ?? 0, "seed")}`, (v.formats || []).join(", ").toUpperCase(), v.langue && (v.langue === "multi" ? "multi" : LANGUES[v.langue]?.toLowerCase()), v.indexeur + (v.points ? ` ${v.points > 0 ? "+" : ""}${v.points}` : "")].filter(Boolean).join(", ")));
      sortie.replaceChildren(...[nums, h("p", { class: "essai-dit" + (bon ? " bien" : "") }, bon ? "Tomarr prendrait" : sec ? `Rien en ${parlee(S.etat.livres) || "français"}. Il te proposerait` : fini ? (l.length ? "Rien ne passe tes règles" : "Aucune version trouvée") : `Recherche, ${faits} sur ${total || "…"}`), (bon || sec) && carte(bon || sec),
        reste.length > 0 && h("details", { open: !bon && !sec }, h("summary", {}, `${pluriel(reste.length, "autre version", "autres versions")}`), h("ul", {}, reste.slice(0, 40).map(v => h("li", {}, h("span", {}, v.titre), h("small", { class: v.non ? "ko" : "" }, v.non ? majuscule(v.non) : "Conviendrait aussi")))))].filter(Boolean));
    };
    peindre(false);
    try { for await (const m of fil("essai", { corps: { oeuvre: choisi, numero }, signal: c.signal })) { if (c !== coupe) return; for (const e of m) { if (e.type === "debut") total = e.total; else if (e.type === "indexeur") { faits++; l.push(...e.versions); } } peindre(false); } if (c === coupe) peindre(true); } catch (x) { if (x.name !== "AbortError" && c === coupe) sortie.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); }
  }
  return { noeud, relancer: () => { clearTimeout(attente); if (choisi) attente = setTimeout(lancer, 500); } };
}

/* ---------- remplacer par mieux, chercher encore, ranger ---------- */
const TOUS = [[1, "Toutes les heures"], [3, "Toutes les 3 heures"], [6, "Toutes les 6 heures"], [12, "Deux fois par jour"], [24, "Tous les jours"], [48, "Tous les 2 jours"], [72, "Tous les 3 jours"], [168, "Toutes les semaines"], [336, "Toutes les 2 semaines"], [720, "Tous les mois"], [2160, "Tous les 3 mois"]];
const DUREES = [[1, "1 heure"], [3, "3 heures"], [6, "6 heures"], [12, "12 heures"], [24, "1 jour"], [48, "2 jours"], [72, "3 jours"], [168, "1 semaine"], [336, "2 semaines"], [720, "1 mois"]];
const delai = (r, cle, nom, detail, l) => ligne(nom, detail, choix(nom, avec(l, r.rythme[cle], v => `${v} heures`), r.rythme[cle], v => garder(r, "rythme", { [cle]: +v })));
function pageRythme(zone, r) {
  const c = r.ameliorer, g = k => v => garder(r, "ameliorer", { [k]: v }), mots = h("div", { class: "reglage mots-ici", hidden: true });
  /* la langue que l'on veut pour les livres déjà là */
  const enLangue = h("div"), sienne = r.choix.langue === "toutes" ? "fr" : r.choix.langue.split("-")[0];
  const peindreLangue = () => { const v = r.ameliorer.langue; enLangue.replaceChildren(ligne("Pour l'avoir dans cette langue", v ? `Un tome dans une autre langue est remplacé dès qu'il existe en ${parlee(v === "auto" ? sienne : v)}.` : null, choix("Pour l'avoir dans cette langue", [["", "Peu importe"], ["auto", `Comme la recherche (${parlee(sienne)})`], ...PARLEES], v, async x => { await g("langue")(x); peindreLangue(); }))); };
  /* les mots préférés se choisissent ici même ; ce sont ceux de « Ce que Tomarr prend » */
  function peindreMots(viser) {
    mots.hidden = !r.ameliorer.mots; const l = r.choix.mots.filter(m => m.effet === "preferer"), autres = r.choix.mots.filter(m => m.effet !== "preferer");
    const mot = h("input", { class: "champ", placeholder: "Un mot du nom de la version", "aria-label": "Mot que je préfère", maxlength: "60", autocomplete: "off" }), poser = async m => { await garder(r, "choix", { mots: m }); peindreMots(true); };
    mots.replaceChildren(h("form", { class: "ajout-mot", onsubmit: e => { e.preventDefault(); const t = mot.value.trim(); if (t) poser([...r.choix.mots.filter(m => m.mot.toLowerCase() !== t.toLowerCase()), { mot: t, effet: "preferer" }]); } }, mot, h("button", { class: "bouton doux" }, "Ajouter")),
      h("div", { class: "mots preferer" }, h("div", {}, l.length ? l.map(m => h("span", { class: "puce-mot" }, m.mot, h("button", { type: "button", "aria-label": `Enlever ${m.mot}`, onclick: () => poser([...autres, ...l.filter(y => y !== m)]) }, icone("croix")))) : h("small", { class: "dit" }, "Ajoute un premier mot pour commencer."))));
    if (viser && r.ameliorer.mots) mot.focus({ preventScroll: true });
  }
  peindreLangue(); peindreMots();
  zone.append(enDeux([groupe("Ce qui est introuvable", delai(r, "absent", "Il cherche à nouveau", null, TOUS), delai(r, "vieux", "Après un mois sans succès", null, TOUS)),
    groupe("Ce que tu suis", delai(r, "serie", "Les séries", null, TOUS), delai(r, "auteur", "Les auteurs", null, TOUS)),
    groupe("Ce qui coince", delai(r, "muet", "Un torrent sans seed", "Remplacé par un autre après ce temps.", DUREES), delai(r, "panne", "Un site en panne", "Mis de côté pendant ce temps.", DUREES))],
    groupe("Remplacer un livre déjà rangé", enLangue, bascule("Pour un meilleur format", "Dans l'ordre choisi dans « Ce que Tomarr prend ».", c.format, g("format")), bascule("Pour une version avec un mot que je préfère", "« Couleur », une édition, le nom d'une équipe…", c.mots, async v => { const ok = await g("mots")(v); peindreMots(true); return ok; }), mots,
      ligne("Quand il trouve mieux", "Remplacer efface ta progression dans l'ancien.", segments("Quand il trouve mieux", [[false, "Me demander"], [true, "Remplacer"]], c.auto, v => garder(r, "ameliorer", { auto: v }))), delai(r, "mieux", "Il regarde", null, TOUS))));
}

/* ---------- les branchements ---------- */
export function reglerQbit(r, fini) {
  const q = r.qbit, [qu, lqu] = champ("Adresse", q.url, { placeholder: "http://192.168.1.10:8080", inputmode: "url" }), [qi, lqi] = champ("Utilisateur", q.utilisateur), [qm, lqm] = champ("Mot de passe", q.mdp, { type: "password", autocomplete: "new-password" }), [qc, lqc] = champ("Catégorie", q.categorie);
  const [cd, lcd] = champ("Dossier vu par qBittorrent", r.chemins[0]?.distant, { placeholder: "Vide si Tomarr voit le même" }), [cl, lcl] = champ("Le même vu par Tomarr", r.chemins[0]?.local);
  formulaire("qBittorrent", "Avec les identifiants de son interface.", [lqu, lqc, lqi, lqm, lcd, lcl], async dit => {
    const v = { url: qu.value, utilisateur: qi.value, mdp: qm.value, categorie: qc.value };
    await api("reglages", "PUT", { chemins: [{ distant: cd.value, local: cl.value }] });
    const t = await api("tester/qbit", "POST", v);
    Object.assign(r, await api("reglages", "PUT", { qbit: v })); await S.relireEtat(); fini();
    if (t.visible === false) return dire(dit, `Connecté, mais Tomarr ne voit pas ${t.dossier}. Indique ci-dessus où se trouve ce dossier.`, "ko");
    return `Connecté à qBittorrent ${t.version}`;
  });
}
export function reglerGrimmory(r, fini) {
  const g = r.grimmory, [gu, lgu] = champ("Adresse", g.url || `http://${location.hostname}:6060`, { placeholder: "http://192.168.1.10:6060", inputmode: "url", large: true }), [gi, lgi] = champ("Utilisateur", g.utilisateur), [gm, lgm] = champ("Mot de passe", g.mdp, { type: "password", autocomplete: "new-password" });
  const [gl, lgl] = champ("Son adresse dans ton navigateur", g.lecture || "", { placeholder: "https://grimmory.exemple.fr", inputmode: "url", large: true }, "Pour les liens « Ouvrir dans Grimmory ».");
  formulaire("Grimmory", "Avec un compte administrateur.", [lgu, lgi, lgm, lgl], async dit => {
    const v = { ...r.grimmory, url: gu.value, utilisateur: gi.value, mdp: gm.value, lecture: gl.value }, t = await api("tester/grimmory", "POST", v);
    if (t.manque.length) return dire(dit, `Connecté, mais ce compte n'a pas le droit d'${t.manque.join(" ni de ")}.`, "ko");
    Object.assign(r, await api("reglages", "PUT", { grimmory: v })); await S.relireEtat(); fini();
    return `Relié à Grimmory ${t.version}`;
  });
}
const embleme = (id, nom, relie) => { const v = h("i", { class: "voyant" }), e = h("span", { class: "tampon" }, Object.assign(logo(relie ? `${id}/_` : null, nom), { className: "logo" }), v); e.voyant = v; return e; };

/* ---------- la bibliothèque : ce qu'il advient d'un livre une fois ici, et ce que Grimmory en fait ---------- */
const k_ = s => s.secrets[0] === "cookie" ? "cookie" : "clé", CHAMPS = { apiKey: ["Clé d'accès", "Laisse vide pour garder celle en place."], cookie: ["Cookie", "Laisse vide pour garder celui en place."], domain: ["Pays", "fr, com, de, co.uk…"], language: ["Langue", "fr, en…"], country: ["Pays", "fr, us…"] };
async function pageBibliotheque(zone, r, { vivant, sonder, relire }) {
  const lieux = h("div", {}), chez = h("div", {}), suite = h("div", {}), attente = h("p", { class: "dit" }, "Lecture des réglages de Grimmory…");
  const soin = (nom, dit, k) => bascule(nom, dit, r.confort[k], v => garder(r, "confort", { ...r.confort, [k]: v }));
  zone.append(enDeux([groupe(null, bascule("Ranger tout seul", "Sinon, les livres attendent dans Grimmory.", r.grimmory.auto, v => garder(r, "grimmory", { ...r.grimmory, auto: v })), soin("Alléger les volumes trop lourds", "Au-delà de 1 Mo par page. Aucune page ne se perd.", "alleger"), soin("Soigner les couvertures", "Remplace les images floues et accorde les tomes d'une série.", "couvertures"), soin("Contrôler les livres rangés", "Signale un fichier abîmé ou un mauvais tome.", "ronde")), lieux], chez), suite);
  if (!r.grimmory.url) return chez.append(groupe(null, porteVers("etagere", "Relier Grimmory", "Il garde les livres et leurs fiches", () => reglerGrimmory(r, relire))));
  chez.append(attente);
  sonder.etat("grimmory").then(({ l, selon = {} }) => l?.length > 1 && lieux.replaceWith(groupe("Où va chaque genre", GENRES.slice(1).map(([k, nom]) => ligne(h("span", { class: "nom-genre", "data-g": k }, icone(k), nom), null, choix(nom, [["", selon[k] ? `${selon[k]} (auto)` : "À choisir"], ...l.map(b => [b.id, b.nom])], r.grimmory.ranger[k] ?? "", v => garder(r, "grimmory", { ...r.grimmory, ranger: { ...r.grimmory.ranger, [k]: v } })))))));
  let g; try { g = await api("grimmory/reglages"); } catch (x) { return dire(attente, majuscule(x.message), "ko"); }
  const poser = async v => { Object.assign(g, await api("grimmory/reglages", "PATCH", v)); }, oui = (nom, dit, k) => bascule(nom, dit, g[k], v => poser({ [k]: v }));
  const kobo = (nom, dit, k) => bascule(nom, dit, g.kobo[k], v => poser({ kobo: { [k]: v } })), nombre = (nom, dit, valeur, l, f, unite = "Mo") => ligne(nom, dit, choix(nom, avec(l.map(n => [n, n >= 1000 && unite === "Mo" ? `${n / 1000} Go`.replace(".", ",") : `${n} ${unite}`]), valeur, v => `${v} ${unite}`), valeur, v => f(+v).catch(x => annoncer(majuscule(x.message), true))));
  const clair = (k, v) => { try { return k === "domain" ? "amazon." + v : new Intl.DisplayNames(LOC, { type: k === "country" ? "region" : "language" }).of(k === "country" ? v.toUpperCase() : v); } catch { return v; } };
  const site = s => {
    const cles = Object.keys(s.champs), dit = () => [s.secrets.length > 0 && `${k_(s)} ${s.champs[s.secrets[0]] ? "en place" : "à poser"}`, ...cles.filter(k => !s.secrets.includes(k) && s.champs[k]).map(k => clair(k, s.champs[k]))].filter(Boolean).join(", ");
    const e = h("small", {}, majuscule(dit())), i = bascule(s.nom, null, s.actif, v => poser({ site: { id: s.id, actif: v } }));
    if (!cles.length) return i;
    i.querySelector("span").append(e);
    i.insertBefore(h("button", { type: "button", class: "bouton doux", "aria-label": `Régler ${s.nom}`, onclick: () => {
      const l = cles.map(k => [k, champ(CHAMPS[k][0], s.secrets.includes(k) ? "" : s.champs[k], s.secrets.includes(k) ? { type: "password", autocomplete: "new-password", placeholder: s.champs[k] ? "En place" : "Vide" } : {}, CHAMPS[k][1])]);
      formulaire(s.nom, "Enregistré dans Grimmory. Tomarr ne garde rien.", l.map(x => x[1][1]), async () => { await poser({ site: { id: s.id, champs: Object.fromEntries(l.map(([k, [y]]) => [k, y.value])) } }); Object.assign(s, g.sites.find(y => y.id === s.id)); e.textContent = majuscule(dit()); return `${s.nom} : enregistré`; }, "Enregistrer");
    } }, "Régler"), i.querySelector("input")); return i;
  };
  if (!vivant()) return;
  /* ceux dont il se sert d'abord ; les autres attendent derrière une ligne */
  const eteints = g.sites.filter(s => !s.actif), relireDossier = b => { const bt = h("button", { type: "button", class: "bouton doux" + (b.la ? "" : " ko"), title: b.chemins.join(", "), onclick: async () => { bt.disabled = true; try { await api("grimmory/relire/" + b.id, "POST"); annoncer(`${b.nom} : Grimmory relit ses dossiers`); } catch (x) { annoncer(majuscule(x.message), true); } setTimeout(() => { bt.disabled = false; }, 8000); } }, b.la ? b.nom : `${b.nom} : dossier introuvable`); return bt; };
  chez.replaceChildren(groupe("Où Grimmory cherche les fiches", g.sites.filter(s => s.actif).map(site), eteints.length > 0 && h("details", { class: "repli eteints" }, h("summary", {}, eteints.length > 1 ? `${eteints.length} sites éteints` : "1 site éteint"), eteints.map(site))),
    groupe("À l'arrivée d'un livre", oui("Chercher sa fiche", "Titre, résumé, couverture et genres.", "infos_depot"), h("div", { class: "bascule haute" }, h("span", {}, "Relire les dossiers", h("small", {}, "Quand tu y as déposé des fichiers à la main.")), h("div", { class: "agir" }, g.bibliotheques.map(relireDossier)))));
  suite.append(h("details", { class: "repli" }, h("summary", {}, "Plus de réglages"), enDeux([
    groupe("Couvertures", bascule("Couper les images trop hautes", "Utile pour les webtoons.", g.rogner.hauteur, v => poser({ rogner: { hauteur: v } })), bascule("Couper les images trop larges", "Couverture et dos sur la même image.", g.rogner.largeur, v => poser({ rogner: { largeur: v } })), bascule("Garder la partie la plus parlante", null, g.rogner.malin, v => poser({ rogner: { malin: v } }))),
    groupe("Fichiers", Object.keys(g.ecrire).map(k => bascule(`Écrire la fiche dans les ${({ epub: "EPUB", pdf: "PDF", cbx: "CBZ", audiobook: "livres audio" })[k]}`, null, g.ecrire[k], v => poser({ ecrire: { [k]: v } }))),
      nombre("Taille maximum d'un ajout à la main", null, g.envoi_mo, [100, 200, 500, 1000, 2000], v => poser({ envoi_mo: v })), nombre("Place gardée pour ouvrir vite", null, g.cache_mo, [1000, 2000, 5000, 10000, 20000], v => poser({ cache_mo: v })))],
    [groupe("Kobo", kobo("BD et mangas sur Kobo", null, "bd"), nombre("BD converties jusqu'à", null, g.kobo.bd_mo, [50, 100, 200, 300, 500], v => poser({ kobo: { bd_mo: v } })), nombre("Finesse des images", null, g.kobo.qualite, [60, 70, 80, 85, 90, 100], v => poser({ kobo: { qualite: v } }), "%"), kobo("Format propre à Kobo", "Plus rapide, avec le temps de lecture restant.", "kepub"), kobo("Couper les mots en fin de ligne", null, "cesure"), kobo("Garder la boutique Kobo", null, "boutique")),
      groupe("Applications", oui("Catalogue OPDS de Grimmory", "Tomarr a déjà le sien.", "opds"), oui("Compatible Komga", "Pour Mihon et Tachiyomi.", "komga")),
      groupe("Fiches", oui("Chercher en ouvrant une fiche à corriger", null, "infos_seules"), oui("Proposer des livres semblables", null, "semblables"))]),
    r.grimmory.lecture ? h("p", { class: "dit apres" }, "Le reste se règle ", h("a", { class: "lien", href: r.grimmory.lecture.replace(/\/$/, "") + "/settings", target: "_blank", rel: "noopener" }, "dans Grimmory"), ".") : ""));
}
/* ---------- ce à quoi Tomarr est relié ---------- */
function pageConnexions(zone, r, { sonder }) {
  const montrer = (b, v, f) => async () => { const e = await f(); if (v) v.voyant.className = "voyant " + e.c; b.dire(e.t, e.c === "ko" ? "ko" : ""); };
  const eq = embleme("qbit", "qBittorrent", r.qbit.url), eg = embleme("grimmory", "Grimmory", r.grimmory.url);
  const qb = porteVers(eq, "qBittorrent", "Vérification…", () => reglerQbit(r, () => { sonder.oublier("qbit"); voirQ(); })), gr = porteVers(eg, "Grimmory", "Vérification…", () => reglerGrimmory(r, () => { sonder.oublier("grimmory"); voirG(); })), po = porteVers("courriel", "E-mails", "Vérification…", () => reglerCourriel(() => { sonder.oublier("poste"); voirP(); }));
  const ef = embleme("flare", "FlareSolverr", false), fl = porteVers(ef, "FlareSolverr", "Vérification…", async () => reglerFlare((await api("flaresolverr").catch(() => ({}))).url || "", () => { sonder.oublier("flare"); voirF(); }));
  const voirQ = montrer(qb, eq, () => sonder.etat("qbit")), voirG = montrer(gr, eg, () => sonder.etat("grimmory")), voirP = montrer(po, null, () => sonder.etat("poste")), voirF = montrer(fl, ef, () => sonder.etat("flare"));
  const adresse = h("form", { class: "ligne-reglage", onsubmit: async e => { e.preventDefault(); try { const x = await api("reglages", "PUT", { adresse: adresse.elements[0].value }); r.adresse = adresse.elements[0].value = x.adresse; await S.relireEtat(); annoncer("Enregistré"); } catch (y) { annoncer(majuscule(y.message), true); } } },
    h("span", {}, h("b", {}, "Adresse de Tomarr"), h("small", {}, "En https, chacun peut lire sans réseau."), h("input", { class: "champ", value: r.adresse || "", placeholder: location.origin, "aria-label": "Adresse publique de Tomarr", inputmode: "url", autocomplete: "off" })), h("button", { class: "bouton doux" }, "Enregistrer"));
  zone.append(enDeux(groupe(null, qb, gr, fl, po), [h("div", { class: "bloc-reglages adresse" }, adresse), groupe(null, porteVers("porte", "Premiers pas", "Revoir l'installation", () => aller({ vue: "premiers-pas" })))]));
  voirQ(); voirG(); voirF(); voirP();
}
/* l'état de chaque branchement, demandé une seule fois : la page qui le montre et le point dans le menu s'en servent */
function sondes(r) {
  const faits = {}, SIMPLES = ["nyaa", "torznab", "opds", "rss"], ko = x => ({ c: "ko", t: majuscule(x.message) });
  const F = {
    qbit: async () => { if (!r.qbit.url) return { c: "", t: "À relier" }; const t = await api("tester/qbit", "POST", r.qbit); return t.visible === false ? { c: "ko", t: "Dossier introuvable" } : { c: "ok", t: "Connecté" }; },
    grimmory: async () => { if (!r.grimmory.url || !r.grimmory.mdp) return { c: "", t: "À relier" }; const t = await api("tester/grimmory", "POST", { ...r.grimmory, doux: true }); return { ...(t.manque.length ? { c: "ko", t: "Droits insuffisants" } : { c: "ok", t: `Relié, ${pluriel(r.bibliotheque, "livre")}` }), l: t.bibliotheques, selon: t.selon }; },
    flare: async () => { const x = await api("flaresolverr?essai=1"); return x.panne ? { c: "ko", t: majuscule(x.panne) } : x.url ? { c: "ok", t: x.version ? `Répond, version ${x.version}` : "Répond" } : { c: "", t: "Pour les sites protégés par Cloudflare" }; },
    poste: async () => { const c = await api("courriel"); return { c: "", t: c.hote ? `Depuis ${c.de}` : "Mots de passe oubliés, Kindle" }; },
    sources: async () => { const l = await api("sources"), sites = l.flatMap(s => s.sites.filter(i => SIMPLES.includes(s.type) ? !s.coupee : i.actif)); return { c: l.some(s => s.erreur) || !sites.length ? "ko" : "" }; },
  };
  const etat = k => faits[k] ||= F[k]().catch(ko);
  return { etat, oublier: k => { delete faits[k]; } };
}

/* ---------- la page : tout au même endroit, ce qui est à soi puis ce qui touche tout le serveur. Sur un téléphone, la liste puis la partie choisie ---------- */
const TOI = [["moi", "Mon compte", null, pageMoi], ["allure", "Apparence", "palette", pageAllure], ["accueil", "Accueil et menu", "maison", pageAccueil], ["contenu", "Contenu", "boussole", pageContenu], ["lecture", "Lecture", "livre", pageLecture], ["liseuses", "Liseuses", "liseuse", (zone, r, o) => pageLiseuses(zone, o.vivant)]];
const MAISON = [["sources", "Sources", "sources", (zone, r, o) => sources(zone, o.vivant)], ["prendre", "Ce que Tomarr prend", "filtre", pagePrendre], ["rythme", "Recherche automatique", "horloge", pageRythme], ["bibliotheque", "Bibliothèque", "collection", pageBibliotheque], ["connexions", "Connexions", "prise", pageConnexions], ["personnes", "Personnes", "personnes", (zone, r, o) => pagePersonnes(zone, o.vivant, x => o.compter("personnes", x.attente.length + x.oublis.length))], ["journal", "Journal", "pouls", pageJournal]];
/* ce qui se règle là où l'on s'en sert, et que l'on chercherait ici ; puis les anciennes adresses */
const AILLEURS = { profil: ["Mon profil", "foule", { vue: "profil" }], aime: ["Mes listes", "coeur", { vue: "liste", sorte: "aime" }], hors: ["Téléchargés", "telecharger", { vue: "hors" }] }, ANCIENNES = { gouts: "contenu", rangement: "bibliotheque", grimmory: "bibliotheque" };
/* ce que l'on peut chercher : le nom affiché, sa partie, et d'autres façons de le dire */
const INDEX = [["Nom", "moi", "pseudo prenom"], ["Adresse e-mail", "moi", "mail courriel"], ["Mot de passe", "moi", "password securite"], ["Mes lectures", "moi", "progression grimmory"], ["Langue de Tomarr", "moi", "anglais francais english interface"], ["Se déconnecter", "moi", "sortir quitter logout"],
  ["Profil public ou privé", "profil", "communaute lectures publiques amis montrer cacher"], ["Mes préférés", "profil", "vitrine favoris"], ["Ce que j'aime", "aime", "gouts conseils recommandations suggestions coups de coeur"], ["Livres sur cet appareil", "hors", "hors ligne telechargement offline"],
  ["Fond", "allure", "teinte theme sombre clair noir"], ["Couleur", "allure", "teinte theme"], ["Taille des couvertures", "allure", "grande petite affiches"], ["Sous les couvertures", "allure", "titre auteur texte"],
  ["Tomarr s'ouvre sur", "accueil", "page demarrage depart"], ["Le menu", "accueil", "ordre cacher onglet barre lien raccourci"], ["Les sections de l'accueil", "accueil", "ordre rangee masquer ajouter"], ["GitHub et Ko-fi", "accueil", "soutenir don pied"],
  ["Ce que je lis", "contenu", "categories manga bd comics webtoon audio cacher"], ["Cacher ce que j'ai", "contenu", "masquer decouvrir deja"], ["Contenu pour adultes", "contenu", "x adulte nsfw"], ["Langue de recherche", "contenu", "francais anglais espagnol edition vf vo"], ["Ce que j'ai écarté", "contenu", "refuse non propose"],
  ["Taille du texte", "lecture", "police lettres gros"], ["Fond", "lecture", "papier sepia nuit"], ["Police", "lecture", "ecriture lettres"], ["Lignes", "lecture", "interligne aere"], ["Les images", "lecture", "pages double sens droite gauche defiler zoom planches"],
  ["Téléphone ou tablette", "liseuses", "application opds koreader moon panels librera adresse android iphone ipad"], ["Ajouter un appareil", "liseuses", "liseuse kobo kindle pocketbook vivlio tolino boox"]];
const INDEX_MAISON = [["Sources", "sources", "jackett prowlarr nyaa torznab site indexeur opds rss"], ["Points", "sources", "priorite prefere score ordre source site"], ["Fiches et couvertures", "sources", "catalogue metadonnees apple anilist bnf panne secours"],
  ["Quand une version convient", "prendre", "automatique accord grab"], ["Langue recherchée", "prendre", "francais anglais vf"], ["Qualité", "prendre", "scan poids leger"], ["Taille d'un tome", "prendre", "maximum minimum mo"], ["Seeds au minimum", "prendre", "sources torrent stalled"], ["Pour une série", "prendre", "lots integrale tome"], ["Formats", "prendre", "cbz epub pdf mobi m4b"], ["Mots dans le nom d'une version", "prendre", "equipe team interdit prefere"],
  ["Ce qui est introuvable", "rythme", "chercher frequence heures"], ["Ce que tu suis", "rythme", "series auteurs nouveautes"], ["Un torrent sans seed", "rythme", "bloque stalled"], ["Un site en panne", "rythme", "erreur"], ["Remplacer un livre déjà rangé", "rythme", "upgrade ameliorer langue format mot prefere"],
  ["Ranger tout seul", "bibliotheque", "automatique deplacer rangement"], ["Alléger les volumes trop lourds", "bibliotheque", "compresser poids"], ["Soigner les couvertures", "bibliotheque", "image floue"], ["Contrôler les livres rangés", "bibliotheque", "ronde abime mauvais tome"], ["Où va chaque genre", "bibliotheque", "dossier rangement"],
  ["Où Grimmory cherche les fiches", "bibliotheque", "metadonnees amazon google"], ["Chercher sa fiche", "bibliotheque", "bookdrop nouveaux livres"], ["Relire les dossiers", "bibliotheque", "bibliotheques scan"], ["Kobo", "bibliotheque", "kepub liseuse"],
  ["qBittorrent", "connexions", "torrent telechargement client"], ["Grimmory", "connexions", "bibliotheque livres"], ["FlareSolverr", "connexions", "cloudflare protege"], ["E-mails", "connexions", "smtp mail gmail kindle"], ["Adresse de Tomarr", "connexions", "https domaine url hors ligne"], ["Premiers pas", "connexions", "installation"],
  ["Inscription", "personnes", "compte inviter ouvert ferme"], ["Personnes", "personnes", "utilisateurs amis roles moderateur admin inviter"], ["Journal", "journal", "log logs erreurs lenteurs bug lent panne trace"]];
const large = () => matchMedia("(min-width:1101px)").matches;
let ouverte = null;
function vueReglages(e) {
  if (ouverte?.la()) return ouverte.ouvrir(e);
  const parties = [...TOI, ...(admin() ? MAISON : [])], index = [...INDEX, ...(admin() ? INDEX_MAISON : [])], portes = new Map();
  const q = h("input", { type: "search", placeholder: "Chercher un réglage", "aria-label": "Chercher un réglage", autocomplete: "off", spellcheck: "false" }), menu = h("nav", { class: "reglages-menu", "aria-label": "Réglages" }), trouves = h("div", { class: "reglages-menu", hidden: true }), zone = h("div", { class: "reglages-zone" });
  const gauche = h("div", {}, h("h1", {}, "Réglages"), h("label", { class: "chercher-reglage" }, icone("loupe"), q), menu, trouves), page = h("div", { class: "page reglages-page" }, gauche, zone), j = cadre("reglages", page); couleur(null);
  new ResizeObserver(() => gauche.style.setProperty("--h", gauche.offsetHeight + "px")).observe(gauche);  // plus haut que l'écran, le menu suit la page jusqu'à son bout
  let tour = 0, r = null, sonder = null, cible = "";
  const vers = (id, vise = "") => { cible = vise; aller({ vue: "reglages", partie: id }, large()); };
  const porte = ([id, nom, signe]) => { const b = h("button", { type: "button", class: "porte-reglage", onclick: () => vers(id) }, signe ? icone(signe) : pastille(moi().nom), h("span", {}, nom), h("i", { hidden: true })); portes.set(id, b); return b; };
  menu.append(...(admin() ? [h("h2", {}, "Toi")] : []), ...TOI.map(porte), ...(admin() ? [h("h2", {}, "Serveur"), ...MAISON.map(porte)] : []), h("p", { class: "dit numero-version", translate: "no" }, `Tomarr ${S.etat.version}`));
  const compter = (id, n) => { const i = portes.get(id)?.lastChild; if (i) { i.hidden = !n; i.className = typeof n === "number" ? "" : "point"; i.textContent = typeof n === "number" ? n : ""; } };
  /* chercher : le nom, sa traduction, et ses autres noms */
  q.addEventListener("input", () => {
    const mots = sansAccent(q.value).split(/\s+/).filter(Boolean); menu.hidden = !!mots.length; trouves.hidden = !mots.length; if (!mots.length) return;
    const l = index.map(([nom, id, autres]) => { const p = parties.find(x => x[0] === id), [ou, signe, vue] = p ? p.slice(1) : AILLEURS[id], n = sansAccent(nom + " " + tr(nom)), t = `${n} ${autres} ${sansAccent(ou + " " + tr(ou))}`; return mots.every(m => t.includes(m)) ? { nom, ou, signe, f: p ? () => vers(id, nom) : () => aller(vue), rang: mots.every(m => n.includes(m)) ? 0 : 1 } : null; }).filter(Boolean).sort((a, b) => a.rang - b.rang).slice(0, 10);
    trouves.replaceChildren(...(l.length ? l.map(x => h("button", { type: "button", class: "porte-reglage", onclick: x.f }, x.signe ? icone(x.signe) : pastille(moi().nom), h("span", {}, x.nom, h("small", {}, x.ou)))) : [h("p", { class: "dit" }, "Aucun réglage de ce nom.")]));
  });
  q.addEventListener("keydown", v => { if (v.key === "Enter") trouves.querySelector("button")?.click(); if (v.key === "Escape") { q.value = ""; q.dispatchEvent(new Event("input")); } });
  /* celui que l'on cherchait se montre : on y va, et il s'allume un instant */
  function montrer(dedans, nom, vivant, essais = 0) {
    const mots = [nom, tr(nom)].map(sansAccent), e = [...dedans.querySelectorAll(".bascule>span,.reglage>span,.vers b,.ligne-reglage b,.groupe-reglages>h2,h2.sous,.mots-tete b,.partie-tete h2,.source-nom h2,.points")].find(x => mots.some(m => sansAccent(x.textContent).startsWith(m)));
    if (!e) { if (essais < 60 && vivant()) setTimeout(() => montrer(dedans, nom, vivant, essais + 1), 160); return; }
    const repli = e.closest("details"); if (repli) repli.open = true;
    const l = e.closest(".bascule,.reglage,.vers,.ligne-reglage,.groupe-reglages,.source") || e; l.scrollIntoView({ block: "center" }); l.classList.add("vise"); setTimeout(() => l.classList.remove("vise"), 2200);
  }
  async function ouvrir(e) {
    const p = parties.find(x => x[0] === (ANCIENNES[e.partie] || e.partie)) || (large() ? parties[0] : null), n = ++tour, vivant = () => n === tour && j === S.jeton, vise = cible; cible = "";
    S.ecran.relire = S.ecran.revenir = null; page.classList.toggle("dedans", !!p); for (const [id, b] of portes) id === p?.[0] ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
    if (!p) return zone.replaceChildren();
    const dedans = h("div", { class: "contenu partie-" + p[0] }), nom = h("div", { class: "partie-titre" }, h("h2", { class: "partie-nom" }, p[1])), sienne = ["moi", "sources"].includes(p[0]);
    const poser = () => zone.replaceChildren(h("button", { type: "button", class: "retour", onclick: () => aller({ vue: "reglages" }) }, icone("gauche"), "Réglages"), ...(sienne ? [] : [nom]), dedans);
    const relire = () => vueReglages({ partie: p[0] }); let d;
    try { if (!["liseuses", "sources", "personnes", "journal"].includes(p[0])) d = TOI.includes(p) ? await api("moi") : r ||= await api("reglages"); } catch (x) { if (vivant()) { poser(); dedans.append(h("p", { class: "dit ko" }, majuscule(x.message)), h("button", { type: "button", class: "bouton doux", onclick: relire }, "Réessayer")); } return; }
    if (!vivant()) return; poser();
    const outil = TOI.includes(p) && p[0] !== "liseuses" ? p[3](dedans, d, relire) : p[3](dedans, d, { vivant, compter, relire, get sonder() { return sonder ||= sondes(r); } });
    if (outil instanceof Node) nom.append(outil); if (vise) montrer(dedans, vise, vivant);
  }
  ouverte = { la: () => j === S.jeton && page.isConnected, ouvrir };
  ouvrir(e);
  if (admin()) (async () => {  // un point rouge là où quelque chose ne va pas
    try { r ||= await api("reglages"); } catch { return; } sonder ||= sondes(r);
    api("personnes").then(x => compter("personnes", x.attente.length + x.oublis.length)).catch(() => {});
    sonder.etat("sources").then(x => compter("sources", x.c === "ko")); Promise.all(["qbit", "grimmory", "flare"].map(k => sonder.etat(k))).then(l => compter("connexions", l.some(x => x.c === "ko")));
  })();
}
/* les anciennes adresses mènent au bon endroit */
const vers = partie => () => vueReglages({ partie });
Object.assign(S.vues, { reglages: vueReglages, compte: vers("moi"), personnes: vers("personnes"), liseuses: vers("liseuses") });
