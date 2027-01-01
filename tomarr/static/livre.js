import { S, NOMS, h, api, annoncer, majuscule, icone, image, vignette, charger, asseoir, fenetre, cadre, couleur, teindre, teinteDe, titrer, lisse, retour, aller, lire, num, mesure, pluriel, dateFr, taille, modere, admin, moi, chezGrimmory, niveler } from "./outils.js";
import { lireBiblio, lireLectures, biblio, etatDe, poserEtat, etageres, mesEtageres, poserEtageres, oublierBiblio, aDemander, allerSerie, chezMoi, oeuvreDe } from "./biblio.js";
import { formulaire, champ } from "./compte.js";
import { avanceDe } from "./cartes.js";
import { duo, envieDe } from "./envies.js";
import { changerCouverture, changerIdentite } from "./identite.js";
import { envoyer } from "./liseuses.js";
import { boutonHors } from "./hors.js";
import { plus as boutonPlus } from "./menu.js";
import { demander } from "./demander.js";
import { luIci } from "./communaute.js";
import { classer } from "./liste.js";
import { auteurs as signatures, alentours, autourDe, montrerTout } from "./autour.js";

/* ---------- lu, pas lu, en pause : un geste, gardé partout ---------- */
export async function marquer(ids, statut) {
  await api("livres/statut", "PUT", { livres: ids, statut });
  poserEtat(ids, { statut: statut === "nonlu" ? "" : statut, quand: Date.now() / 1000, ...(statut === "lu" ? { part: 100 } : statut === "nonlu" ? { part: 0 } : {}) });
}

/* ---------- les étagères ---------- */
export function nouvelleEtagere(t, fini, livres = []) {
  const [n, l] = champ("Nom de l'étagère", t?.nom || "", { large: true, maxlength: "60", placeholder: "À lire cet été" });
  let arme = 0; const enlever = t && h("button", { type: "button", class: "lien ko", onclick: async () => { if (!arme) { arme = 1; enlever.textContent = "Supprimer ? Les livres restent dans la bibliothèque"; setTimeout(() => { arme = 0; enlever.textContent = "Supprimer cette étagère"; }, 4000); return; } try { await api("etageres/" + t.id, "DELETE"); poserEtageres(etageres().filter(x => x.id !== t.id)); d.close(); annoncer(`${t.nom} supprimée`); fini(); } catch (x) { annoncer(majuscule(x.message), true); } } }, "Supprimer cette étagère");
  const d = formulaire(t ? "Cette étagère" : "Nouvelle étagère", null, [l, enlever && h("div", { class: "large" }, enlever)], async () => {
    const nom = n.value.trim(); if (t) { await api("etageres/" + t.id, "PUT", { nom }); poserEtageres(etageres().map(x => x.id === t.id ? { ...x, nom } : x)); fini(t.id); return "Étagère renommée"; }
    const r = await api("etageres", "POST", { nom, livres }); poserEtageres([...etageres(), { id: r.id, nom, livres }]); fini(r.id); return livres.length ? `Rangé sur ${nom}` : "Étagère créée";
  }, t ? "Enregistrer" : "Créer");
}
export async function choisirEtageres(ids, nom, fini) {
  await lireLectures().catch(() => {});
  const d = fenetre("Étagères", { class: "etroite" }), l = h("div", { class: "corps" });
  const peindre = () => l.replaceChildren(...etageres().map(t => {
    const n = ids.filter(i => t.livres.includes(i)).length, i = h("input", { type: "checkbox", checked: n === ids.length, onchange: async () => {
      i.disabled = true; const oui = i.checked;
      try { await api(`etageres/${t.id}/livres`, "PUT", oui ? { ajouter: ids } : { retirer: ids }); poserEtageres(etageres().map(x => x.id === t.id ? { ...x, livres: oui ? [...new Set([...x.livres, ...ids])] : x.livres.filter(y => !ids.includes(y)) } : x)); fini?.(); } catch (x) { i.checked = !oui; annoncer(majuscule(x.message), true); }
      i.disabled = false;
    } }); i.indeterminate = n > 0 && n < ids.length;
    return h("label", { class: "option" }, i, h("span", {}, t.nom, h("small", {}, pluriel(t.livres.length, "livre"))));
  }), etageres().length ? "" : h("p", { class: "dit" }, "Tu n'as pas encore d'étagère. Crées-en une pour garder ce livre de côté."));
  peindre();
  d.append(h("header", {}, h("h2", {}, "Étagères"), h("p", { class: "dit" }, nom)), l, h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "Terminé"), h("button", { type: "button", class: "bouton doux", onclick: () => nouvelleEtagere(null, () => { peindre(); fini?.(); }, ids) }, icone("plus"), "Nouvelle étagère")));
  d.showModal();
}

