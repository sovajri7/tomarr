import { S, NOMS, PARLEES, parlee, laLangue, deLangue, h, api, annoncer, majuscule, minuscule, image, visage, icone, jours, pluriel, taille, dateFr, tirages, cadre, aller, fenetre, num, couleur, modere, admin, moi, lire as ouvrirLivre, pastille, fixe } from "./outils.js";
import { suivre } from "./telechargements.js";
import { prendreLien } from "./lien.js";
import { deposer } from "./deposer.js";
import { ouvrirPlus } from "./menu.js";
import { segments } from "./compte.js";
import { comparer } from "./comparer.js";

/* ---------- demandes : ce qui t'attend, ce qui arrive, ce qui se cherche, ce que tu suis ---------- */
const ETAPES = ["Demandé", "Trouvé", "Téléchargé", "Rangé"];
const PRIORITES = [["2", "Haute"], ["1", "Normale"], ["0", "Basse"]], dite = d => d.priorite !== 1 && h("span", { class: "priorite" }, d.priorite > 1 ? "Priorité haute" : "Priorité basse");
let donnees = null, bloc = tableau(), choisi = "";  // `choisi` : la personne dont on regarde les demandes

/* ---------- un geste se voit tout de suite ---------- */
/* L'écran applique ta réponse sans attendre le serveur. Elle reste appliquée aux lectures parties avant que le serveur ne l'ait notée, et se défait s'il la refuse. */
let brut = null, relecture = 0;
const retouches = new Set();
const retoucher = d => { const l = [...retouches].filter(r => d.lu < r.fin); if (!l.length) return d; const c = structuredClone(d); l.forEach(r => r.change(c)); return c; };
const repeindre = () => { if (brut) S.ecran?.montrer?.(retoucher(brut)); };
const relire = () => { clearTimeout(relecture); relecture = setTimeout(async () => { try { await S.vues[S.ecran?.vue]?.rafraichir?.(); } catch { /* le prochain passage relira */ } suivre(false); }, 500); };
/* une coupure d'une seconde ne perd pas ta réponse : elle repart */
async function insister(f) { for (let k = 0; ; k++) try { return await f(); } catch (x) { if (!x.reseau || k > 3) throw x; await new Promise(r => setTimeout(r, 1500 * 2 ** k)); } }
function geste(change, envoyer, ...dit) {
  const r = { change, fin: Infinity }; retouches.add(r); repeindre(); if (dit.length) annoncer(...dit);
  return insister(envoyer).then(() => { r.fin = performance.now(); }, x => { retouches.delete(r); annoncer(majuscule(x.message), true); repeindre(); }).finally(relire);
}
const changer = (d, f) => x => { const y = x.demandes.find(z => z.id === d.id); if (y) f(y, x); };
const retirerDemande = d => geste(x => { x.demandes = x.demandes.filter(z => z.id !== d.id); }, () => api("demandes/" + d.id, "DELETE"), `${d.oeuvre.titre} : demande retirée`);
const retirerDl = (ids, envoyer) => geste(x => { x.dl = x.dl.filter(t => !ids.includes(t.id)); }, envoyer || (() => api("telechargements/" + ids[0], "DELETE")));
/* ta réponse est donnée : la demande retourne là où elle va */
const repondu = (d, plus = {}) => changer(d, y => Object.assign(y, { propose: [], anglais: "", etape: y.attend ? "cherche" : y.suivre ? "suivie" : "finie", ...plus }));
const dans = t => { const m = Math.round((t - Date.now() / 1000) / 60); return m < 2 ? "dans un instant" : m < 60 ? `dans ${m} min` : m < 2880 ? `dans ${Math.round(m / 60)} h` : `dans ${Math.round(m / 1440)} jours`; };
const pour = o => ({ resume: "", ...o });

async function lire() { donnees = await lireTout(); peindre(); }
export async function lireTout() {
  const lu = performance.now(), [d, t, s] = await Promise.all([api("demandes"), api("telechargements"), api("souhaits")]);
  return recevoir({ ...d, dl: t, souhaits: s }, lu);
}
/* ce que le serveur vient de dire, avec les réponses déjà données ici. `lu` : quand la question est partie */
export function recevoir(d, lu) {
  if (!brut || brut.lu <= lu) { brut = { ...d, lu }; for (const r of retouches) if (r.fin <= lu) retouches.delete(r); }
  return retoucher(brut);
}
async function agir(b, f) { b.disabled = true; try { await f(); } catch (x) { annoncer(majuscule(x.message), true); } try { await S.vues[S.ecran?.vue]?.rafraichir?.(); } catch { /* le prochain passage relira */ } b.disabled = false; }
const bouton = (nom, f, classe = "bouton doux") => { const b = h("button", { type: "button", class: classe, onclick: () => agir(b, f) }, nom); return b; };
/* le même, pour un geste qui se voit sans attendre */
const vif = (nom, f, classe = "bouton doux") => h("button", { type: "button", class: classe, onclick: f }, nom);
const petitVif = (signe, nom, f) => h("button", { type: "button", class: "rond", title: nom, "aria-label": nom, onclick: f }, icone(signe));
const petit = (signe, nom, f) => { const b = h("button", { type: "button", class: "rond", title: nom, "aria-label": nom, onclick: () => agir(b, f) }, icone(signe)); return b; };
export const tetes = l => h("span", { class: "tetes" }, l.slice(0, 3).map(n => h("span", { title: n }, pastille(n, "mini"))));
/* qui l'a demandé, et quand. Seul sur le serveur, on le sait déjà. L'admin peut corriger : `d` est la demande */
function qui(l, quand, d) {
  if (moi().seul || !l?.length && !(d && admin())) return null;
  const dit = l?.length ? [tetes(l), h("b", { translate: "no" }, l.join(", ")), quand && h("small", {}, jours(quand))] : [h("b", {}, "Sans nom")];
  return d && admin() ? h("button", { type: "button", class: "qui-demande", title: "Changer qui l'a demandé", onclick: () => changerQui(d) }, dit) : h("span", { class: "qui-demande" }, dit);
}
async function changerQui(d) {
  let gens; try { gens = (await api("personnes")).personnes; } catch (x) { return annoncer(majuscule(x.message), true); }
  const la = gens.filter(p => d.qui.includes(p.nom)).map(p => p.id), choix = new Set(la), poser = () => {
    f.remove(); const l = gens.filter(p => choix.has(p.id)); if (l.length === la.length && la.every(i => choix.has(i))) return;
    geste(changer(d, y => { y.qui = l.map(p => p.nom); }), () => api("demandes/" + d.id, "PATCH", { par: l.map(p => p.id) }), l.length ? `Demandé par ${l.map(p => p.nom).join(", ")}` : "Demandé par personne");
  };
  const f = fenetre("Qui l'a demandé ?", { class: "etroite", onclose: poser });
  f.append(h("header", {}, h("h2", { tabindex: "-1", autofocus: true }, "Qui l'a demandé ?"), h("p", { class: "dit", translate: "no" }, nomDe(d.oeuvre))),
    h("div", { class: "corps gens-choix" }, gens.map(p => h("button", { type: "button", "aria-pressed": String(choix.has(p.id)), onclick: e => { const oui = !choix.has(p.id); choix[oui ? "add" : "delete"](p.id); e.currentTarget.setAttribute("aria-pressed", String(oui)); } }, pastille(p.nom), h("span", { translate: "no" }, p.nom), icone("coche")))),
    h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => f.close() }, "Terminé")));
  f.showModal();
}
/* un téléchargement a le nom de sa demande */
const quiDe = t => { const d = brut?.demandes?.find(d => d.id === t.demande); return qui(d?.qui, null, d); };
/* ce qui ne se rattrape pas demande deux clics */
function deuxFois(nom, sur, f) {
  let arme = 0;
  const b = h("button", { type: "button", class: "bouton doux", onclick: () => {
    if (!arme) { b.textContent = sur; arme = setTimeout(() => { arme = 0; b.textContent = nom; }, 4000); return; }
    clearTimeout(arme); arme = 0; f();
  } }, nom); return b;
}

