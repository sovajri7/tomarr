import { LANGUES, S, h, api, num, image, icone, tirages, aller, majuscule, annoncer, partout, teinteDe, lire, mesure, lettre, unites, pourquoi, niveler, signataires, obi } from "./outils.js";
import { demander } from "./demander.js";
import { gestes } from "./envies.js";

/* ---------- une couverture ---------- */
const prevues = new Map();  // survoler un livre prépare déjà sa fiche
let survol = null;
function prevoir(o) {
  if (prevues.has(o.id) || o.libre) return;
  const p = api("fiche", "POST", { oeuvre: o, rapide: true }); p.catch(() => prevues.delete(o.id));
  prevues.set(o.id, p); setTimeout(() => prevues.delete(o.id), 60000);
}
export const prevue = o => { const p = prevues.get(o.id); prevues.delete(o.id); return p; };
export function ouvrir(o, numero, img) {
  document.querySelectorAll("[style*=view-transition-name]").forEach(e => { e.style.viewTransitionName = ""; });
  if (img) img.style.viewTransitionName = "couverture";
  aller({ vue: "fiche", oeuvre: o, numero: o.est_serie ? numero ?? null : o.numero });
}
/* seulement quand ce n'est pas la tienne */
export const etiquetteLangue = l => l && l !== (S.etat.livres || "fr") && LANGUES[l] ? h("span", { class: "langue" }, LANGUES[l]) : null;
/* la part déjà lue, en bas de la couverture */
export const avanceDe = p => h("span", { class: "avance", role: "img", "aria-label": `${Math.round(p)} % lus` }, h("i", { style: `width:${Math.max(3, Math.min(100, p))}%` }));
/* le mot de trop du bandeau : il s'efface sur une carte étroite, et plus tôt quand il est long */
const estLong = nom => nom.length > 26 || /\S{13}/.test(nom);  // trois lignes un peu plus petites, plutôt qu'un nom coupé
export const nomEntier = nom => h("b", { class: estLong(nom) ? "long" : null, style: `--mot:${Math.max(...nom.split(/\s+/).map(m => m.length))}`, translate: "no" }, nom);  // le mot le plus long décide de la taille : il tient toujours sur sa ligne
export const deTrop = (t, plus) => h("span", { class: "long" + (plus === true ? " tres" : plus ? " " + plus : "") }, t);
/* une bande de papier autour de la couverture, comme sur les mangas neufs : elle dit ce que tu en as, et rien quand tu n'en as rien */
export function bande(o) {
  const n = (o.possede || 0) + (o.depose || 0);
  const [c, t] = o.complet && !o.possede && o.depose ? ["attend", S.etat?.grimmory ? "En rangement" : "À finaliser"] : o.complet ? ["tout", o.est_serie && o.possede > 1 ? [deTrop("Tu as les ", !!o.chapitres || o.possede > 99), `${o.possede} ${o.chapitres ? "chapitres" : "tomes"}`] : "Tu l'as"]
    : o.est_serie && n ? ["partie", o.reste ? `${n} sur ${n + o.reste}` : `Tu en as ${n}`] : n ? ["tout", "Tu l'as"] : o.demande ? ["demande", o.demande.accord ? "En attente" : o.demande.suivre ? "Suivie" : "Demandé"] : [];
  return c ? obi(c, t, o.reste && `Il t'en manque ${o.reste}`) : null;
}
/* la couverture reste en place, seuls les boutons changent : la retirer pour la remettre fait clignoter Safari */
export function refaire(e, garde, ...suite) {
  const tenait = e.contains(document.activeElement) && !garde.contains(document.activeElement);
  if (garde.parentNode !== e) e.replaceChildren(garde); while (garde.nextSibling) garde.nextSibling.remove();
  e.append(...suite); if (tenait) e.querySelector(".plus,.bouton,.ouvrir")?.focus({ preventScroll: true });
}
export function livre(o, numero, idee) {
  const dos = h("span", { class: "dos" }, image(o.image, o.court || o.titre, false, "petite", o.auteurs[0]), etiquetteLangue(o.langue)), audio = o.genre === "audio", e = h("div", { class: "livre" + (audio ? " carre" : ""), "data-g": o.genre });
  const qui = o.manque ? "Manque " + tirages(o.manque) : o.comme ? `comme ${o.comme}` : o.autour ? `autour de ${o.autour}` : audio && o.lecteurs?.length ? `lu par ${o.lecteurs[0]}` : signataires(o.auteurs);
  const ouvre = h("button", { type: "button", class: "ouvrir", onclick: () => o.vers ? o.vers() : ouvrir(o, numero, dos.querySelector("img")) }, dos, h("span", { class: "nom" }, o.court || o.titre), h("span", { class: "qui" }, majuscule(qui) || " "), o.raison && h("span", { class: "raison" }, pourquoi(o.raison)));
  const plus = () => {
    const d = o.demande, nom = d ? (d.suivre ? "Suivie, modifier" : "Demandé, modifier") : "Ajouter aux demandes";
    return h("button", { type: "button", class: "plus" + (d ? " fait" : ""), title: nom, "aria-label": `${nom} : ${o.titre}`, onclick: () => demander(o, { numero, apres: () => { prevues.delete(o.id); e.maj(); } }) }, icone(d ? (d.suivre ? "cloche" : "coche") : "plus"));
  };
  const non = idee && h("button", { type: "button", class: "refuser", title: "Ne plus me le proposer", "aria-label": `Ne plus me proposer ${o.titre}`, onclick: () => pasPourMoi(o, e) }, icone("croix"));
  e.o = o;
  e.maj = () => {
    dos.querySelector(".obi")?.remove(); const i = bande(o); if (i) dos.append(i);
    e.classList.toggle("complet", !!o.complet);
    refaire(e, ouvre, ...(o.complet && !o.demande?.suivre ? [] : [plus()]), ...(o.libre ? [] : [gestes({ o }, idee && !o.demande ? non : null)]));  // quand tu as tout, il n'y a rien à demander
  };
  e.addEventListener("pointerenter", v => { if (v.pointerType === "mouse") { clearTimeout(survol); survol = setTimeout(() => prevoir(o), 280); } });
  e.addEventListener("pointerleave", () => clearTimeout(survol));
  e.maj();
  return e;
}

