import { S, GENRES, NOMS, h, api, fil, annoncer, majuscule, cadre, couleur, icone, logo, aller, pluriel, taille, admin, image, LANGUES } from "./outils.js";
import { sources } from "./sources.js";
import { champ, dire, formulaire, segments, bascule, porteVers, groupe } from "./compte.js";
import { reglerCourriel } from "./liseuses.js";

/* chaque choix s'enregistre dès qu'on y touche */
async function garder(r, cle, valeur) {
  try { Object.assign(r, await api("reglages", "PUT", { [cle]: valeur })); return true; } catch (x) { annoncer(majuscule(x.message), true); return false; }
}
const ligne = (nom, detail, c, marque) => h("div", { class: "reglage" + (marque ? " propre" : "") }, h("span", {}, nom, detail && h("small", {}, detail)), h("div", { class: "reglage-choix" }, marque && h("button", { type: "button", class: "lien", onclick: marque }, "Comme pour tout"), c));
const choix = (nom, options, valeur, f) => { const s = h("select", { class: "champ", "aria-label": nom, onchange: () => f(s.value) }, options.map(([v, n]) => h("option", { value: String(v), selected: String(v) === String(valeur) }, n))); return s; };
const avec = (l, v, dire_) => l.some(x => x[0] === v) ? l : [...l, [v, dire_(v)]].sort((a, b) => a[0] - b[0]);