/* les quatre étapes d'une demande ; celle en cours se remplit */
function etapes(faites, part = 0, muet) {
  return h("div", { class: "etapes" + (muet ? " muet" : ""), role: "img", "aria-label": `Étape ${ETAPES[Math.min(faites, 3)]}` }, ETAPES.map((n, k) => h("span", { class: k < faites ? "fait" : k === faites ? "ici" : "" }, h("i", { style: k < faites ? "width:100%" : k === faites ? `width:${Math.round(part * 100)}%` : "width:0" }), h("em", {}, n))));
}
const couv = (o, f) => h("button", { type: "button", class: "vignette", "aria-label": "Ouvrir la fiche de " + o.titre, onclick: f }, image(o.image, o.titre));
const tete = (o, plus) => h("h3", {}, h("b", { class: "genre" }, NOMS[o.genre]), " ", h("span", { translate: "no" }, o.titre), plus && h("span", { class: "tomes-dits" }, plus));
const fiche = (o, voulus) => () => aller({ vue: "fiche", oeuvre: pour(o), numero: voulus?.length === 1 ? voulus[0] : null });

/* ---------- à toi de décider : un clic suffit, et un non ne revient pas ---------- */
const prendre = (d, mieux, signature = "") => () => geste(repondu(d, { cherche: true }), () => api(`demandes/${d.id}/chercher`, "POST", { forcer: true, signature }), mieux ? "Le remplacement se prépare. L'ancien exemplaire partira une fois le nouveau rangé." : "Téléchargement demandé");
const refuser = (d, dit, plus) => geste(repondu(d, plus), () => api(`demandes/${d.id}/refuser`, "POST"), dit);
/* une seule des propositions a sa réponse, les autres attendent la leur */
const saufUne = (d, x) => d.propose.length > 1 ? changer(d, y => { y.propose = y.propose.filter(z => z.signature !== x.signature); }) : repondu(d, { message: "", prochain: 0 });
const aPart = (d, x) => () => geste(saufUne(d, x), () => api(`demandes/${d.id}/a-part`, "POST", { signature: x.signature }), `${x.livre.titre}${x.livre.auteurs.length ? ` de ${x.livre.auteurs[0]}` : ""} arrive à part. Le tien est toujours cherché.`);
const pasLui = (d, x) => () => geste(saufUne(d, x), () => api(`demandes/${d.id}/refuser`, "POST", { signature: x.signature }), "Celui-là ne reviendra pas");
/* un livre qui ressemble à celui demandé : c'est lui, ce n'est pas lui mais il est le bienvenu, ou non */
const reponses = (d, x) => [!x.audio && { nom: "C'est lui", f: prendre(d, false, x.signature), fin: true }, { nom: x.audio ? "Prendre l'audio" : "Pas lui, mais je le prends", f: aPart(d, x) }, { nom: x.audio ? "Non, seulement le livre" : "Non", f: pasLui(d, x) }].filter(Boolean);
/* un geste écrit une fois sert à la carte et à la fenêtre qui compare */
const boutons = (l, plein = true) => l.map((g, k) => vif(g.nom, () => g.f(), !k && plein ? "bouton" : "bouton doux"));
const nomDe = o => o.serie && o.est_serie ? o.serie : o.titre;
/* ce qui est demandé, face à ce que Tomarr a trouvé */
const face = (d, question, l) => comparer(nomDe(d.oeuvre), d.propose.map((x, k) => ({ nom: x.livre?.titre || `Version ${k + 1}`, de: `comparer/demande/${d.id}?signature=${encodeURIComponent(x.signature)}`, question, cle: x, gestes: () => [...l(x), { nom: "Choisir moi-même", f: fiche(d.oeuvre, d.voulus), lien: true, fin: true }] })));
const versComparer = (f, nom = "Comparer") => h("button", { type: "button", class: "bouton doux", onclick: f }, icone("deux"), nom);
function candidat(d, x, seul) {
  const l = x.livre;
  return h("div", { class: "candidat" }, h("p", { title: x.titre }, h("b", { translate: "no" }, l.titre), l.auteurs.length > 0 && `, ${l.auteurs.join(", ")}`, h("small", {}, [x.taille && taille(x.taille), x.direct ? "téléchargement direct" : pluriel(x.sources || 0, "seed"), x.langue && x.langue !== d.veut && parlee(x.langue) && `en ${parlee(x.langue)}`].filter(Boolean).join(", "))),
    h("div", { class: "actions" }, boutons(reponses(d, x), seul || x.audio), seul));
}
/* la deuxième langue des réglages s'en va, pour toutes les demandes */
async function plusJamais(d) {
  const { choix } = await api("reglages"); await api("reglages", "PUT", { choix: { langue: d.veut } });
  annoncer(`Tomarr ne proposera plus ${deLangue(d.anglais)}`, false, ["Annuler", async () => { await api("reglages", "PUT", { choix: { langue: choix.langue } }); await S.vues[S.ecran?.vue]?.rafraichir?.(); }]);
}
const pasEncore = d => ({ langue: d.veut, message: `Pas encore trouvé en ${parlee(d.veut)}` });
function propositions(d) {
  const o = d.oeuvre, p = d.propose, mieux = p.every(x => x.mieux);
  /* la croix enlève la demande entière : ni cette version, ni une autre */
  const croix = !mieux && h("div", { class: "actions-carte" }, petitVif("croix", "Retirer cette demande", () => retirerDemande(d)));
  const edition = p[0].edition, doute = p[0].doute, audio = p[0].audio;
  if (p[0].livre) {
    const question = audio ? "Introuvable en livre. Celui-ci existe en audio, sous un autre titre" : p.length > 1 ? "Introuvable. L'un de ceux-là te va ?" : doute === "autre auteur" ? "Même titre, mais un autre auteur" : "Rien sous ce titre exact, est-ce celui-ci ?";
    return h("li", { class: "carte", "data-g": o.genre }, couv(o, fiche(o, d.voulus)), h("div", { class: "corps-carte" }, tete(o, o.auteurs?.length ? o.auteurs[0] : null), qui(d.qui, d.cree, d), h("p", { class: "question" }, question), p.map(x => candidat(d, x, p.length === 1 && versComparer(() => face(d, question, y => reponses(d, y))))),
      p.length > 1 && h("div", { class: "actions" }, vif("Aucun", () => refuser(d, "Ceux-là ne reviendront pas", { message: "", prochain: 0 })), versComparer(() => face(d, question, y => reponses(d, y))))), croix);
  }
  const question = edition ? `Introuvable dans l'édition demandée, mais trouvé en ${edition}` : audio ? "Introuvable en livre, mais il existe en livre audio" : doute === "autre auteur" ? "Même titre, mais pas signé du même nom. Est-ce celui-ci ?" : doute ? "Rien sous ce titre exact, est-ce celui-ci ?" : mieux ? `Une meilleure version existe, ${p[0].raison}` : d.anglais ? `Trouvé en ${parlee(d.anglais)}, pas en ${parlee(d.veut)}` : p.length > 1 ? `${p.length} versions trouvées` : "Une version trouvée";
  const non = (dit, plus = { message: "", prochain: 0 }) => () => refuser(d, dit, plus), oui = nom => ({ nom, f: prendre(d, mieux), cote: mieux ? "droite" : "", fin: true });
  const gestes = mieux ? [oui("Remplacer"), { nom: "Garder le mien", f: () => refuser(d, "Tu gardes le tien, cette question ne reviendra pas"), cote: "gauche", fin: true }]
    : edition ? [oui("Prendre cette édition"), { nom: "Non, l'édition demandée", f: non("Cette édition ne sera plus proposée"), fin: true }]
    : audio ? [oui("Prendre le livre audio"), { nom: "Non, seulement le livre", f: non("Tomarr ne cherche que le texte"), fin: true }]
    : doute ? [oui("Oui, c'est lui"), { nom: "Non", f: non("Celui-là ne reviendra pas"), fin: true }]
    : d.anglais ? [{ nom: `Attendre ${laLangue(d.veut)}`, f: non(`${o.titre} : seulement en ${parlee(d.veut)} désormais`, pasEncore(d)), fin: true }, oui(`Prendre ${laLangue(d.anglais)}`)]
    : [oui("Télécharger"), { nom: "Pas celle-là", f: non("Celle-là ne reviendra pas, Tomarr en cherche une autre"), fin: true }];
  return h("li", { class: "carte", "data-g": o.genre }, couv(o, fiche(o, d.voulus)), h("div", { class: "corps-carte" }, tete(o, mieux ? null : d.voulus.length ? tirages(d.voulus) : null), qui(d.qui, d.cree, d), h("p", { class: "question" }, question),
    p.slice(0, d.anglais ? 1 : 3).map(x => h("p", { class: "quoi" }, h("span", {}, x.titre), h("small", {}, [x.taille && taille(x.taille), x.direct ? "téléchargement direct" : pluriel(x.sources || 0, "seed"), x.indexeur].filter(Boolean).join(", ")))), p.length > 3 && !d.anglais && h("p", { class: "quoi" }, h("small", {}, `et ${p.length - 3} de plus`)),
    h("div", { class: "actions" }, boutons(gestes), versComparer(() => face(d, question, () => gestes)), d.anglais && d.jamais && admin() && bouton(`Plus jamais ${deLangue(d.anglais)}`, () => plusJamais(d), "lien"))), croix);
}
/* la demande d'un ami : oui, non, ou non avec un mot */
function souhait(s) {
  const o = s.oeuvre, voulus = s.choix === "futurs" ? "les prochains tomes" : s.numeros.length ? tirages(s.numeros) : o.est_serie ? "toute la série" : null;
  const refuserAvec = h("form", { class: "mot-refus", hidden: true, onsubmit: e => { e.preventDefault(); repondre(false, e.target.elements[0].value); } }, h("input", { class: "champ", maxlength: "200", placeholder: "Un mot pour expliquer, si tu veux", "aria-label": "Pourquoi non ?" }), h("button", { class: "bouton doux" }, "Refuser"));
  const repondre = (oui, mot = "") => geste(x => { x.souhaits.attente = (x.souhaits.attente || []).filter(y => y.id !== s.id); }, () => api(`souhaits/${s.id}/repondre`, "POST", { oui, mot }), oui ? `C'est oui, Tomarr cherche ${o.serie || o.titre}` : `Refusé, ${s.qui} le verra dans ses demandes`);
  return h("li", { class: "carte", "data-g": o.genre }, couv(o, fiche(o, s.numeros)), h("div", { class: "corps-carte" }, tete({ ...o, titre: o.serie && o.est_serie ? o.serie : o.titre }, voulus), h("p", { class: "question" }, pastille(s.qui, "mini"), ` ${s.qui} le demande`, s.suivre && s.choix !== "futurs" && ", avec les prochains tomes"),
    h("div", { class: "actions" }, vif("Accepter", () => repondre(true), "bouton"), h("button", { type: "button", class: "bouton doux", onclick: e => { refuserAvec.hidden = false; e.currentTarget.hidden = true; refuserAvec.elements[0].focus(); } }, "Refuser")), refuserAvec));
}
function toutRetirer(ids) {
  const b = deuxFois("Tout retirer", `Retirer les ${ids.length} ?`, () => geste(x => { x.demandes = x.demandes.filter(d => !ids.includes(d.id)); }, () => api("demandes/retirer", "POST", { ids, qui: choisi }), pluriel(ids.length, "demande retirée", "demandes retirées"))); b.className = "lien"; return b;
}
/* dire non à toutes les versions proposées d'un coup */
export function toutRefuser(l) {
  const d = l.map(x => x[1]).filter(x => x.propose?.length); if (d.length < 2) return null;
  const b = deuxFois("Tout refuser", `Refuser les ${d.length} ?`, () => geste(x => d.forEach(y => repondu(y, y.anglais ? pasEncore(y) : {})(x)), () => api("demandes/refuser", "POST", { ids: d.map(x => x.id) }), "Refusé, ces versions ne reviendront pas")); b.className = "lien"; return b;
}
/* les fichiers d'un même téléchargement qui posent la même question tiennent dans une seule carte */
const REPETE = /^Tu as déjà|^Deux fichiers de ce lot|^Un fichier du même nom/, sorteDe = m => REPETE.test(m) ? "repete" : m.replace(/\d+/g, "0");
const suffixe = n => (/\.(\w+)$/.exec(n)?.[1] || "").toUpperCase();
function dejaLa(x) {
  const recus = [...new Set(x.map(y => suffixe(y.nom)))], tiens = [...new Set(x.map(y => (y.tien?.format || "").toUpperCase()))], n = x.length > 1;
  if (recus.length > 1 || tiens.length > 1 || !tiens[0]) return n ? "Tu les as déjà" : "Tu l'as déjà";
  if (recus[0] === tiens[0]) return n ? `Tu les as déjà, en ${tiens[0]} aussi` : `Tu l'as déjà, en ${tiens[0]} aussi`;
  return n ? `Arrivés en ${recus[0]}, tu les as déjà en ${tiens[0]}` : `Arrivé en ${recus[0]}, tu l'as déjà en ${tiens[0]}`;
}
function depotsADecider(t) {
  const o = { ...t, titre: t.serie || t.titre }, x = t.depots, m = x[0].message, n = x.length > 1, repete = REPETE.test(m), doute = m.startsWith("À vérifier"), sansNumero = /numéro de ce tome/.test(m), inconnu = /ne l'a pas reconnu/.test(m), question = repete ? dejaLa(x) : m;
  const trancher = (l, g, plus = () => ({})) => geste(y => { const z = y.dl.find(z => z.id === t.id), noms = l.map(k => k.nom); if (z) z.depots = g === "jeter" ? z.depots.filter(k => !noms.includes(k.nom)) : z.depots.map(k => noms.includes(k.nom) ? { ...k, etat: "force" } : k); }, async () => { for (const y of l) await api("depots/trancher", "POST", { nom: y.nom, geste: g, ...plus(y) }); },
    g === "jeter" ? l.length > 1 ? `${l.length} fichiers supprimés` : "Fichier supprimé" : g === "remplacer" ? l.length > 1 ? "Ils prendront la place des tiens une fois rangés" : "Il prendra la place du tien une fois rangé" : l.length > 1 ? "Grimmory va les ranger" : "Grimmory va le ranger");
  const ranger = nom => ({ nom, f: l => trancher(l || x, "ranger") }), jeter = nom => ({ nom, f: l => trancher(l || x, "jeter") });
  /* dans la fenêtre : garder l'un, l'autre, ou les deux */
  const choix = y => d => repete && d.gauche?.id ? [{ ...jeter("Garder le mien"), cote: "gauche" }, { nom: "Prendre le nouveau", f: l => trancher(l, "remplacer", z => ({ livre: z === y ? d.gauche.id : z.tien?.id })), cote: "droite" }, !m.startsWith("Un fichier du même nom") && ranger("Garder les deux")]
    : doute ? [ranger("C'est bien lui"), jeter("Ce n'est pas lui")] : [sansNumero ? { nom: "Ranger", champ: "Tome", f: (l, v) => trancher(l, "ranger", () => ({ numero: v })) } : ranger("Ranger quand même"), jeter("Supprimer")];
  const ouvrir = () => comparer(o.titre, x.map(y => ({ nom: y.numero !== null ? tirages([y.numero], lettre([y])) : y.nom, de: "comparer/depot?nom=" + encodeURIComponent(y.nom), question: m, cle: y, gestes: choix(y) })), !sansNumero);
  const sur = n ? `Supprimer les ${x.length} ?` : "Confirmer la suppression", oter = deuxFois("Supprimer", sur, () => trancher(x, "jeter"));
  const recu = "/api/comparer/couverture?nom=" + encodeURIComponent(x[0].nom);  // à défaut d'image du catalogue, celle du fichier
  return h("li", { class: "carte" + (doute && !n ? " a-comparer" : ""), "data-g": t.genre }, h("button", { type: "button", class: "vignette", "aria-label": "Comparer", onclick: ouvrir }, image([t.image, recu], o.titre)), doute && !n && h("button", { type: "button", class: "vignette", "aria-label": "Comparer", onclick: ouvrir }, image(recu, "Le fichier reçu")), h("div", { class: "corps-carte" }, tete(o, x.every(y => y.numero !== null) ? tirages(x.map(y => y.numero), lettre(x)) : n ? `${x.length} fichiers` : null), quiDe(t), h("p", { class: "question" }, question),
    h("div", { class: "actions" }, repete ? [vif("Comparer", ouvrir, "bouton"), vif(n ? "Garder les miens" : "Garder le mien", () => trancher(x, "jeter"))] : doute ? [...boutons([ranger("C'est bien lui"), jeter("Ce n'est pas lui")]), versComparer(ouvrir)] : sansNumero ? [vif("Donner son numéro", ouvrir, "bouton"), oter] : [vif("Ranger quand même", () => trancher(x, "ranger"), "bouton"), oter, versComparer(ouvrir, inconnu ? "Regarder" : "Comparer")])));
}
const rate = t => h("li", { class: "carte", "data-g": t.genre }, h("span", { class: "vignette" }, image(t.image, t.titre)), h("div", { class: "corps-carte" }, tete({ ...t, titre: t.serie || t.titre }, t.numero !== null ? tirages([t.numero]) : null), quiDe(t), h("p", { class: "question ko" }, majuscule(t.message)), h("p", { class: "quoi" }, h("span", {}, t.version.titre)),
  h("div", { class: "actions" }, vif("Réessayer", () => geste(x => { const y = x.dl.find(z => z.id === t.id); if (y) Object.assign(y, { etat: "telechargement", message: "" }); }, () => api(`telechargements/${t.id}/reessayer`, "POST")), "bouton"), vif("Oublier", () => retirerDl([t.id])))));