/* ---------- « non » : dit une fois, retenu pour toujours ---------- */
export const ecarter = (sorte, genre, nom, oui = true) => api("ecarter", "POST", { sorte, genre, nom, oui });
const refusees = new Set(), cleIdee = o => ({ audio: "audio", livre: "livre" }[o.genre] || "dessin") + "|" + (o.serie || o.titre).toLowerCase();
export const voulue = o => !refusees.has(cleIdee(o));  // les listes déjà lues restent en mémoire : ce que tu viens d'écarter n'y revient pas
export async function pasPourMoi(o, e) {
  const nom = o.serie || o.titre; refusees.add(cleIdee(o));
  if (!e) partout(x => x.o && x.querySelector(".refuser") && !voulue(x.o) && x.remove());
  const suivante = e?.nextSibling, ou = e?.parentNode; e?.remove();
  try { await ecarter("idee", o.genre, nom); annoncer(`${nom} ne te sera plus proposé`, false, ["Annuler", async () => { await ecarter("idee", o.genre, nom, false); refusees.delete(cleIdee(o)); ou?.insertBefore(e, suivante?.isConnected ? suivante : null); }]); } catch (x) { annoncer(majuscule(x.message), true); if (e) ou?.prepend(e); }
}

/* ---------- à lire : la carte a la couleur de sa couverture, un clic ouvre le livre, et le petit bouton mène à sa fiche ---------- */
export function lecture(x) {
  const tome = x.serie && x.numero !== null, neuf = x.avance === undefined, l = x.nums || [], suite = l.length > 1;
  const nom = tome ? `${x.serie}, tome ${num(x.numero)}` : x.titre, ouvre = () => suite ? aller({ vue: "serie", dessin: x.dessin, nom: x.cle }) : lire(x.lire, x.genre);
  const e = h("div", { class: "lecture" + (neuf ? " neuve" : "") }, h("span", { class: "vignette" }, image(x.image, x.titre, true, "petite", x.auteur)),
    h("div", { class: "lecture-dit" }, h("button", { type: "button", class: "lecture-ouvre", onclick: ouvre, "aria-label": `${x.genre === "audio" ? "Écouter" : "Lire"} ${nom}` }, nomEntier(tome ? x.serie : x.titre)), h("span", {}, tome ? suite ? tirages(l, lettre(x.titre)) : `${mesure(x.titre)} ${num(x.numero)}` : x.auteur), neuf ? h("em", {}, !x.frais ? (suite ? unites(l.length, x.titre) : "Pas encore lu") : suite ? `${l.length} nouveaux ${mesure(x.titre).toLowerCase()}s` : "Nouveau") : x.suite ? h("em", {}, "La suite") : h("span", { class: "avancement" }, h("span", { class: "avance" }, h("i", { style: `width:${Math.max(3, x.avance)}%` })), x.avance ? `${x.avance} %` : "Commencé"),
      !suite && h("button", { type: "button", class: "lecture-fiche", "aria-label": `Voir la fiche de ${nom}`, onclick: () => aller({ vue: "livre", id: x.id }) }, "Voir la fiche")));
  teinteDe(x.image).then(c => { if (c) { e.style.setProperty("--ct", c.t.toFixed(1)); e.style.setProperty("--ck", c.k.toFixed(3)); } });
  return e;
}