/* ---------- ce que Tomarr prend ---------- */
export const DEPARTS = [["equilibre", "Équilibré", "La meilleure version, sans se poser de question"], ["beau", "Belle qualité", "Les scans les plus fins, même s'ils sont lourds"], ["leger", "Léger", "Des fichiers légers, avec au moins deux sources"], ["main", "Je choisis", "Tomarr propose, rien ne part sans ton accord"]];
const TAILLES = [[0, "Pas de limite"], [50, "50 Mo"], [100, "100 Mo"], [200, "200 Mo"], [500, "500 Mo"], [1000, "1 Go"], [2000, "2 Go"]], MINIS = [[0, "Pas de minimum"], [1, "1 Mo"], [5, "5 Mo"], [10, "10 Mo"], [30, "30 Mo"], [60, "60 Mo"]];
const EFFETS = [["exiger", "Obligatoire"], ["preferer", "Préféré"], ["eviter", "À éviter"], ["refuser", "Interdit"]], FORMATS = { dessin: ["cbz", "cbr", "epub", "pdf"], livre: ["epub", "azw3", "mobi", "pdf"], audio: ["m4b", "mp3"] };
const groupeDe = g => g === "audio" ? "audio" : g === "livre" ? "livre" : "dessin";
function pagePrendre(r, zone) {
  let g = sessionStorage.getItem("tomarr-regle") || ""; const departs = h("div", { class: "departs", role: "radiogroup", "aria-label": "Départs tout prêts" }), portes = h("div", { class: "sortes", role: "group", "aria-label": "Règle pour" }), regles = h("div", { class: "bloc-reglages" }), motsZone = h("div", { class: "bloc-reglages" }), essai = simulateur();
  zone.append(h("p", { class: "dit intro" }, "Pars d'un réglage tout prêt, puis change ce que tu veux. Une catégorie peut avoir ses propres règles."), departs, portes, h("div", { class: "deux-colonnes" }, h("div", {}, regles, motsZone), essai.noeud));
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
      ligne("Langue", { "fr-en": "L'anglais seulement si le français n'existe pas, et après ton accord.", fr: "L'anglais n'est jamais proposé.", toutes: "La première bonne version, dans n'importe quelle langue." }[v("langue")], choix("Langue", [["fr-en", "Français, sinon anglais"], ["fr", "Français seulement"], ["toutes", "Toutes les langues"]], v("langue"), y => poser({ langue: y })), rendre("langue")),
      g !== "livre" && ligne("Qualité", { "": "Un bon compromis entre finesse et poids.", leger: "À qualité correcte, le plus petit fichier gagne.", beau: "Le fichier le plus fin gagne, même lourd." }[v("poids")], segments("Qualité", [["leger", "Légère"], ["", "Normale"], ["beau", "Belle"]], v("poids"), y => poser({ poids: y })), rendre("poids")),
      ligne("Taille d'un tome", "Au plus, et au moins.", h("span", { class: "paire" }, choix("Taille au plus", avec(TAILLES, v("taille_max"), y => `${y} Mo`), v("taille_max"), y => poser({ taille_max: +y })), choix("Taille au moins", avec(MINIS, v("taille_min"), y => `${y} Mo`), v("taille_min"), y => poser({ taille_min: +y }))), rendre("taille_max") || rendre("taille_min") ? () => poser({ taille_max: null, taille_min: null }) : null),
      ligne("Sources au minimum", "Plus il y en a, plus ça va vite.", choix("Sources au minimum", avec([[1, "1 source"], [2, "2 sources"], [3, "3 sources"], [5, "5 sources"], [10, "10 sources"], [20, "20 sources"]], v("sources_min"), y => `${y} sources`), v("sources_min"), y => poser({ sources_min: +y })), rendre("sources_min")),
      ligne("Pour une série", { "": "Ce qui se présente de mieux, lot ou tome seul.", entiers: "Les gros lots passent devant : une série arrive d'un coup.", seuls: "Un fichier par tome, même si c'est plus long." }[v("lots")], segments("Pour une série", [["", "Au mieux"], ["entiers", "Lots d'abord"], ["seuls", "Tome par tome"]], v("lots"), y => poser({ lots: y })), rendre("lots")),
      ...(g ? [ligne("Formats", "Clique pour avancer d'un rang, la croix refuse.", ordre(x.formats || c.formats[fam], FORMATS[fam], y => poser({ formats: y })), rendre("formats"))]
        : [["dessin", "Formats des BD et mangas"], ["livre", "Formats des livres"], ["audio", "Formats des livres audio"]].map(([f, n], k) => ligne(n, k ? null : "Clique pour avancer d'un rang, la croix refuse.", ordre(c.formats[f], FORMATS[f], y => poser({ formats: { ...c.formats, [f]: y } }))))),
    ];
    regles.replaceChildren(...l.filter(Boolean)); peindreMots(c, x);
  }
  /* un mot du nom de la version, et ce qu'il change : une équipe, une édition, « couleur », « intégrale »… */
  function peindreMots(c, x) {
    const l = (g ? x.mots : c.mots) || [], herites = g ? c.mots.filter(m => !l.some(y => y.mot.toLowerCase() === m.mot.toLowerCase())) : [], foyer = motsZone.contains(document.activeElement);
    const mot = h("input", { class: "champ", placeholder: "Un mot, une équipe, une édition", "aria-label": "Mot à reconnaître", maxlength: "60", autocomplete: "off" }), effet = choix("Effet", EFFETS, sessionStorage.getItem("tomarr-effet") || "preferer", v => sessionStorage.setItem("tomarr-effet", v));
    motsZone.replaceChildren(h("div", { class: "mots-tete" }, h("b", {}, "Mots à reconnaître"), h("small", {}, "Dans le nom de la version. « Obligatoire » écarte tout ce qui ne l'a pas, « Interdit » tout ce qui l'a.")),
      h("form", { class: "ajout-mot", onsubmit: async e => { e.preventDefault(); const t = mot.value.trim(), f = e.currentTarget, geler = oui => { for (const x of f.elements) x.disabled = oui; }; if (!t) return; geler(true);  // le suivant attend que celui-ci soit gardé
        await poser({ mots: [...l.filter(m => m.mot.toLowerCase() !== t.toLowerCase()), { mot: t, effet: effet.value }] }); geler(false); motsZone.querySelector(".ajout-mot input")?.focus({ preventScroll: true }); } }, mot, effet, h("button", { class: "bouton doux" }, "Ajouter")),
      ...EFFETS.map(([e, n]) => { const a = l.filter(m => m.effet === e), b = herites.filter(m => m.effet === e); return a.length + b.length ? h("div", { class: "mots " + e }, h("span", {}, n), h("div", {}, a.map(m => h("span", { class: "puce-mot" }, m.mot, h("button", { type: "button", "aria-label": `Enlever ${m.mot}`, onclick: () => poser({ mots: l.filter(y => y !== m) }) }, icone("croix")))), b.map(m => h("span", { class: "puce-mot herite", title: "Vient de « Pour tout »" }, m.mot)))) : null; }).filter(Boolean));
    if (foyer) mot.focus();
  }
  peindre();
}
/* « Et là, tu prendrais quoi ? » : une vraie recherche, sans rien télécharger */
function simulateur() {
  const q = h("input", { type: "search", class: "champ", placeholder: "Essaie avec un titre", "aria-label": "Titre à essayer", autocomplete: "off" }), idees = h("ul", { class: "idees" }), sortie = h("div", { class: "essai-sortie" }), noeud = h("aside", { class: "essai" }, h("h2", {}, "Essaie tes règles"), h("p", { class: "dit" }, "Choisis un titre : Tomarr cherche pour de vrai et te dit ce qu'il prendrait, sans rien télécharger."), h("form", { onsubmit: e => { e.preventDefault(); idees.querySelector("button")?.click(); } }, q), idees, sortie);
  let choisi = null, numero = null, coupe = null, attente = null;
  q.addEventListener("input", () => { clearTimeout(attente); const t = q.value.trim(); if (t.length < 2) return idees.replaceChildren(); attente = setTimeout(async () => { try { let l = []; for await (const m of fil(`recherche?q=${encodeURIComponent(t)}`)) { l = Object.values(m[m.length - 1].rayons || {}).flat().slice(0, 6); if (q.value.trim() !== t) return; proposer(l); if (l.length > 4) break; } } catch { /* la prochaine lettre réessaiera */ } }, 260); });
  const proposer = l => idees.replaceChildren(...l.map(o => h("li", {}, h("button", { type: "button", onclick: () => { choisi = o; numero = o.est_serie ? null : o.numero; idees.replaceChildren(); q.value = o.serie || o.titre; lancer(); } }, h("span", { class: "vignette" }, image(o.image, o.titre)), h("span", {}, h("b", {}, o.titre), h("small", {}, [NOMS[o.genre], o.auteurs[0]].filter(Boolean).join(", ")))))));
  async function lancer() {
    if (!choisi) return; coupe?.abort(); const c = coupe = new AbortController(), l = []; let total = 0, faits = 0;
    const nums = choisi.est_serie && choisi.genre !== "audio" && h("div", { class: "segments" }, [[null, "Toute la série"], [1, "Tome 1"]].map(([v, n]) => h("label", {}, h("input", { type: "radio", name: "essai-tome", checked: v === numero, onchange: () => { numero = v; lancer(); } }), h("span", {}, n))));
    const peindre = fini => {
      const tri = [...l].sort((a, b) => b.poids - a.poids), bon = tri.find(v => !v.non), sec = !bon && tri.find(v => v.secours), reste = tri.filter(v => v !== (bon || sec));
      const carte = v => h("div", { class: "verdict" }, h("b", {}, v.titre), h("small", {}, [v.tomes > 1 && `${v.tomes} tomes`, v.taille && taille(v.taille), v.direct ? "direct" : `${pluriel(v.sources ?? 0, "source")}`, (v.formats || []).join(", ").toUpperCase(), v.langue && ({ fr: "français", multi: "multi" }[v.langue] || LANGUES[v.langue]?.toLowerCase()), v.indexeur].filter(Boolean).join(", ")));
      sortie.replaceChildren(...[nums, h("p", { class: "essai-dit" + (bon ? " bien" : "") }, bon ? "Tomarr prendrait" : sec ? "Rien en français. Il te proposerait" : fini ? (l.length ? "Rien ne passe tes règles" : "Aucune version trouvée") : `Recherche, ${faits} sur ${total || "…"}`), (bon || sec) && carte(bon || sec),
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
function pageMieux(r, zone) {
  const c = r.ameliorer, g = k => v => garder(r, "ameliorer", { [k]: v });
  zone.append(h("p", { class: "dit intro" }, "Un livre déjà rangé peut être remplacé quand une meilleure version sort. L'ancien ne part qu'une fois le nouveau en place."),
    h("div", { class: "bloc-reglages" }, bascule("En français", "Quand tu n'as que la version anglaise.", c.langue, g("langue")), bascule("Dans un format préféré", "Selon l'ordre de tes formats.", c.format, g("format")), bascule("Avec un mot préféré", "Une équipe ou une édition que tu aimes.", c.mots, g("mots"))),
    h("div", { class: "bloc-reglages" }, ligne("Quand il trouve mieux", c.auto ? "Ta progression dans l'ancien exemplaire est perdue." : null, segments("Quand il trouve mieux", [[false, "Me demander"], [true, "Remplacer"]], c.auto, v => garder(r, "ameliorer", { auto: v }))), delai(r, "mieux", "Il regarde", null, TOUS)));
}
function pageRythme(r, zone) {
  zone.append(h("p", { class: "dit intro" }, "Une demande en priorité haute est cherchée deux fois plus souvent, en priorité basse deux fois moins."),
    groupe("Ce qui est introuvable", delai(r, "absent", "Il cherche à nouveau", null, TOUS), delai(r, "vieux", "Après un mois sans succès", null, TOUS)),
    groupe("Ce que tu suis", delai(r, "serie", "Les séries", "Pour attraper chaque nouveau tome.", TOUS), delai(r, "auteur", "Les auteurs", null, TOUS)),
    groupe("Ce qui coince", delai(r, "muet", "Un torrent sans source", "Abandonné après ce temps, puis remplacé par un autre.", DUREES), delai(r, "panne", "Un site en panne", "Laissé tranquille pendant ce temps.", DUREES)));
}
function pageRanger(r, zone, bibs) {
  const g = r.grimmory, lieux = h("div", { class: "bloc-reglages" });
  bibs.then(l => { lieux.replaceChildren(...(l?.length > 1 ? GENRES.slice(1).map(([k, nom]) => ligne(h("span", { class: "nom-genre", "data-g": k }, icone(k), nom), null, choix(nom, [["", "Selon le nom"], ...l.map(b => [b.id, b.nom])], g.ranger[k] ?? "", v => garder(r, "grimmory", { ...r.grimmory, ranger: { ...r.grimmory.ranger, [k]: v } })))) : [h("p", { class: "dit" }, "Relie Grimmory pour choisir où va chaque genre.")])); });
  zone.append(h("div", { class: "bloc-reglages" }, bascule("Ranger tout seul", "Sinon les livres attendent dans le dossier de dépôt de Grimmory.", g.auto, v => garder(r, "grimmory", { ...r.grimmory, auto: v })), bascule("Alléger les volumes trop lourds", "Plus de 1 Mo par page. L'histoire, les pages et leur ordre ne changent pas, le téléchargement d'origine non plus.", r.confort.alleger, v => garder(r, "confort", { ...r.confort, alleger: v })), bascule("Soigner les couvertures", "Une image floue laisse sa place à la même en net, et les tomes d'une série portent la même édition. Celles que tu choisis toi-même ne bougent plus.", r.confort.couvertures, v => garder(r, "confort", { ...r.confort, couvertures: v }))), h("h2", { class: "sous" }, "Chaque genre dans sa bibliothèque"), lieux);
}

/* ---------- les branchements ---------- */
export function reglerQbit(r, fini) {
  const q = r.qbit, [qu, lqu] = champ("Adresse", q.url, { placeholder: "http://192.168.1.10:8080", inputmode: "url" }), [qi, lqi] = champ("Utilisateur", q.utilisateur), [qm, lqm] = champ("Mot de passe", q.mdp, { type: "password", autocomplete: "new-password" }), [qc, lqc] = champ("Catégorie", q.categorie);
  const [cd, lcd] = champ("Dossier vu par qBittorrent", r.chemins[0]?.distant, { placeholder: "Vide si Tomarr voit le même" }), [cl, lcl] = champ("Le même vu par Tomarr", r.chemins[0]?.local);
  formulaire("qBittorrent", "Les mêmes identifiants que pour ouvrir son interface.", [lqu, lqc, lqi, lqm, lcd, lcl], async dit => {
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
  const [gl, lgl] = champ("Son adresse dans ton navigateur", g.lecture || "", { placeholder: "https://grimmory.exemple.fr", inputmode: "url", large: true }, "Pour les liens « Ouvrir dans Grimmory ». Tes amis n'en ont pas besoin, ils lisent dans Tomarr.");
  formulaire("Grimmory", "Tomarr y range ce qu'il télécharge, sait ce que tu as déjà, et y garde la progression de chacun. Il lui faut un compte administrateur.", [lgu, lgi, lgm, lgl], async dit => {
    const v = { ...r.grimmory, url: gu.value, utilisateur: gi.value, mdp: gm.value, lecture: gl.value }, t = await api("tester/grimmory", "POST", v);
    if (t.manque.length) return dire(dit, `Connecté, mais ce compte n'a pas le droit d'${t.manque.join(" ni de ")}.`, "ko");
    Object.assign(r, await api("reglages", "PUT", { grimmory: v })); await S.relireEtat(); fini();
    return `Relié à Grimmory ${t.version}`;
  });
}
const embleme = (id, nom, relie) => { const v = h("i", { class: "voyant" }), e = h("span", { class: "tampon" }, Object.assign(logo(relie ? `${id}/_` : null, nom), { className: "logo" }), v); e.voyant = v; return e; };

/* ---------- les réglages de Grimmory, sans quitter Tomarr ---------- */
const k_ = s => s.secrets[0] === "cookie" ? "cookie" : "clé", CHAMPS = { apiKey: ["Clé d'accès", "Laisse vide pour garder celle en place."], cookie: ["Cookie", "Laisse vide pour garder celui en place."], domain: ["Pays", "fr, com, de, co.uk…"], language: ["Langue", "fr, en…"], country: ["Pays", "fr, us…"] };
async function pageGrimmory(r, zone) {
  if (!r.grimmory.url) return zone.append(h("p", { class: "dit" }, "Relie d'abord Grimmory, dans Connexions."));
  const attente = h("p", { class: "dit" }, "Lecture des réglages de Grimmory…"); zone.append(attente);
  let g; try { g = await api("grimmory/reglages"); } catch (x) { return dire(attente, majuscule(x.message), "ko"); }
  const poser = async v => { Object.assign(g, await api("grimmory/reglages", "PATCH", v)); }, oui = (nom, dit, k) => bascule(nom, dit, g[k], v => poser({ [k]: v }));
  const kobo = (nom, dit, k) => bascule(nom, dit, g.kobo[k], v => poser({ kobo: { [k]: v } })), nombre = (nom, dit, valeur, l, f, unite = "Mo") => ligne(nom, dit, choix(nom, avec(l.map(n => [n, n >= 1000 && unite === "Mo" ? `${n / 1000} Go`.replace(".", ",") : `${n} ${unite}`]), valeur, v => `${v} ${unite}`), valeur, v => f(+v).catch(x => annoncer(majuscule(x.message), true))));
  const site = s => {
    const cles = Object.keys(s.champs), dit = () => [s.secrets.length > 0 && `${k_(s)} ${s.champs[s.secrets[0]] ? "en place" : "à poser"}`, ...cles.filter(k => !s.secrets.includes(k) && s.champs[k]).map(k => s.champs[k])].filter(Boolean).join(", ");
    const e = h("small", {}, majuscule(dit())), i = bascule(s.nom, null, s.actif, v => poser({ site: { id: s.id, actif: v } }));
    if (!cles.length) return i;
    i.querySelector("span").append(e);
    i.insertBefore(h("button", { type: "button", class: "bouton doux", "aria-label": `Régler ${s.nom}`, onclick: () => {
      const l = cles.map(k => [k, champ(CHAMPS[k][0], s.secrets.includes(k) ? "" : s.champs[k], s.secrets.includes(k) ? { type: "password", autocomplete: "new-password", placeholder: s.champs[k] ? "En place" : "Vide" } : {}, CHAMPS[k][1])]);
      formulaire(s.nom, "Enregistré dans Grimmory. Tomarr ne garde rien.", l.map(x => x[1][1]), async () => { await poser({ site: { id: s.id, champs: Object.fromEntries(l.map(([k, [y]]) => [k, y.value])) } }); Object.assign(s, g.sites.find(y => y.id === s.id)); e.textContent = majuscule(dit()); return `${s.nom} : enregistré`; }, "Enregistrer");
    } }, "Régler"), i.querySelector("input")); return i;
  };
  if (!zone.isConnected) return;
  zone.replaceChildren(h("p", { class: "dit intro" }, "Ces réglages sont ceux de Grimmory. Ils changent là-bas dès que tu y touches ici."),
    groupe("Les bibliothèques", g.bibliotheques.map(b => { const bt = h("button", { type: "button", class: "bouton doux", onclick: async () => { bt.disabled = true; try { await api("grimmory/relire/" + b.id, "POST"); annoncer(`${b.nom} : Grimmory relit ses dossiers`); } catch (x) { annoncer(majuscule(x.message), true); } setTimeout(() => { bt.disabled = false; }, 8000); } }, "Relire"); return h("div", { class: "ligne-reglage" }, h("span", {}, h("b", {}, b.nom), h("small", { class: b.la ? "" : "ko" }, b.la ? b.chemins.join(", ") : "Dossier introuvable")), bt); })),
    groupe("Où il cherche les fiches", g.sites.map(site)),
    groupe("Nouveaux livres", oui("Chercher leur fiche à l'arrivée", "Titre, résumé, couverture et genres.", "infos_depot"), oui("Chercher en ouvrant une fiche à corriger", null, "infos_seules"), oui("Proposer des livres semblables", null, "semblables")),
    groupe("Couvertures", bascule("Couper les images trop hautes", "Utile pour les webtoons.", g.rogner.hauteur, v => poser({ rogner: { hauteur: v } })), bascule("Couper les images trop larges", "Quand la couverture et le dos sont sur la même image.", g.rogner.largeur, v => poser({ rogner: { largeur: v } })), bascule("Garder la partie la plus parlante", "Sinon le bord de l'image.", g.rogner.malin, v => poser({ rogner: { malin: v } }))),
    groupe("Kobo", kobo("BD et mangas sur Kobo", "Grimmory les convertit au moment de la synchronisation.", "bd"), nombre("BD converties jusqu'à", null, g.kobo.bd_mo, [50, 100, 200, 300, 500], v => poser({ kobo: { bd_mo: v } })), nombre("Finesse des images", null, g.kobo.qualite, [60, 70, 80, 85, 90, 100], v => poser({ kobo: { qualite: v } }), "%"), kobo("Format propre à Kobo", "Pages qui tournent plus vite et temps de lecture restant.", "kepub"), kobo("Couper les mots en fin de ligne", null, "cesure"), kobo("Garder la boutique Kobo", "Tes achats continuent d'arriver.", "boutique")),
    groupe("Applications", oui("Catalogue OPDS de Grimmory", "Tomarr a le sien, dans Liseuses. Celui-ci peut rester coupé.", "opds"), oui("Compatible Komga", "Pour Mihon, Tachiyomi et les autres applications qui parlent à Komga.", "komga")),
    groupe("Fichiers", Object.keys(g.ecrire).map(k => bascule(`Écrire la fiche dans les ${({ epub: "EPUB", pdf: "PDF", cbx: "CBZ", audiobook: "livres audio" })[k]}`, k === "epub" ? "Le titre et la couverture suivent le fichier partout, liseuse comprise." : null, g.ecrire[k], v => poser({ ecrire: { [k]: v } }))),
      nombre("Taille maximum d'un ajout à la main", null, g.envoi_mo, [100, 200, 500, 1000, 2000], v => poser({ envoi_mo: v })), nombre("Place gardée pour ouvrir vite", "Les pages déjà préparées des BD et des PDF.", g.cache_mo, [1000, 2000, 5000, 10000, 20000], v => poser({ cache_mo: v }))),
    r.grimmory.lecture ? h("p", { class: "dit apres" }, "Le reste, comme les comptes de Grimmory ou la connexion unique, se règle ", h("a", { class: "lien", href: r.grimmory.lecture.replace(/\/$/, "") + "/settings", target: "_blank", rel: "noopener" }, "dans Grimmory"), ".") : "");
}
/* ---------- ce qui touche aux liseuses de tout le monde ---------- */
async function pageLiseuses(r, zone) {
  const envoi = porteVers("bulle", "Envoi par e-mail", "Vérification…", () => reglerCourriel(voir)), voir = () => api("courriel").then(c => envoi.dire(c.hote ? `Depuis ${c.de}` : "À régler, pour les Kindle", c.hote ? "" : "ko")).catch(x => envoi.dire(majuscule(x.message), "ko"));
  const base = (r.adresse || location.origin).replace(/\/$/, "");
  zone.append(h("p", { class: "dit intro" }, "Chacun relie sa propre liseuse depuis son compte. Ici, ce qui sert à tous."), groupe(null, envoi, porteVers("liseuse", "Mes liseuses", "Ajouter la tienne, revoir ce que tu as envoyé", () => aller({ vue: "liseuses" }))),
    groupe("Adresses à connaître", h("div", { class: "ligne-reglage" }, h("span", {}, h("b", {}, "Pour le navigateur d'une liseuse"), h("small", {}, base + "/liseuse"))), h("div", { class: "ligne-reglage" }, h("span", {}, h("b", {}, "Pour une application (catalogue OPDS)"), h("small", {}, base + "/opds")))));
  voir();
}

/* ---------- la page : les parties à gauche, celle qu'on règle à droite ; sur un téléphone, l'une puis l'autre ---------- */
const PARTIES = [["prendre", "Ce que Tomarr prend", "filtre", pagePrendre], ["mieux", "Meilleures versions", "monter", pageMieux], ["rythme", "Rythme de recherche", "horloge", pageRythme], ["rangement", "Rangement", "ranger", pageRanger], ["sources", "Sources", "sources", null], ["grimmory", "Dans Grimmory", "etagere", pageGrimmory], ["liseuses", "Liseuses", "liseuse", pageLiseuses]];
const SIMPLES = ["nyaa", "torznab", "opds", "rss"];
const large = () => matchMedia("(min-width:1101px)").matches;
async function vueReglages(e) {
  if (!admin()) return S.vues.compte({});
  let partie = PARTIES.some(p => p[0] === e.partie) ? e.partie : large() ? "prendre" : "";
  const menu = h("nav", { class: "reglages-menu", "aria-label": "Réglages" }), zone = h("div", { class: "reglages-zone" }), j = cadre("reglages", h("div", { class: "page reglages-page" + (partie && e.partie ? " dedans" : "") }, h("div", {}, h("h1", {}, "Réglages"), menu), zone)); couleur(null);
  let r; try { r = await api("reglages"); } catch (x) { if (j === S.jeton) zone.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); return; }
  if (j !== S.jeton) return;
  const LANGUE = { "fr-en": "Français, sinon anglais", fr: "Français seulement", toutes: "Toutes les langues" };
  const resume = { prendre: () => `${DEPARTS.find(d => d[0] === r.depart)?.[1] || "À ta façon"}, ${LANGUE[r.choix.langue].toLowerCase()}`, mieux: () => r.ameliorer.auto ? "Remplacées toutes seules" : "Proposées, jamais imposées", rythme: () => `Introuvable : ${(TOUS.find(t => t[0] === r.rythme.absent)?.[1] || `toutes les ${r.rythme.absent} heures`).toLowerCase()}`, rangement: () => r.grimmory.auto ? "Automatique dans Grimmory" : "À la main dans Grimmory", sources: () => "Vérification…", grimmory: () => "Fiches, couvertures, Kobo", liseuses: () => "Kindle, OPDS, KOReader" };
  const portes = Object.fromEntries(PARTIES.map(([id, nom, signe]) => { const b = porteVers(signe, nom, resume[id](), () => aller({ vue: "reglages", partie: id }, large() && !!e.partie)); if (id === partie) b.setAttribute("aria-current", "page"); return [id, b]; }));
  const eq = embleme("qbit", "qBittorrent", r.qbit.url), eg = embleme("grimmory", "Grimmory", r.grimmory.url), qb = porteVers(eq, "qBittorrent", "Vérification…", () => reglerQbit(r, voirQbit)), gr = porteVers(eg, "Grimmory", "Vérification…", () => reglerGrimmory(r, voirGrimmory));
  const etat = (b, v, c, t) => { v.voyant.className = "voyant " + c; b.dire(t, c === "ko" ? "ko" : ""); };
  const voirQbit = () => r.qbit.url ? api("tester/qbit", "POST", r.qbit).then(t => etat(qb, eq, t.visible === false ? "ko" : "ok", t.visible === false ? "Dossier introuvable" : "Connecté")).catch(x => etat(qb, eq, "ko", majuscule(x.message))) : etat(qb, eq, "", "À relier");
  const voirGrimmory = () => r.grimmory.url && r.grimmory.mdp ? api("tester/grimmory", "POST", { ...r.grimmory, doux: true }).then(t => { etat(gr, eg, t.manque.length ? "ko" : "ok", t.manque.length ? "Droits insuffisants" : `Relié, ${pluriel(r.bibliotheque, "livre")}`); return t.bibliotheques; }).catch(x => { etat(gr, eg, "ko", majuscule(x.message)); return []; }) : (etat(gr, eg, "", "À relier"), Promise.resolve([]));
  menu.replaceChildren(groupe(null, PARTIES.map(p => portes[p[0]])), groupe("Connexions", qb, gr), groupe("La maison", porteVers("personnes", "Personnes", "Inviter des amis, donner un rôle", () => aller({ vue: "personnes" })), porteVers("porte", "Premiers pas", "Revoir l'installation, étape par étape", () => aller({ vue: "premiers-pas" }))));
  const bibs = voirGrimmory(); voirQbit();
  api("sources").then(l => {
    const sites = l.flatMap(s => s.sites.filter(i => SIMPLES.includes(s.type) ? !s.coupee : i.actif)), ko = sites.filter(i => i.sante && !i.sante.ok), panne = l.find(s => s.erreur);
    portes.sources.dire(panne ? `${panne.nom} ne répond pas` : !sites.length ? "Aucun site : ajoutes-en un" : ko.length ? `${pluriel(sites.length, "site")}, ${ko.length} en panne` : `${pluriel(sites.length, "site")}, tout répond`, !sites.length || panne ? "ko" : "");
  }).catch(x => portes.sources.dire(majuscule(x.message), "ko"));
  if (!partie) return;
  const p = PARTIES.find(x => x[0] === partie), dedans = h("div", { class: "contenu" });
  zone.replaceChildren(h("button", { type: "button", class: "retour", onclick: () => aller({ vue: "reglages" }) }, icone("gauche"), "Réglages"), ...(p[3] ? [h("h2", { class: "partie-nom" }, p[1])] : []), dedans);
  p[3] ? p[3](r, dedans, bibs) : sources(dedans, () => j === S.jeton);
}
S.vues.reglages = vueReglages;