/* la ronde a ouvert chaque livre rangé : voilà ceux qui ne sont pas les bons */
const lePareil = x => x.serie !== x.autre.serie || !x.serie ? `Les mêmes pages que ${x.autre.titre}` : x.autre.chapitre ? `Les mêmes pages que le chapitre ${num(x.autre.numero)}` : `Les mêmes pages que le tome ${num(x.autre.numero)}`;
function douteux(x) {
  const abime = ["pages", "ferme"].includes(x.mal), sans = y => { y.ronde = y.ronde.filter(z => z.id !== x.id); };
  const remplacer = y => () => geste(sans, () => api(`ronde/${y.id}/remplacer`, "POST"), abime ? "Un exemplaire sain est cherché. Le tien reste là en attendant." : "Il s'en va, le vrai est cherché");
  const garder = { nom: x.mal === "copie" ? "Garder les deux" : "Garder", f: () => geste(sans, () => api(`ronde/${x.id}/garder`, "POST"), "Gardé, cette question ne reviendra pas"), fin: true };
  const gestes = [...(x.mal === "copie" ? [x, x.autre].map((y, k) => ({ nom: x.serie && x.serie === x.autre.serie ? `Remplacer le ${num(y.numero)}` : `Remplacer ${y.titre}`, f: remplacer(y), cote: k ? "gauche" : "droite", fin: true })) : [{ nom: "Remplacer", f: remplacer(x), fin: true }]), garder];
  const dit = x.mal === "copie" ? lePareil(x) : x.mal === "ferme" ? "Le fichier est abîmé" : x.mal === "pages" ? pluriel(x.pages, "page illisible", "pages illisibles") : majuscule(x.dit);
  const ouvrir = () => comparer(x.serie || x.titre, [{ nom: "", de: "comparer/livre/" + x.id, question: dit, gestes: () => gestes }]);
  return h("li", { class: "carte", "data-g": x.genre }, couv(x, () => aller({ vue: "livre", id: x.id })), h("div", { class: "corps-carte" }, tete({ genre: x.genre, titre: x.serie || x.titre }, x.serie ? tirages([x.numero], x.chapitre ? "Ch. " : "T") : null), h("p", { class: "question" }, dit),
    h("div", { class: "actions" }, x.mal === "copie" ? [vif("Comparer", ouvrir, "bouton"), vif(garder.nom, garder.f)] : [...boutons(gestes), x.mal !== "ferme" && versComparer(ouvrir, abime ? "Regarder" : "Comparer")])));
}