/* ---------- ma note : cinq étoiles, la même une deuxième fois l'efface ---------- */
function etoiles(valeur, f) {
  const e = h("div", { class: "etoiles", role: "group", "aria-label": "Ma note" });
  const peindre = v => e.replaceChildren(...[1, 2, 3, 4, 5].map(n => h("button", { type: "button", "aria-pressed": String(v >= 2 * n), "aria-label": `${n} sur 5`, title: `${n} sur 5`, onclick: async () => { const w = v === 2 * n ? 0 : 2 * n; peindre(w); try { await f(w); } catch (x) { peindre(v); annoncer(majuscule(x.message), true); } } }, icone("etoile"))));
  peindre(valeur || 0); return e;
}

/* ---------- la page d'un livre ---------- */
const FORMATS = { cbz: "CBZ", cbr: "CBR", epub: "EPUB", pdf: "PDF", m4b: "M4B", mp3: "MP3" };
async function vueLivre(e) {
  let bouton = null; const poche = (d, genre, serie) => bouton ||= boutonHors({ id, titre: d.titre, serie: serie || "", numero: d.numero, genre, image: d.image });  // le même bouton à chaque dessin : il suit son téléchargement
  const id = e.id, titre = h("div"), actions = h("div", { class: "agir" }), face = h("div", { class: "face" }), recit = h("div", { class: "recit" }), bas = h("section", { class: "bloc", hidden: true }), autour = h("div", { class: "autour" });
  const j = cadre("livre", h("div", { class: "page" }, retour(), h("article", { class: "fiche" }, h("div", { class: "cote" }, face), h("div", { class: "propos" }, titre, actions, recit, bas)), autour)), vivant = () => j === S.jeton;
  let x = biblio()?.par.get(id), plus = null, tousVus = false, dernier = ""; const vu = () => JSON.stringify([plus, etatDe(id), envieDe({ x: x || { id } })]);  // tout ce que la page montre
  if (x) { couleur(x.genre, x.image); peindre(); } else couleur(null);
  Promise.all([lireBiblio(), lireLectures()]).then(() => { if (vivant() && !x && (x = biblio()?.par.get(id))) peindre(); }).catch(() => {});
  try { plus = await api("livre/" + id); } catch (y) { if (vivant()) { if (!x) recit.replaceChildren(h("p", { class: "dit ko" }, majuscule(y.message))); else annoncer(majuscule(y.message), true); } return; }
  if (!vivant()) return;
  poserEtat([id], { statut: plus.statut, part: plus.part, note: plus.note }); peindre();
  const entourer = () => alentours(autour, oeuvreDe({ s: x?.s, x: { ...x, titre: plus.titre, genre: plus.genre, auteur: plus.auteurs.join(", ") }, genres: plus.genres, resume: plus.resume }), chezMoi);
  lireBiblio().catch(() => {}).then(() => { if (vivant()) entourer(); });
  /* de retour ici, la page est celle qu'on a quittée : elle ne se redessine que si quelque chose a changé */
  S.ecran.pret = true; S.ecran.revenir = async () => {
    if (!autour.firstChild) entourer(); try { const n = await api("livre/" + id); if (!vivant()) return; plus = n; } catch { return; }
    poserEtat([id], { statut: plus.statut, part: plus.part, note: plus.note }); if (vu() !== dernier) peindre();
  };
  async function relire(garder) {
    plus = await api("livre/" + id); await lireBiblio(true); x = biblio()?.par.get(id) || x;
    if (!vivant()) return S.ecran?.revenir?.();  // déjà ailleurs : la page où l'on est se met à jour
    if (garder !== true) face.replaceChildren(); peindre();
  }
  /* la couverture change sous les yeux, sans redessiner la page ; la dernière demandée gagne */
  let tour = 0; const page = { refaire: relire, relire: () => relire(true).catch(() => {}), montrer: src => {
    const n = ++tour, la = src.startsWith("/api/couverture/");
    charger(la ? vignette(src, "grande") : src).then(i => { if (n !== tour || !vivant()) return; const a = face.querySelector("img,.sans-image"); a ? a.replaceWith(i) : face.prepend(i); asseoir(i); if (la) teinteDe(src).then(c => { if (c && n === tour && vivant()) teindre(c); }); }, () => {});
  } };
  function peindre() {
    if (plus) dernier = vu(); const d = plus || x, genre = d.genre, audio = genre === "audio", serie = plus ? plus.serie : x?.s?.nom, etat = etatDe(id), auteurs = plus ? plus.auteurs : [x.auteur].filter(Boolean), la = x?.s ? x.s.livres : [], rang = la.findIndex(y => y.id === id), lisible = plus ? !!plus.lit : x?.lisible;
    if (!face.querySelector("img,.sans-image")) { face.prepend(image(d.image, serie ? `${serie} ${num(d.numero)}` : d.titre, true, "grande", auteurs[0])); face.classList.toggle("carree", audio); teinteDe(d.image).then(c => { if (c && vivant()) teindre(c); }); }
    if (plus && admin() && !face.querySelector(".changer")) face.append(h("button", { type: "button", class: "changer", onclick: () => changerCouverture(plus, page) }, icone("appareil"), "Changer la couverture"));
    face.querySelector(".avance")?.remove(); face.querySelector(".lu")?.remove(); if (etat.statut === "lu") face.append(h("i", { class: "lu", title: "Lu" }, icone("coche"))); else if (etat.part > 0) face.append(avanceDe(etat.part));
    const propre = serie && d.titre && !d.titre.toLowerCase().startsWith(serie.toLowerCase()) ? d.titre : "";
    titre.replaceChildren(titrer(h("h1", { translate: "no" }, serie ? serie : d.titre)), h("p", { class: "auteurs" }, serie && `${mesure(d.titre)} ${num(d.numero)}`, serie && propre && ` : ${propre}`, serie && auteurs.length > 0 && ", par ", signatures(auteurs, { genre, refs: x?.s?.oeuvre?.refs })),
      h("p", { class: "faits" }, plus?.avis > 0 && h("span", { class: "note-de" }, icone("etoile"), num(plus.avis)), [NOMS[genre], plus?.date && plus.date.slice(0, 4), plus?.pages && pluriel(plus.pages, "page"), plus?.voix && `lu par ${plus.voix}`, etat.statut === "lu" ? "lu" : etat.part > 0 && `${Math.round(etat.part)} % lus`].filter(Boolean).join(", ")), ...(plus?.ici ? [luIci(plus.ici)] : []));
    const nom = serie ? `${serie}, ${mesure(d.titre).toLowerCase()} ${num(d.numero)}` : d.titre, lu = etat.statut === "lu", entame = etat.part > 0 && !lu;
    const faire = f => async () => { await f(); if (vivant()) peindre(); }, note = () => etoiles(etatDe(id).note, async v => { await api(`livre/${id}/note`, "PUT", { note: v }); poserEtat([id], { note: v || null }); if (vivant()) peindre(); });
    actions.replaceChildren(...[
      lisible ? h("button", { type: "button", class: "bouton", onclick: () => lire(id, genre) }, icone(audio ? "ecouter" : "lecture"), entame ? `Reprendre à ${Math.round(etat.part)} %` : audio ? "Écouter" : lu ? "Relire" : "Lire") : plus && h("p", { class: "note" }, `Le format ${FORMATS[plus.format] || plus.format.toUpperCase()} ne se lit pas ici, mais tu peux enregistrer le fichier.`),
      lisible && poche(d, genre, serie), duo({ x: x || { id, titre: d.titre, s: null } }, () => vivant() && peindre()), boutonPlus(nom, lignes)].filter(Boolean));
    /* le reste du quotidien ; ce qui tient à la maison est un volet plus loin */
    function lignes() {
      const avant = la.slice(0, rang + 1).filter(y => etatDe(y.id).statut !== "lu").map(y => y.id), rangs = etageres().filter(t => t.livres.includes(id)), chez = chezGrimmory("book") && { signe: "livre", nom: "Ouvrir dans Grimmory", href: chezGrimmory("book/" + id) }, tenir = gerer();
      return [!lu && !etat.note && { noeud: h("div", { class: "ma-note" }, h("span", {}, "Ta note"), note()) },
        { signe: "coche", nom: lu ? "Marquer comme non lu" : "Marquer comme lu", f: faire(async () => { await marquer([id], lu ? "nonlu" : "lu"); annoncer(lu ? "Marqué comme non lu" : "Marqué comme lu"); }) },
        avant.length > 1 && { signe: "coche", nom: "Tout marquer lu jusqu'ici", detail: "Celui-ci et tous ceux d'avant", f: faire(async () => { await marquer(avant, "lu"); annoncer(`Tout est lu jusqu'au ${num(d.numero)}`); }) },
        entame && { signe: "recharger", nom: "Recommencer du début", f: faire(async () => { await marquer([id], "nonlu"); annoncer("La lecture repartira du début"); }) },
        { signe: "listes", nom: "Ajouter à une liste", f: () => classer({ x: x || { id, titre: d.titre, s: null } }, serie || d.titre) },
        mesEtageres().length > 0 && { signe: "etagere", nom: "Étagères", detail: rangs.map(t => t.nom).join(", ") || "Celles de Grimmory", f: () => choisirEtageres([id], nom, () => vivant() && peindre()) },
        !audio && { signe: "liseuse", nom: "Envoyer sur ma liseuse", f: () => envoyer([id], nom) },
        plus && { signe: "disque", nom: "Enregistrer le fichier", detail: `${FORMATS[plus.format] || plus.format.toUpperCase()}, ${taille((plus.poids || 0) * 1000)}, à garder hors de Tomarr`, href: `/api/livre/${id}/fichier`, download: "" },
        plus && moi().public && { signe: "foule", nom: plus.discret ? "Montrer dans la communauté" : "Cacher de la communauté", f: async () => { await api("communaute/cacher", "PUT", { livre: id, oui: !plus.discret }); plus.discret = !plus.discret; annoncer(plus.discret ? `${serie || d.titre} ne se voit plus` : `${serie || d.titre} se voit de nouveau`); } },
        !tenir.length && chez, tenir.length > 0 && { signe: "reglages", nom: "Gérer ce livre", detail: "Couverture, fiche, suppression", volet: [...tenir.slice(0, 3), chez, ...tenir.slice(3)] }];
    }
    function gerer() {
      if (!plus || !modere()) return [];
      const partir = async (mot, f) => { const m = await f(); S.ecran.pret = false; oublierBiblio(); annoncer(mot || m); history.length > 1 ? history.back() : aller({ vue: "collection" }); };
      return [admin() && { signe: "appareil", nom: "Changer la couverture", f: () => changerCouverture(plus, page) }, admin() && { signe: "loupe", nom: "Changer l'identification", detail: "Quand Tomarr l'a pris pour un autre", f: () => changerIdentite(plus, page) }, { signe: "corriger", nom: "Corriger la fiche", detail: "Titre, série, auteur, résumé", f: () => corriger(plus, relire) },
        plus.recu && { signe: "croix", nom: "Ce n'est pas le bon livre", detail: "Il ne reviendra pas, un autre est cherché", sur: "Le supprimer et en chercher un autre ?", f: () => partir("", async () => (await api(`livre/${id}/mauvais`, "POST")).cherche ? "Supprimé. Tomarr en cherche un autre, et ne reprendra pas celui-là." : "Supprimé, il ne reviendra pas.") },
        admin() && { signe: "corbeille", nom: "Supprimer ce livre", sur: "Supprimer aussi le fichier, pour de bon ?", f: () => partir(`${nom} supprimé`, () => api("livre/" + id, "DELETE")) }].filter(Boolean);
    }
    if (!plus) return;
    const long = !!recit.querySelector(".resume:not(.court)"), texte = h("p", { class: "resume" + (long ? "" : " court") }, lisse(plus.resume)), suite = h("button", { type: "button", class: "lien", hidden: !long, onclick: () => { texte.classList.toggle("court"); suite.textContent = texte.classList.contains("court") ? "Lire la suite" : "Réduire"; } }, long ? "Réduire" : "Lire la suite");
    recit.replaceChildren(...(plus.resume ? [texte, suite] : [])); requestAnimationFrame(() => { suite.hidden = !long && texte.scrollHeight <= texte.clientHeight + 4; });
    const infos = [["Éditeur", plus.editeur], ["Parution", plus.date && /^\d{4}-\d\d-\d\d$/.test(plus.date) && !plus.date.endsWith("-01-01") ? dateFr(plus.date) : plus.date?.slice(0, 4)], ["Genres", plus.genres?.slice(0, 6).join(", ")], ["ISBN", plus.isbn], ["Fichier", `${FORMATS[plus.format] || plus.format.toUpperCase()}, ${taille((plus.poids || 0) * 1000)}`], ["Demandé par", !moi().seul && plus.demandeurs?.join(", ")]].filter(i => i[1]), ouvert = recit.querySelector("details")?.open;
    recit.append(...[h("details", { class: "pli", open: !!ouvert }, h("summary", {}, "Détails"), h("dl", { class: "infos" }, infos.map(([a, b]) => [h("dt", {}, a), h("dd", {}, b)]))), (lu || etat.note > 0) && h("div", { class: "ma-note" }, h("span", {}, "Ta note"), note())].filter(Boolean));
    peindreTomes();
  }
  /* toute la série sous les yeux : celui que l'on regarde, ceux que l'on a lus, ceux qui manquent */
  function peindreTomes() {
    const s = x?.s; bas.hidden = !s; if (!s) return;
    const mot = mesure(x.titre).toLowerCase(), manque = s.oeuvre ? s.manque || [] : [], reste = aDemander(s), l = [...s.livres.map(y => [y.numero, y]), ...manque.filter(n => !s.livres.some(y => y.numero === n)).map(n => [n, null])].sort((a, b) => a[0] - b[0]), lus = s.livres.filter(y => etatDe(y.id).statut === "lu").length;
    const { debut, fin, court } = autourDe(bas, l.length, l.findIndex(y => y[1]?.id === id), tousVus, { avant: false }), dire = [lus > 0 && (lus === s.livres.length ? "tous lus" : `${lus} lu${lus > 1 ? "s" : ""}`), manque.length > 0 && (manque.length > 1 ? `il en manque ${manque.length}` : `il manque le ${num(manque[0])}`) + (!reste.length ? ", déjà demandé" + (manque.length > 1 ? "s" : "") : "")].filter(Boolean).join(", ");
    const carte = ([n, y]) => { const e = y && etatDe(y.id), ici = y?.id === id, nom = `${majuscule(mot)} ${num(n)}`;
      return h("button", { type: "button", class: "tome" + (y ? " eu" : !reste.includes(n) ? " voulu" : ""), "aria-pressed": String(ici), "aria-label": nom + (ici ? ", celui-ci" : !y ? (reste.includes(n) ? ", à demander" : ", demandé") : e.statut === "lu" ? ", lu" : ""), title: y ? nom : reste.includes(n) ? `Demander le ${mot} ${num(n)}` : `${nom}, demandé`, onclick: () => ici ? scrollTo({ top: 0, behavior: "smooth" }) : y ? aller({ vue: "livre", id: y.id }, true) : demander(s.oeuvre, { numero: n, apres: relire }) },
        h("span", { class: "dos" }, y ? image(y.image, num(n)) : h("span", { class: "trou" }, icone(reste.includes(n) ? "plus" : "coche")), y && (e.statut === "lu" ? h("i", { class: "lu" }, icone("coche")) : e.part > 0 && avanceDe(e.part))), h("b", {}, num(n))); };
    bas.replaceChildren(h("div", { class: "bloc-tete" }, h("h2", {}, pluriel(s.livres.length, mot)), dire && h("span", { class: "dit" }, dire), h("button", { type: "button", class: "lien", onclick: () => allerSerie(s) }, "Voir la série")), niveler(h("div", { class: "tomes" + (manque.length ? " partiel" : "") + (s.genre === "audio" ? " carres" : "") }, l.slice(debut, fin).map(carte))), ...(court ? [montrerTout(`Montrer les ${pluriel(l.length, mot)}`, () => { tousVus = true; peindreTomes(); })] : []));
  }
}
function corriger(d, fini) {
  const c = { titre: champ("Titre", d.titre, { large: true }), serie: champ("Série", d.serie || ""), numero: champ("Tome", d.numero ?? "", { inputmode: "decimal" }), auteurs: champ("Auteurs", d.auteurs.join(", "), { large: true }, "Séparés par des virgules."), editeur: champ("Éditeur", d.editeur), date: champ("Parution", d.date, { placeholder: "2024 ou 2024-05-31" }), isbn: champ("ISBN", d.isbn, { inputmode: "numeric" }), langue: champ("Langue", d.langue, { placeholder: "fr" }), genres: champ("Genres", (d.genres || []).join(", "), { large: true }) };
  const resume = h("textarea", { class: "champ", rows: "6" }); resume.value = d.resume || "";
  formulaire("Corriger la fiche", "Le fichier ne change pas, seulement ce que l'on en dit.", [...Object.values(c).map(x => x[1]), h("label", { class: "large" }, "Résumé", resume)], async () => {
    const v = {}, avant = { titre: d.titre, serie: d.serie || "", numero: d.numero ?? "", auteurs: d.auteurs.join(", "), editeur: d.editeur, date: d.date, isbn: d.isbn, langue: d.langue, genres: (d.genres || []).join(", ") };
    for (const [k, [i]] of Object.entries(c)) if (i.value.trim() !== String(avant[k] ?? "").trim()) v[k] = i.value.trim(); if (resume.value.trim() !== (d.resume || "").trim()) v.resume = resume.value.trim();
    if (!Object.keys(v).length) return "Rien n'a changé"; await api("livre/" + d.id, "PATCH", v); await fini(); return "Fiche corrigée";
  }, "Enregistrer");
}
S.vues.livre = vueLivre;
