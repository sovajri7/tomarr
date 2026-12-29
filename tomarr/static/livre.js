import { S, NOMS, h, api, annoncer, majuscule, icone, image, fenetre, cadre, couleur, teindre, teinteDe, retour, aller, lire, num, mesure, pluriel, dateFr, taille, modere, admin, chezGrimmory } from "./outils.js";
import { lireBiblio, lireLectures, biblio, etatDe, poserEtat, etageres, poserEtageres, oublierBiblio, allerSerie } from "./biblio.js";
import { formulaire, champ } from "./compte.js";
import { avanceDe } from "./cartes.js";
import { duo } from "./envies.js";
import { changerCouverture, changerIdentite } from "./identite.js";
import { envoyer } from "./liseuses.js";
import { boutonHors } from "./hors.js";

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
  const id = e.id, titre = h("div"), actions = h("div", { class: "pied" }), face = h("div", { class: "face" }), recit = h("div", { class: "recit" }), bas = h("section", { class: "bloc details" });
  const j = cadre("livre", h("div", { class: "page" }, retour(), h("article", { class: "fiche" }, h("div", { class: "cote" }, face, actions), h("div", { class: "propos" }, titre, recit, bas)))), vivant = () => j === S.jeton;
  let x = biblio()?.par.get(id), plus = null; if (x) { couleur(x.genre); peindre(); } else couleur(null);
  Promise.all([lireBiblio(), lireLectures()]).then(() => { if (vivant() && !x && (x = biblio()?.par.get(id))) peindre(); }).catch(() => {});
  try { plus = await api("livre/" + id); } catch (y) { if (vivant()) { if (!x) bas.replaceChildren(h("p", { class: "dit ko" }, majuscule(y.message))); else annoncer(majuscule(y.message), true); } return; }
  if (!vivant()) return;
  poserEtat([id], { statut: plus.statut, part: plus.part, note: plus.note }); peindre();
  async function relire() { plus = await api("livre/" + id); await lireBiblio(true); x = biblio()?.par.get(id) || x; if (vivant()) { face.replaceChildren(); peindre(); } }
  function peindre() {
    const d = plus || x, genre = d.genre, audio = genre === "audio", serie = plus ? plus.serie : x?.s?.nom, etat = etatDe(id), auteurs = plus ? plus.auteurs : [x.auteur].filter(Boolean), la = x?.s ? x.s.livres : [], rang = la.findIndex(y => y.id === id), lisible = plus ? !!plus.lit : x?.lisible;
    if (!face.querySelector("img,.sans-image")) { face.prepend(image(d.image, serie ? `${serie} ${num(d.numero)}` : d.titre, true, "grande", auteurs[0])); face.classList.toggle("carree", audio); teinteDe(d.image).then(c => { if (c && vivant()) teindre(c); }); }
    if (plus && admin() && !face.querySelector(".changer")) face.append(h("button", { type: "button", class: "changer", onclick: () => changerCouverture(plus, relire) }, icone("appareil"), "Changer la couverture"));
    face.querySelector(".avance")?.remove(); face.querySelector(".lu")?.remove(); if (etat.statut === "lu") face.append(h("i", { class: "lu", title: "Lu" }, icone("coche"))); else if (etat.part > 0) face.append(avanceDe(etat.part));
    const propre = serie && d.titre && !d.titre.toLowerCase().startsWith(serie.toLowerCase()) ? d.titre : "";
    titre.replaceChildren(h("h1", {}, serie ? serie : d.titre), h("p", { class: "auteurs" }, serie && h("button", { type: "button", class: "lien-auteur", onclick: () => x?.s && allerSerie(x.s) }, `${mesure(d.titre)} ${num(d.numero)}`), serie && propre && ` : ${propre}`, serie && auteurs.length > 0 && ", ", auteurs.length > 0 && `par ${auteurs.slice(0, 3).join(", ")}`),
      h("p", { class: "faits" }, plus?.avis > 0 && h("span", { class: "note-de" }, icone("etoile"), num(plus.avis)), [NOMS[genre], plus?.editeur, plus?.date && plus.date.slice(0, 4), plus?.pages && pluriel(plus.pages, "page"), plus?.voix && `lu par ${plus.voix}`, etat.statut === "lu" ? "lu" : etat.part > 0 && `${Math.round(etat.part)} % lus`].filter(Boolean).join(", ")));
    const agir = f => async ev => { const b = ev.currentTarget; b.disabled = true; try { await f(); if (vivant()) peindre(); } catch (y) { annoncer(majuscule(y.message), true); } b.disabled = false; };
    const avant = la.slice(0, rang + 1).filter(y => etatDe(y.id).statut !== "lu").map(y => y.id), rangs = etageres().filter(t => t.livres.includes(id));
    actions.replaceChildren(...[
      lisible ? h("button", { type: "button", class: "bouton", onclick: () => lire(id, genre) }, icone(audio ? "ecouter" : "lecture"), etat.part > 0 && etat.statut !== "lu" ? `Reprendre à ${Math.round(etat.part)} %` : audio ? "Écouter" : etat.statut === "lu" ? "Relire" : "Lire") : plus && h("p", { class: "note" }, `Le format ${FORMATS[plus.format] || plus.format.toUpperCase()} ne se lit pas ici, mais tu peux enregistrer le fichier.`),
      lisible && poche(d, genre, serie),
      h("button", { type: "button", class: "bouton doux" + (etat.statut === "lu" ? " oui" : ""), "aria-pressed": String(etat.statut === "lu"), onclick: agir(() => marquer([id], etat.statut === "lu" ? "nonlu" : "lu")) }, icone("coche"), etat.statut === "lu" ? "Lu" : "Marquer comme lu"),
      h("button", { type: "button", class: "bouton doux", onclick: () => choisirEtageres([id], serie ? `${serie}, ${mesure(d.titre).toLowerCase()} ${num(d.numero)}` : d.titre, () => vivant() && peindre()) }, icone("collection"), rangs.length ? rangs.map(t => t.nom).join(", ") : "Étagères"),
      !audio && h("button", { type: "button", class: "bouton doux", onclick: agir(() => envoyer([id], serie ? `${serie}, ${mesure(d.titre).toLowerCase()} ${num(d.numero)}` : d.titre)) }, icone("liseuse"), "Envoyer sur ma liseuse"),
      duo({ x: x || { id, titre: d.titre, s: null } }, () => vivant() && peindre()),
      etoiles(etat.note, async v => { await api(`livre/${id}/note`, "PUT", { note: v }); poserEtat([id], { note: v || null }); }),
      etat.part > 0 && etat.statut !== "lu" && h("button", { type: "button", class: "lien", onclick: agir(async () => { await marquer([id], "nonlu"); annoncer("La lecture repartira du début"); }) }, "Recommencer du début"),
      avant.length > 1 && h("button", { type: "button", class: "lien", onclick: agir(async () => { await marquer(avant, "lu"); annoncer(`Les tomes jusqu'au ${num(d.numero)} sont lus`); }) }, "Tout marquer lu jusqu'ici")].filter(Boolean));
    if (!plus) return;
    const texte = h("p", { class: "resume court" }, plus.resume), suite = h("button", { type: "button", class: "lien", hidden: true, onclick: () => { texte.classList.toggle("court"); suite.textContent = texte.classList.contains("court") ? "Lire la suite" : "Réduire"; } }, "Lire la suite");
    recit.replaceChildren(...(plus.resume ? [texte, suite] : [])); requestAnimationFrame(() => { suite.hidden = texte.scrollHeight <= texte.clientHeight + 4; });
    const autre = (y, t, i) => y && h("button", { type: "button", class: "voisin", onclick: () => aller({ vue: "livre", id: y.id }) }, h("span", { class: "vignette" }, image(y.image, num(y.numero))), h("span", {}, h("small", {}, t), h("b", {}, `${mesure(y.titre || d.titre)} ${num(y.numero)}`)), icone(i));
    const infos = [["Format", `${FORMATS[plus.format] || plus.format.toUpperCase()}, ${taille((plus.poids || 0) * 1000)}`], ["Parution", plus.date && /^\d{4}-\d\d-\d\d$/.test(plus.date) && !plus.date.endsWith("-01-01") ? dateFr(plus.date) : plus.date?.slice(0, 4)], ["Genres", plus.genres?.slice(0, 6).join(", ")], ["ISBN", plus.isbn]].filter(i => i[1]);
    let arme = 0; const jeter = admin() && h("button", { type: "button", class: "lien ko", onclick: async () => { if (!arme) { arme = 1; jeter.textContent = "Supprimer aussi le fichier, pour de bon ?"; setTimeout(() => { arme = 0; jeter.textContent = "Supprimer ce livre"; }, 5000); return; } jeter.disabled = true; try { await api("livre/" + id, "DELETE"); oublierBiblio(); annoncer(`${serie ? `${serie}, tome ${num(d.numero)}` : d.titre} supprimé`); history.length > 1 ? history.back() : aller({ vue: "collection" }); } catch (y) { annoncer(majuscule(y.message), true); jeter.disabled = false; } } }, "Supprimer ce livre");
    /* le fichier est un autre livre, ou un faux : un clic, puis un autre pour confirmer */
    let vise = 0; const faux = plus.recu && h("button", { type: "button", class: "lien ko", onclick: async () => { if (!vise) { vise = 1; faux.textContent = "Le supprimer et en chercher un autre ?"; setTimeout(() => { vise = 0; faux.textContent = "Ce n'est pas le bon livre"; }, 5000); return; } faux.disabled = true; try { const r = await api(`livre/${id}/mauvais`, "POST"); oublierBiblio(); annoncer(r.cherche ? "Supprimé. Tomarr en cherche un autre, et ne reprendra pas celui-là." : "Supprimé, il ne reviendra pas."); history.length > 1 ? history.back() : aller({ vue: "collection" }); } catch (y) { annoncer(majuscule(y.message), true); faux.disabled = false; } } }, "Ce n'est pas le bon livre");
    bas.replaceChildren(...[rang >= 0 && la.length > 1 && h("div", { class: "voisins" }, autre(la[rang - 1], "Avant", "gauche") || h("span"), autre(la[rang + 1], "Ensuite", "droite") || h("span")),
      h("dl", { class: "infos" }, infos.map(([a, b]) => [h("dt", {}, a), h("dd", {}, b)])),
      h("div", { class: "pied" }, admin() && h("button", { type: "button", class: "bouton doux", onclick: () => changerIdentite(plus, relire) }, icone("loupe"), "Changer l'identification"), modere() && h("button", { type: "button", class: "bouton doux", onclick: () => corriger(plus, relire) }, icone("corriger"), "Corriger la fiche"),
        chezGrimmory("book") && h("a", { class: "lien", href: chezGrimmory("book/" + id), target: "_blank", rel: "noopener" }, "Ouvrir dans Grimmory"), h("a", { class: "lien", href: `/api/livre/${id}/fichier`, download: "", title: "Une copie dans les fichiers de ton appareil" }, "Enregistrer le fichier"), faux, jeter)].filter(Boolean));
  }
  S.ecran.revenir = null;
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