/* ---------- en route, en recherche ---------- */
/* la croix, et le reste dans « Plus » : presque personne ne change la priorité d'une demande */
function gestesDe(d, ...l) {
  const o = d.oeuvre, rang = { noeud: h("div", { class: "bascule haute" }, h("span", {}, "Priorité"), segments("Priorité", PRIORITES, String(d.priorite), v => geste(changer(d, y => { y.priorite = +v; }), () => api("demandes/" + d.id, "PATCH", { priorite: +v })))) };
  return h("div", { class: "actions" }, petitVif("points", "Plus", () => ouvrirPlus(o.serie && o.est_serie ? o.serie : o.titre, [...l, rang])), petitVif("croix", "Retirer cette demande", () => retirerDemande(d)));
}
function enRoute(d) {
  const o = d.oeuvre, t = d.telechargements, prepare = t.filter(x => x.etat === "preparation"), part = t.reduce((s, x) => s + (x.etat === "preparation" ? 1 : x.progres), 0) / t.length, muets = t.filter(x => x.muet), arrive = [...new Set(t.flatMap(x => x.attendus))];
  const dit = muets.length === t.length ? `${majuscule(muets[0].message)}. Tomarr cherche une autre version.` : prepare.length === t.length ? majuscule(prepare[0].message || "Préparation des fichiers") : [`${Math.floor(part * 100)} %`, t.length > 1 && `${t.length} téléchargements`, minuscule(t.find(x => x.message && !x.muet)?.message)].filter(Boolean).join(", ");
  return h("li", { class: "ligne", "data-g": o.genre }, couv(o, fiche(o, d.voulus)), h("div", {}, tete(o, arrive.length ? tirages(arrive, signe(d)) : null), etapes(2, part, muets.length === t.length), h("p", {}, dit, dite(d))), qui(d.qui, d.cree, d), gestesDe(d));
}
/* des chapitres ne sont pas des tomes : leur fichier le dit */
const lettre = depots => (depots || []).some(x => /\bCh\. ?\d/.test(x.nom || "")) ? "Ch. " : "T";
const signe = d => d.chapitres ? "Ch. " : "T";
function dlSeul(t) {
  const range = t.etat === "termine", n = (t.depots || []).filter(x => ["attente", "force"].includes(x.etat)).length, faits = (t.depots || []).filter(x => x.etat === "range").length;
  const dit = range ? `Grimmory lit ${n > 1 ? `${n} fichiers` : "le fichier"}${faits ? `, ${faits} déjà rangé${faits > 1 ? "s" : ""}` : ""}` : t.etat === "preparation" ? majuscule(t.message || "Préparation des fichiers") : [`${Math.floor(t.progres * 100)} %`, minuscule(t.message)].filter(Boolean).join(", ");
  const num_ = range ? t.depots.map(x => x.numero) : t.numero !== null ? [t.numero] : t.attendus;
  return h("li", { class: "ligne", "data-g": t.genre }, h("span", { class: "vignette" }, image(t.image, t.titre)), h("div", {}, tete({ ...t, titre: t.serie || t.titre }, num_.length && num_.every(x => x !== null) ? tirages(num_, lettre(t.depots)) : null), range ? etapes(3, faits / (faits + n)) : etapes(2, t.progres, t.muet), h("p", {}, dit)), quiDe(t),
    h("div", { class: "actions" }, t.etat === "telechargement" && petitVif("croix", "Ne plus suivre ce téléchargement", () => retirerDl([t.id]))));
}
function enRecherche(d) {
  const o = d.oeuvre, m = d.message, sort = /^Sort le/.test(m);
  const dit = d.cherche ? "Recherche en cours…" : d.file ? d.file > 3 ? `En file, encore ${pluriel(d.file - 1, "demande")} avant` : "C'est bientôt son tour" : !d.pret && !m ? "Recherche en cours…" : m ? m + (d.prochain && !sort && !/nouvel essai/.test(m) ? `. Nouvel essai ${dans(d.prochain)}.` : "") : d.prochain ? `Prochaine recherche ${dans(d.prochain)}` : "En attente";
  return h("li", { class: "ligne", "data-g": o.genre }, couv(o, fiche(o, d.voulus)), h("div", {}, tete(o, d.voulus.length ? tirages(d.voulus, signe(d)) : null), h("p", {}, dit, d.officiel && !d.cherche && h("a", { class: "ailleurs", href: d.officiel.url, target: "_blank", rel: "noopener noreferrer" }, `${d.officiel.gratuit ? "À lire gratuitement" : "À lire"} sur ${d.officiel.site}${d.officiel.langue === "en" && d.veut !== "en" ? ", en anglais" : ""}`), dite(d))), qui(d.qui, d.cree, d),
    gestesDe(d, !d.cherche && !sort && { signe: "loupe", nom: "Chercher maintenant", f: () => geste(changer(d, y => { y.cherche = true; }), () => api(`demandes/${d.id}/chercher`, "POST", {})) }, PARLEES.some(l => l[0] === d.langue) && { signe: "langues", nom: "Accepter une autre langue", detail: `En ${parlee(d.langue)} seulement pour l'instant`, f: () => geste(changer(d, y => { y.langue = ""; y.message = ""; }), () => api("demandes/" + d.id, "PATCH", { langue: "" }), `${o.titre} : une autre langue est de nouveau acceptée`) }));
}

