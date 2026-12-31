import { S, h, api, icone, annoncer, majuscule, partout, aller } from "./outils.js";

/* ---------- ce que j'aime, ce que je veux lire. Une cible est une œuvre du catalogue {o}, une série de la bibliothèque {s} ou un livre rangé {x} ---------- */
let E = null, attente = null, apres = null; const quand = { change: [] };
export const oublierEnvies = () => { E = null; };
export const suivreEnvies = f => quand.change.push(f);  // le calendrier et les suggestions dépendent des goûts
export function lireEnvies(neuf) {
  if (E && !neuf) return Promise.resolve(E);
  if (neuf && attente) return apres ||= attente.catch(() => {}).then(() => { apres = null; return chercher(); });  // celle qui est déjà partie ne connaît pas ton dernier geste
  return attente || chercher();
}
const chercher = () => attente = api("envies").then(r => { E = { l: r.envies, series: new Map(r.envies.filter(x => x.serie).map(x => [x.serie, x])), livres: new Map(r.envies.filter(x => x.livre).map(x => [x.livre, x])) }; return E; }).finally(() => { attente = null; });
export const envies = () => E?.l || [];
export const envieDe = ({ o, s, x }) => (o ? o : s ? E?.series.get(s.k) : E?.series.get(x.s?.k || (x.cle && x.numero !== null ? `${x.dessin}|${x.cle}` : "")) || E?.livres.get(x.id)) || {};  // une série dont on n'a qu'un tome s'affiche comme un livre seul
const nomDe = ({ o, s, x }) => o ? o.serie || o.titre : s ? s.nom : x.s?.nom || x.titre;
const DITS = { aime: ["Tu aimes", "Tu n'aimes plus"], liste: ["Dans « À lire »", "Retiré de « À lire »"] };
export const corpsDe = cible => cible.o ? { oeuvre: { ...cible.o, demande: undefined } } : cible.s ? { serie: cible.s.k } : { livre: cible.x.id };
export async function basculer(cible, sorte, muet) {
  const oui = !envieDe(cible)[sorte], corps = corpsDe(cible);
  const r = await api("envie", "PUT", { ...corps, [sorte]: oui });
  if (cible.o) { const c = JSON.stringify([cible.o.genre, cible.o.serie || cible.o.titre]); Object.assign(cible.o, r); partout(e => { if (e.o && JSON.stringify([e.o.genre, e.o.serie || e.o.titre]) === c) Object.assign(e.o, r); }); }
  await lireEnvies(true); partout(e => e.maj?.()); quand.change.forEach(f => f());
  if (!muet) annoncer(sorte === "aime" ? `${DITS.aime[+!oui]} ${nomDe(cible)}` : `${nomDe(cible)} : ${DITS.liste[+!oui].replace(/^./, c => c.toLowerCase())}`, false, ["Annuler", () => basculer(cible, sorte, true).then(() => cible.apres?.())]);
  return r;
}
const bouton = (cible, sorte, classe, plein) => {
  const oui = !!envieDe(cible)[sorte], nom = sorte === "aime" ? (oui ? "Je n'aime plus" : "J'aime") : oui ? "Retirer de « À lire »" : "Ajouter à « À lire »";
  return h("button", { type: "button", class: `${classe} ${sorte}`, "aria-pressed": String(oui), title: plein ? null : nom, "aria-label": `${nom} : ${nomDe(cible)}`, onclick: async ev => {
    const b = ev.currentTarget; ev.stopPropagation(); b.disabled = true;
    try { await basculer(cible, sorte); cible.apres?.(); } catch (y) { annoncer(majuscule(y.message), true); } b.disabled = false;
  } }, icone(sorte === "aime" ? "coeur" : "signet"), plein && (sorte === "aime" ? "J'aime" : "À lire"));
};
/* sur une couverture : une petite colonne, visible au survol, et ce qui est déjà choisi reste affiché */
export const gestes = (cible, non) => h("div", { class: "gestes" }, non, bouton(cible, "aime", "geste"), bouton(cible, "liste", "geste"));
/* sur une page : deux vrais boutons côte à côte */
export const duo = (cible, apres) => h("div", { class: "duo" }, bouton({ ...cible, apres }, "aime", "bouton doux", true), bouton({ ...cible, apres }, "liste", "bouton doux", true));
/* sur une ligne du calendrier */
export const ronds = (cible, apres) => [bouton({ ...cible, apres }, "aime", "rond"), bouton({ ...cible, apres }, "liste", "rond")];
export const voirListe = sorte => aller({ vue: "liste", sorte });