/* ---------- une œuvre de la bibliothèque, telle que l'accueil la reçoit : {id, titre, serie, numero, cle, dessin, tomes, raison} ---------- */
export const cibleDe = x => x.tomes > 1 ? { s: { k: `${x.dessin}|${x.cle}`, nom: x.serie || x.titre } } : { x };  // ce que visent le cœur et le signet
export const versFiche = x => x.tomes > 1 ? aller({ vue: "serie", dessin: x.dessin, nom: x.cle }) : aller({ vue: "livre", id: x.id });
export const lireVite = (id, genre, nom) => h("button", { type: "button", class: "plus lire", title: nom, "aria-label": nom, onclick: () => lire(id, genre) }, icone(genre === "audio" ? "ecouter" : "lecture"));
export function deChezToi(x) {
  const nom = x.serie || x.titre, cible = cibleDe(x), e = h("div", { class: "livre" + (x.genre === "audio" ? " carre" : ""), "data-g": x.genre }); let g = gestes(cible);
  e.append(h("button", { type: "button", class: "ouvrir", onclick: () => versFiche(x) }, h("span", { class: "dos" }, image(x.image, nom, false, "petite", x.auteur)), h("span", { class: "nom" }, nom), h("span", { class: "qui" }, x.tomes > 1 ? unites(x.tomes, x.titre) : signataires(x.auteur) || " "), x.raison && h("span", { class: "raison" }, pourquoi(x.raison))), lireVite(x.lire, x.genre, `${x.genre === "audio" ? "Écouter" : "Lire"} ${nom}`), g);
  e.maj = () => { const n = gestes(cible); g.replaceWith(n); g = n; }; return e;
}

/* ---------- un mur de couvertures : rien ne dépasse, rien ne défile de côté ---------- */
export const mur = (cartes = [], carres) => niveler(h("div", { class: "mur" + (carres ? " carres" : "") }, cartes));
export { attente } from "./etal.js";

/* ---------- la tranche de chaque tome : pleine quand tu l'as, vide quand il manque ---------- */
export function tranches(s, clic) {
  const eus = new Set(s.eus), manque = new Set(s.manque || []), l = [...new Set([...s.eus, ...(s.manque || [])])].sort((a, b) => a - b);
  return h("div", { class: "tranches", role: "group", "aria-label": manque.size ? `Il manque ${tirages([...manque])}` : `${eus.size} tomes` }, l.map((n, k) => {
    const c = (manque.has(n) ? "vide" : "") + (k && n % 10 === 1 ? " dizaine" : ""), t = `Tome ${num(n)}${manque.has(n) ? ", il te manque" : ""}`;
    return manque.has(n) && clic ? h("button", { type: "button", class: c, title: t, "aria-label": `Demander le tome ${num(n)}`, onclick: () => clic(n) }) : s.tomes?.[n] ? h("button", { type: "button", class: c, title: `Lire le tome ${num(n)}`, "aria-label": `Lire le tome ${num(n)}`, onclick: () => lire(s.tomes[n], s.genre) }) : h("i", { class: c, title: t });
  }));
}