/* ---------- à droite : ce qui est arrivé, ce que tu suis ---------- */
function arrives(l) {  /* un livre par ligne, même quand ses tomes sont venus en plusieurs fois */
  const m = new Map();
  for (const t of l) { const k = t.genre + (t.serie || t.titre), x = m.get(k) || { ...t, titre: t.serie || t.titre, nums: [], ids: [], manque: [], gens: [], alertes: new Set() }; x.ids.push(t.id); for (const n of brut?.demandes?.find(d => d.id === t.demande)?.qui || []) if (!x.gens.includes(n)) x.gens.push(n); if (t.manque) x.manque.push(t.id); x.lettre = x.lettre === "T" ? "T" : lettre(t.depots); x.nums.push(...(t.depots.length ? t.depots.filter(y => y.etat === "range").map(y => y.numero) : t.numero !== null ? [t.numero] : t.attendus)); if (t.message) x.alertes.add(t.message); m.set(k, x); }
  return [...m.values()].sort((a, b) => (b.manque.length > 0) - (a.manque.length > 0));  // d'abord ce à quoi il manque quelque chose : la liste n'en montre que douze
}
function arrive(x) {
  const nums = [...new Set(x.nums.filter(n => n !== null && n !== undefined))];
  return h("li", { class: "ligne courte", "data-g": x.genre }, h("span", { class: "vignette" }, image(x.image, x.titre)), h("div", {}, tete(x, nums.length ? tirages(nums, x.lettre) : null), h("p", { class: x.alertes.size ? "attention" : "" }, x.alertes.size ? majuscule([...x.alertes][0]) : majuscule(jours(x.maj || x.cree))), qui(x.gens)),
    h("div", { class: "actions" }, x.manque.length > 0 && petitVif("recharger", "Reprendre ce qui manque", () => geste(y => { for (const z of y.dl) if (x.manque.includes(z.id)) Object.assign(z, { etat: "telechargement", message: "", manque: 0 }); }, async () => { for (const i of x.manque) await api(`telechargements/${i}/reessayer`, "POST"); }, "Tomarr reprend seulement ce qui manque")), petitVif("croix", "Retirer de la liste", () => retirerDl(x.ids, () => api("telechargements/vider", "POST", { ids: x.ids })))));
}
function suivieLigne(d) {
  const o = d.oeuvre, a = d.avenir[0];
  return h("li", { class: "ligne courte", "data-g": o.genre }, couv(o, fiche(o)), h("div", {}, tete(o), h("p", {}, a ? `Tome ${num(a.numero)} le ${dateFr(a.date)}` : d.total ? `${pluriel(d.eus, d.chapitres ? "chapitre" : "tome")} sur ${d.total}` : "Le prochain tome arrivera tout seul"), qui(d.qui, null, d)),
    h("div", { class: "actions" }, petitVif("cloche", "Ne plus suivre", () => geste(changer(d, y => { y.suivre = false; if (y.etape === "suivie") y.etape = "finie"; }), () => api("demandes/" + d.id, "PATCH", { suivre: false }), `Tu ne suis plus ${o.titre}`))));
}
function veilleLigne(v) {
  return h("li", { class: "ligne courte", "data-g": v.genre }, h("span", { class: "vignette" }, image(v.image, v.titre)), h("div", {}, h("h3", {}, h("a", { href: v.url, target: "_blank", rel: "noopener noreferrer" }, v.titre)), h("p", { class: v.message ? "attention" : "" }, v.message ? majuscule(v.message) : `${v.nom}, ${pluriel(v.nombre, "chapitre")}`)),
    h("div", { class: "actions" }, petitVif("cloche", "Ne plus suivre", () => geste(x => { x.veilles = x.veilles.filter(y => y.id !== v.id); }, () => api("veilles/" + v.id, "DELETE"), `Tu ne suis plus ${v.titre}`))));
}
function auteurLigne(a) {
  const n = a.nouveautes[0];
  return h("li", { class: "ligne courte", "data-g": { livre: "livre", audio: "audio" }[a.famille] || "bd" }, h("button", { type: "button", class: "vignette ronde", "aria-label": "Les livres de " + a.nom, onclick: () => aller({ vue: "auteur", nom: a.nom, famille: a.famille, ref: a.ref }) }, visage(null, a.nom)), h("div", {}, h("h3", {}, a.nom), h("p", {}, a.message || (n ? `${n.titre}${n.date ? ", " + dateFr(n.date) : ""}` : a.pret ? "Rien de nouveau pour l'instant" : "Lecture de ses livres…")), qui(a.qui)),
    h("div", { class: "actions" }, petitVif("cloche", "Ne plus suivre", () => geste(x => { x.auteurs = x.auteurs.filter(y => y.id !== a.id); }, () => api("auteurs/" + a.id, "DELETE"), `Tu ne suis plus ${a.nom}`))));
}
function finie(d) {
  const o = d.oeuvre;
  return h("li", { class: "ligne courte", "data-g": o.genre }, couv(o, fiche(o)), h("div", {}, tete(o), qui(d.qui, d.cree, d)), h("div", { class: "actions" }, petitVif("croix", "Oublier cette demande", () => retirerDemande(d))));
}

/* ---------- des listes dont seules les lignes qui changent sont redessinées ---------- */
export function tableau() {
const blocs = new Map(), lignes = new Map();
return function bloc(cle, titre, l, o = {}) {
  const { aide, signe, plie, outil, total, court } = o;
  let b = blocs.get(cle);
  if (!b) {
    b = { liste: h("ul", { class: "suivis" + (cle === "decider" ? " cartes" : "") }), n: h("span", { class: "nombre" }), suite: h("button", { type: "button", class: "lien tous", onclick: () => { b.tout = true; bloc(cle, titre, b.l, o); } }) };
    const haut = h("h2", {}, icone(signe), titre, b.n);
    b.e = plie ? h("details", { class: "volet" }, h("summary", {}, haut), aide && h("p", { class: "dit" }, aide), b.liste, b.suite) : h("section", { class: "volet" }, h("div", { class: "volet-tete" }, haut, outil), aide && h("p", { class: "dit" }, aide), b.liste, b.suite);
    blocs.set(cle, b);
  }
  b.n.textContent = total ?? l.length; b.e.hidden = !l.length; b.l = l;
  const vus = court && !b.tout && l.length > court + 3 ? court : l.length; b.suite.hidden = vus === l.length; b.suite.textContent = `Montrer les ${l.length - vus} autres`;
  const voulu = l.slice(0, vus).map(([k, x, f]) => {
    const cle_ = cle + k, c = JSON.stringify(x) + Math.floor(Date.now() / 60000), v = lignes.get(cle_);
    if (v && (v.c === c || v.e.some(e => e.contains(document.activeElement)) && v.brut === JSON.stringify(x))) return v.e;
    const e = [f(x)].flat(); lignes.set(cle_, { c, e, brut: JSON.stringify(x) }); return e;
  }).flat();
  if (b.liste.children.length !== voulu.length || voulu.some((e, i) => b.liste.children[i] !== e)) b.liste.replaceChildren(...voulu);
  return b.e;
};
}
/* ce qui t'attend, ce qui arrive, ce qui est arrivé */
const AVIS = ["choix", "erreur"];  // un fichier qui attend ta réponse
export function repartir({ demandes: l, dl, souhaits, ronde = [] }) {
  const par = (x, f) => l.filter(d => d.etape === x).map(d => ["d" + d.id, d, f]);
  const attend = e => t => t.etat === "termine" && t.depots.some(x => e.includes(x.etat)), aTrancher = attend(AVIS), questions = t => [...new Set(t.depots.filter(x => AVIS.includes(x.etat)).map(x => sorteDe(x.message)))], aRanger = t => attend(["attente", "force"])(t) && !aTrancher(t);
  return { par,
    decider: [...(souhaits?.attente || []).map(s => ["w" + s.id, s, souhait]), ...par("choix", propositions), ...dl.filter(aTrancher).flatMap(t => questions(t).map(m => ["t" + t.id + m, { ...t, depots: t.depots.filter(x => AVIS.includes(x.etat) && sorteDe(x.message) === m) }, depotsADecider])), ...dl.filter(t => t.etat === "erreur").map(t => ["e" + t.id, t, rate]), ...ronde.map(x => ["o" + x.id, x, douteux])],
    route: [...par("route", enRoute), ...dl.filter(t => ["telechargement", "preparation"].includes(t.etat) && !l.some(d => d.id === t.demande && d.etape === "route")).map(t => ["s" + t.id, t, dlSeul]), ...dl.filter(aRanger).map(t => ["r" + t.id, t, dlSeul])].sort((a, b) => (b[1].priorite ?? 1) - (a[1].priorite ?? 1)),
    venus: arrives(dl.filter(t => t.etat === "termine" && !aTrancher(t) && !aRanger(t))) };
}
/* les demandes d'une seule personne, partout dans la page */
function deLui(d) {
  if (!choisi) return d;
  const par = new Map(d.demandes.map(x => [x.id, x.qui])), sien = l => !!l?.includes(choisi);
  return { ...d, demandes: d.demandes.filter(x => sien(x.qui)), dl: d.dl.filter(t => sien(par.get(t.demande))), auteurs: d.auteurs.filter(a => sien(a.qui)), veilles: [], ronde: [], souhaits: { ...d.souhaits, attente: (d.souhaits?.attente || []).filter(s => s.qui === choisi) } };
}
function gens(place) {
  const n = new Map(), un = x => n.set(x, (n.get(x) || 0) + 1);
  for (const d of donnees.demandes) d.qui.forEach(un); for (const s of donnees.souhaits?.attente || []) un(s.qui);
  if (!n.has(choisi)) choisi = "";
  const l = [...n].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])), cle = JSON.stringify([l, choisi]); place.hidden = l.length < 2; if (place.dataset.cle === cle) return; place.dataset.cle = cle;
  const x = place.scrollLeft; place.replaceChildren(...[["", 0], ...l].map(([nom, k]) => h("button", { type: "button", "data-id": nom, "aria-pressed": String(nom === choisi), onclick: () => { choisi = nom; history.replaceState({ ...history.state, qui: choisi }, ""); composer(); } }, nom ? pastille(nom, "mini") : "Tout le monde", nom && h("span", { translate: "no" }, nom), k > 0 && h("small", {}, String(k))))); place.scrollLeft = x;
}
const peindre = () => fixe(composer);
function composer() {
  const gauche = document.getElementById("a-faire"), droite = document.getElementById("a-cote"), rien = document.getElementById("rien");
  if (!gauche || !donnees) return;
  gens(document.getElementById("gens"));
  const siens = deLui(donnees), { demandes: l, auteurs, dl } = siens, { par, decider, route, venus } = repartir(siens), court = innerWidth < 821 ? 8 : 12;
  const tri = (a, b) => b[1].priorite - a[1].priorite;
  const g = [bloc("decider", "À toi de décider", decider, { signe: "bulle", outil: h("span", { class: "outils", id: "outils-decider" }) }), bloc("route", "En route", route, { signe: "disque" }), bloc("cherche", "En recherche", par("cherche", enRecherche).sort(tri), { signe: "loupe", court, outil: h("span", { class: "outils", id: "outils-cherche" }), aide: donnees.auto ? null : "Chaque version trouvée te sera proposée." })];
  const d = [bloc("arrives", "Arrivés", venus.slice(0, 12).map(x => ["a" + x.ids[0], x, arrive]), { signe: "ranger", outil: h("button", { type: "button", class: "lien", onclick: () => { const ids = repartir(deLui(donnees)).venus.flatMap(x => x.ids); retirerDl(ids, () => api("telechargements/vider", "POST", { ids })); } }, "Vider la liste") }),
    bloc("suivies", "Séries suivies", l.filter(x => x.suivre).map(x => ["v" + x.id, x, suivieLigne]), { signe: "cloche", court }), bloc("veilles", "Suivies depuis un lien", (siens.veilles || []).map(v => ["l" + v.id, v, veilleLigne]), { signe: "cloche" }), bloc("auteurs", "Auteurs suivis", auteurs.map(a => ["u" + a.id, a, auteurLigne]), { signe: "plume" }), bloc("finies", "Demandes terminées", par("finie", finie), { signe: "coche", plie: true, court, aide: "Tomarr vérifie de temps en temps s'il en existe une meilleure version." })];
  if (gauche.children.length !== g.length) { gauche.replaceChildren(...g); droite.replaceChildren(...d); }
  const outils = document.getElementById("outils-decider"), n = String(decider.length); if (outils.dataset.n !== n) { outils.dataset.n = n; outils.replaceChildren(...[toutRefuser(decider)].filter(Boolean)); }
  /* les demandes d'une personne, retirées d'un coup */
  const ote = document.getElementById("outils-cherche"), cherchees = choisi ? par("cherche").map(x => x[1].id) : [], cle = choisi + cherchees;
  if (ote.dataset.cle !== cle) { ote.dataset.cle = cle; ote.replaceChildren(...(cherchees.length > 1 ? [toutRetirer(cherchees)] : [])); }
  const vide = !l.length && !auteurs.length && !dl.length, calme = !vide && !decider.length && !route.length && !par("cherche").length;
  rien.hidden = !vide && !calme; if (!rien.hidden) rien.replaceChildren(...(vide ? [h("h2", {}, "Rien de demandé"), h("p", {}, "Touche + sur une couverture : Tomarr trouve le livre et le range."), h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "decouvrir" }) }, "Découvrir")] : [h("h2", {}, "Tout est arrivé"), h("p", {}, "Aucune recherche ni téléchargement en cours.")]));
}
/* ---------- mes demandes, pour qui n'a pas à s'occuper du reste ---------- */
const OU = { attente: "Attend l'accord d'un modérateur", refuse: "Refusé", cherche: "Tomarr le cherche", route: "En téléchargement", arrive: "Arrivé, bonne lecture", suivie: "Suivie : chaque nouveau tome arrivera tout seul", retire: "N'est plus cherché" }, RANG = { attente: 0, cherche: 1, route: 2, arrive: 3, suivie: 3 };
export function mienne(s) {
  const o = s.oeuvre, n = RANG[s.ou], p = s.ou === "route" && s.progres !== null ? `${s.progres} % téléchargés` : OU[s.ou];
  return h("li", { class: "ligne mienne " + s.ou + (s.neuf ? " neuve" : ""), "data-g": o.genre }, couv(o, fiche(o, s.numeros)), h("div", {}, tete({ ...o, titre: o.est_serie && o.serie ? o.serie : o.titre }, s.choix === "futurs" ? "les prochains" : s.numeros.length ? tirages(s.numeros) : null),
    n !== undefined && s.ou !== "arrive" && s.ou !== "suivie" && h("div", { class: "etapes trois", role: "img", "aria-label": OU[s.ou] }, ["Demandé", "Recherche", "En route", "Arrivé"].map((t, k) => h("span", { class: k < n + 1 ? "fait" : "" }, h("i", { style: `width:${k < n + 1 ? 100 : k === n + 1 && s.ou === "route" ? s.progres || 0 : 0}%` }), h("em", {}, t)))),
    h("p", { class: s.ou === "refuse" ? "attention" : s.ou === "arrive" ? "bien" : "" }, s.ou === "refuse" && s.mot ? `Refusé : ${s.mot}` : p)),
    h("div", { class: "actions" }, s.lire && h("button", { type: "button", class: "bouton doux", onclick: () => ouvrirLivre(s.lire, o.genre) }, o.genre === "audio" ? "Écouter" : "Lire"), petitVif("croix", s.ou === "attente" ? "Annuler cette demande" : "Retirer de la liste", e => { const l = e.currentTarget.closest("li"); l.hidden = true; api("souhaits/" + s.id, "DELETE").catch(x => { l.hidden = false; annoncer(majuscule(x.message), true); }).finally(relire); })));
}
async function vueMiennes() {
  const liste = h("div", { class: "etroit" }, h("p", { class: "dit" }, "Lecture…")), reste = h("p", { class: "dit" }), blocs = tableau();
  const j = cadre("demandes", h("div", { class: "page" }, h("div", { class: "titre" }, h("div", {}, h("h1", {}, "Mes demandes"), reste)), liste)); couleur(null);
  S.ecran.lire = async () => {
    const r = await api("souhaits"); if (j !== S.jeton) return;
    if (r.miens.some(s => s.neuf)) api("souhaits/vus", "POST").catch(() => {});
    reste.textContent = r.reste === null ? "" : r.reste ? `Encore ${pluriel(r.reste, "demande")} cette semaine.` : `Plus de demande cette semaine, la prochaine ${dans(r.quand)}.`;
    const de = (...e) => r.miens.filter(s => e.includes(s.ou)).map(s => ["m" + s.id, s, mienne]);
    if (!r.miens.length) return liste.replaceChildren(h("div", { class: "rien" }, h("h2", {}, "Demande ce qui te fait envie"), h("p", {}, "Touche + sur une couverture, et suis son arrivée ici."), h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "decouvrir" }) }, "Découvrir")));
    const l = [blocs("venus", "Arrivés", de("arrive"), { signe: "ranger" }), blocs("route", "En chemin", de("route", "cherche", "attente"), { signe: "disque" }), blocs("suivies", "Séries suivies", de("suivie"), { signe: "cloche" }), blocs("non", "Sans suite", de("refuse", "retire"), { signe: "croix" })];
    if (liste.firstChild !== l[0]) liste.replaceChildren(...l);
  };
  S.ecran.revenir = () => S.ecran.lire().catch(() => {});
  try { await S.ecran.lire(); } catch (x) { liste.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); }
  suivre();
}
async function vueDemandes(e) {
  if (!modere()) return vueMiennes();
  donnees = null; bloc = tableau(); choisi = e?.qui || "";
  const rien = h("div", { class: "rien", id: "rien" }, h("p", {}, "Lecture…"));
  const j = cadre("demandes", h("div", { class: "page" }, h("div", { class: "titre" }, h("h1", {}, "Demandes"), h("div", { class: "deux-gestes" }, h("button", { type: "button", class: "bouton doux", onclick: () => deposer() }, icone("depot"), "Déposer un livre"), h("button", { type: "button", class: "bouton doux", onclick: () => prendreLien() }, icone("telecharger"), "Depuis un lien"))), h("div", { class: "sortes gens", id: "gens", role: "group", "aria-label": "Demandé par", hidden: true }), h("div", { class: "colonnes" }, h("div", {}, rien, h("div", { id: "a-faire" })), h("aside", { id: "a-cote" })))); couleur(null); S.ecran.montrer = d => { donnees = d; peindre(); };
  const siens = bloc; S.ecran.revenir = () => { bloc = siens; choisi = history.state?.qui || ""; vueDemandes.rafraichir(); };  // ces blocs-là sont ceux de cette page
  try { await lire(); } catch (x) { if (j === S.jeton) rien.replaceChildren(h("p", { class: "dit ko" }, x.message)); }
  suivre();
}
vueDemandes.rafraichir = () => (S.ecran?.lire ? S.ecran.lire() : lire()).catch(() => {});
S.vues.demandes = vueDemandes;
S.vues.telechargements = vueDemandes;
