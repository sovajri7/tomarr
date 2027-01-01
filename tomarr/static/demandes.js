import { S, NOMS, GENRES, PARLEES, parlee, laLangue, deLangue, h, api, annoncer, majuscule, minuscule, image, visage, icone, jours, pluriel, taille, dateFr, tirages, cadre, aller, fenetre, num, couleur, modere, admin, moi, lire as ouvrirLivre, pastille, fixe, sansAccent, niveler } from "./outils.js";
import { suivre } from "./telechargements.js";
import { enAttendant } from "./etal.js";
import { chercherMain } from "./manuel.js";
import { ouvrirPlus } from "./menu.js";
import { segments } from "./compte.js";
import { comparer, verdict } from "./comparer.js";

/* ---------- demandes : ce qui t'attend, ce qui arrive, ce qui se cherche, ce que tu suis ---------- */
const PRIORITES = [["2", "Haute"], ["1", "Normale"], ["0", "Basse"]], dite = d => d.priorite !== 1 && h("span", { class: "priorite" }, d.priorite > 1 ? "Priorité haute" : "Priorité basse");
let donnees = null, gardees = null, bloc = tableau(), choisi = "", vu = {};  // `choisi` : la personne dont on regarde les demandes. `vu` : l'onglet ouvert et les filtres

/* ---------- un geste se voit tout de suite ---------- */
/* L'écran applique ta réponse sans attendre le serveur. Elle reste appliquée aux lectures parties avant que le serveur ne l'ait notée, et se défait s'il la refuse. */
let relecture = 0;
/* ce que le serveur a dit en dernier : `tout`, la page entière ; `part`, ce que l'accueil en montre. L'un ne remplace jamais l'autre */
const brut = { tout: null, part: null }, trouver = id => brut.tout?.demandes.find(d => d.id === id) || brut.part?.demandes.find(d => d.id === id);
const retouches = new Set();
const retoucher = d => { const l = [...retouches].filter(r => d.lu < r.fin); if (!l.length) return d; const c = structuredClone(d); l.forEach(r => r.change(c)); return c; };
const repeindre = () => { const d = brut[S.ecran?.vue === "demandes" ? "tout" : "part"]; if (d) S.ecran?.montrer?.(retoucher(d)); };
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

async function lire() { donnees = await lireTout(); gardees = { a: moi().id, d: donnees }; peindre(); }
/* la page revient telle qu'on l'a laissée, puis se met à jour : rien ne bouge sous les yeux */
const PEU = "tomarr-demandes-peu", peu = v => { try { if (v === undefined) return !!localStorage.getItem(PEU); if (v) localStorage.setItem(PEU, "1"); else localStorage.removeItem(PEU); } catch { /* navigation privée */ } return !!v; };
export async function lireTout() {
  const lu = performance.now(), [d, t, s] = await Promise.all([api("demandes"), api("telechargements"), api("souhaits")]);
  return recevoir({ ...d, dl: t, souhaits: s }, lu);
}
/* ce que le serveur vient de dire, avec les réponses déjà données ici. `lu` : quand la question est partie */
export function recevoir(d, lu, sorte = "tout") {
  if (!brut[sorte] || brut[sorte].lu <= lu) { brut[sorte] = { ...d, lu }; for (const r of retouches) if (Object.values(brut).every(x => !x || r.fin <= x.lu)) retouches.delete(r); }
  return retoucher(brut[sorte]);
}
/* un bouton dont l'effet se voit sans attendre */
const vif = (nom, f, classe = "bouton doux") => h("button", { type: "button", class: classe, onclick: f }, nom);
const petitVif = (signe, nom, f) => h("button", { type: "button", class: "rond", title: nom, "aria-label": nom, onclick: f }, icone(signe));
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
const quiDe = t => { const d = trouver(t.demande); return qui(d?.qui, null, d); };
/* ce qui ne se rattrape pas demande deux clics */
function deuxFois(nom, sur, f) {
  let arme = 0;
  const b = h("button", { type: "button", class: "bouton doux", onclick: () => {
    if (!arme) { b.textContent = sur; arme = setTimeout(() => { arme = 0; b.textContent = nom; }, 4000); return; }
    clearTimeout(arme); arme = 0; f();
  } }, nom); return b;
}

const couv = (o, f, img = o.image) => h("button", { type: "button", class: "vignette", "aria-label": "Ouvrir la fiche de " + o.titre, onclick: f }, image(img, o.titre));
const imagesDe = d => [d.image, ...(d.secours || []), d.oeuvre.image];  // le tome que l'on attend, puis le tien, puis l'affiche du catalogue
const tete = (o, plus) => h("h3", {}, h("b", { class: "genre" }, NOMS[o.genre]), " ", h("span", { translate: "no" }, o.titre), plus && h("span", { class: "tomes-dits" }, plus));
const fiche = (o, voulus) => () => aller({ vue: "fiche", oeuvre: pour(o), numero: voulus?.length === 1 ? voulus[0] : null });

/* ---------- à toi de décider : un clic suffit, et un non ne revient pas ---------- */
const prendre = (d, mieux, signature = "", dit = "", fin = false) => () => geste(repondu(d, { cherche: true }), () => api(`demandes/${d.id}/chercher`, "POST", { forcer: true, signature, fin }), dit || (mieux ? "Le remplacement se prépare. L'ancien exemplaire partira une fois le nouveau rangé." : "Téléchargement demandé"));
const refuser = (d, dit, plus) => geste(repondu(d, plus), () => api(`demandes/${d.id}/refuser`, "POST"), dit);
/* une seule des propositions a sa réponse, les autres attendent la leur */
const saufUne = (d, x) => d.propose.length > 1 ? changer(d, y => { y.propose = y.propose.filter(z => z.signature !== x.signature); }) : repondu(d, { message: "", prochain: 0 });
const aPart = (d, x) => () => geste(saufUne(d, x), () => api(`demandes/${d.id}/a-part`, "POST", { signature: x.signature }), `${x.livre.titre}${x.livre.auteurs.length ? ` de ${x.livre.auteurs[0]}` : ""} arrive à part. Le tien est toujours cherché.`);
const pasLui = (d, x) => () => geste(saufUne(d, x), () => api(`demandes/${d.id}/refuser`, "POST", { signature: x.signature }), "Celui-là ne reviendra pas");
/* un livre qui ressemble à celui demandé : c'est lui, ce n'est pas lui mais il est le bienvenu, ou non */
const reponses = (d, x) => [{ nom: "C'est lui", f: prendre(d, false, x.signature), fin: true }, { nom: "Pas lui, mais je le prends", f: aPart(d, x) }, { nom: "Non", f: pasLui(d, x) }];
/* seul l'audio existe : il arrive à part et le livre reste cherché, ou tu l'attends et l'audio ne revient plus */
const enAudio = (d, x) => [{ nom: "L'audio en attendant", f: x.livre ? aPart(d, x) : () => geste(repondu(d, { message: "", prochain: 0 }), () => api(`demandes/${d.id}/chercher`, "POST", { forcer: true, signature: x.signature }), "L'audio arrive, le livre est toujours cherché"), fin: true }, { nom: "Attendre le livre", f: () => refuser(d, "Seul le livre est cherché", { message: "", prochain: 0 }), fin: true }];
/* ou l'audio suffit, et le livre n'est plus cherché */
const audioSuffit = (d, x) => ({ signe: "coche", nom: "L'audio me suffit", detail: "Tomarr ne cherchera plus le livre", f: () => geste(y => { y.demandes = y.demandes.filter(z => z.id !== d.id); }, () => x.livre ? api(`demandes/${d.id}/a-part`, "POST", { signature: x.signature, fin: true }) : api(`demandes/${d.id}/chercher`, "POST", { forcer: true, signature: x.signature, fin: true }), "L'audio arrive") });
const langueSuffit = d => ({ signe: "coche", nom: `${majuscule(laLangue(d.anglais))} me suffit`, detail: `Tomarr ne cherchera plus ${laLangue(d.veut)}`, f: prendre(d, false, "", `${majuscule(laLangue(d.anglais))} arrive`, true) });
/* un geste écrit une fois sert à la carte et à la fenêtre qui compare */
const boutons = (l, plein = true) => l.map((g, k) => vif(g.nom, () => g.f(), !k && plein ? "bouton" : "bouton doux"));
const nomDe = o => o.serie && o.est_serie ? o.serie : o.titre;
/* ce qui est demandé, face à ce que Tomarr a trouvé */
const face = (d, question, l) => comparer(nomDe(d.oeuvre), d.propose.map((x, k) => ({ nom: x.livre?.titre || `Version ${k + 1}`, de: `comparer/demande/${d.id}?signature=${encodeURIComponent(x.signature)}`, question, cle: x, gestes: () => [...l(x), { nom: "Choisir moi-même", f: fiche(d.oeuvre, d.voulus), lien: true, fin: true }] })));
/* en haut à droite, de quoi regarder et le reste ; en bas, tes réponses, toujours à la même place. `fort` : regarder vient d'abord, rien ne permet encore de conseiller */
const coin = (voir, plus, { nom = "Comparer", fort } = {}) => (voir || plus) && h("div", { class: "actions-carte" }, voir && h("button", { type: "button", class: "voir-deux" + (fort ? " fort" : ""), title: nom, "aria-label": nom, onclick: voir }, icone("deux"), h("span", {}, nom)), plus && petitVif("points", "Plus", plus));
function candidat(d, x, seul) {
  const l = x.livre;
  return h("div", { class: "candidat" }, h("p", { title: x.titre }, h("b", { translate: "no" }, l.titre), l.auteurs.length > 0 && `, ${l.auteurs.join(", ")}`, h("small", {}, [x.taille && taille(x.taille), x.direct ? "téléchargement direct" : pluriel(x.sources || 0, "seed"), x.langue && x.langue !== d.veut && parlee(x.langue) && `en ${parlee(x.langue)}`].filter(Boolean).join(", "))),
    h("div", { class: "actions" }, boutons(x.audio ? enAudio(d, x) : reponses(d, x), seul || x.audio)));
}
/* la deuxième langue des réglages s'en va, pour toutes les demandes */
async function plusJamais(d) {
  const { choix } = await api("reglages"); await api("reglages", "PUT", { choix: { langue: d.veut } });
  annoncer(`Tomarr ne proposera plus ${deLangue(d.anglais)}`, false, ["Annuler", async () => { await api("reglages", "PUT", { choix: { langue: choix.langue } }); await S.vues[S.ecran?.vue]?.rafraichir?.(); }]);
}
const pasEncore = d => ({ langue: d.veut, message: `Pas encore trouvé en ${parlee(d.veut)}` });
function propositions(d) {
  const o = d.oeuvre, p = d.propose, mieux = p.every(x => x.mieux);
  /* répondre à la question se fait en bas. Le reste, dont retirer la demande entière, ne se touche pas par erreur */
  const plus = !mieux && (() => plusDe(d, null, p[0].audio && audioSuffit(d, p[0]), d.anglais && langueSuffit(d), d.anglais && d.jamais && admin() && { signe: "langues", nom: `Plus jamais ${deLangue(d.anglais)}`, detail: "Pour toutes les demandes", f: () => plusJamais(d) }));
  const edition = p[0].edition, doute = p[0].doute, audio = p[0].audio;
  if (p[0].livre) {
    const question = audio ? "Pas encore trouvé en livre, mais il existe en audio" : p.length > 1 ? "Introuvable. L'un de ceux-là te va ?" : doute === "autre auteur" ? "Même titre, mais un autre auteur" : "Rien sous ce titre exact, est-ce celui-ci ?";
    return h("li", { class: "carte", "data-g": o.genre }, couv(o, fiche(o, d.voulus), imagesDe(d)), h("div", { class: "corps-carte" }, tete(o, o.auteurs?.length ? o.auteurs[0] : null), qui(d.qui, d.cree, d), h("p", { class: "question" }, question), p.map(x => candidat(d, x, p.length === 1)),
      p.length > 1 && h("div", { class: "actions" }, vif("Aucun", () => refuser(d, "Ceux-là ne reviendront pas", { message: "", prochain: 0 })))), coin(!audio && (() => face(d, question, y => reponses(d, y))), plus));
  }
  const question = edition ? `Introuvable dans l'édition demandée, mais trouvé en ${edition.replace(/^(Édition|Intégrale)/, m => m.toLowerCase())}` : audio ? "Pas encore trouvé en livre, mais il existe en audio" : doute === "autre auteur" ? "Même titre, mais pas signé du même nom. Est-ce celui-ci ?" : doute ? "Rien sous ce titre exact, est-ce celui-ci ?" : mieux ? `Une meilleure version existe, ${p[0].raison}` : d.anglais ? `Trouvé en ${parlee(d.anglais)}, pas en ${parlee(d.veut)}` : p.length > 1 ? `${p.length} versions trouvées` : "Une version trouvée";
  const non = (dit, plus = { message: "", prochain: 0 }) => () => refuser(d, dit, plus), oui = nom => ({ nom, f: prendre(d, mieux), cote: mieux ? "droite" : "", fin: true });
  /* sur toutes les cartes, prendre est à gauche et refuser à droite */
  const gestes = mieux ? [oui("Remplacer"), { nom: "Garder le mien", f: () => refuser(d, "Tu gardes le tien, cette question ne reviendra pas"), cote: "gauche", fin: true }]
    : edition ? [oui("Prendre cette édition"), { nom: "Non, l'édition demandée", f: non("Cette édition ne sera plus proposée"), fin: true }]
    : audio ? enAudio(d, p[0])
    : doute ? [oui("Oui, c'est lui"), { nom: "Non", f: non("Celui-là ne reviendra pas"), fin: true }]
    : d.anglais ? [{ nom: d.releve ? `${majuscule(laLangue(d.anglais))} en attendant` : `Prendre ${laLangue(d.anglais)}`, f: prendre(d, false, "", `${majuscule(laLangue(d.anglais))} arrive${d.releve ? `. Tomarr guette toujours ${laLangue(d.veut)}.` : ""}`), fin: true }, { nom: `Attendre ${laLangue(d.veut)}`, f: non(`${o.titre} : seulement en ${parlee(d.veut)} désormais`, pasEncore(d)), fin: true }]
    : [oui("Télécharger"), { nom: "Pas celle-là", f: non("Celle-là ne reviendra pas, Tomarr en cherche une autre"), fin: true }];
  return h("li", { class: "carte", "data-g": o.genre }, couv(o, fiche(o, d.voulus), imagesDe(d)), h("div", { class: "corps-carte" }, tete(o, mieux ? null : d.voulus.length ? tirages(d.voulus) : null), qui(d.qui, d.cree, d), h("p", { class: "question" }, question),
    p.slice(0, d.anglais ? 1 : 3).map(x => h("p", { class: "quoi" }, h("span", {}, x.titre), h("small", {}, [x.taille && taille(x.taille), x.direct ? "téléchargement direct" : pluriel(x.sources || 0, "seed"), x.indexeur].filter(Boolean).join(", ")))), p.length > 3 && !d.anglais && h("p", { class: "quoi" }, h("small", {}, `et ${p.length - 3} de plus`)),
    h("div", { class: "actions" }, boutons(gestes))), coin(!audio && (() => face(d, question, () => gestes)), plus));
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
/* ce que l'ouverture des deux livres a dit, quand elle est faite et qu'elle dit la même chose pour tous */
function constat(l) {
  const v = l.map(y => y.tien?.vu), dit = v.map(z => z && verdict(z, "") && verdict(z, "") + z.conseil);
  return dit[0] && dit.every(z => z === dit[0]) ? { dit: verdict(v[0], ""), conseil: v[0].conseil } : null;
}
function depotsADecider(t) {
  const o = { ...t, titre: t.serie || t.titre }, x = t.depots, m = x[0].message, n = x.length > 1, repete = REPETE.test(m), doute = m.startsWith("À vérifier"), sansNumero = /numéro de ce tome/.test(m), inconnu = /ne l'a pas reconnu/.test(m), sait = repete ? constat(x) : null;
  const question = sait ? `${n ? "Tu les as déjà" : "Tu l'as déjà"}. ${sait.dit}` : repete ? dejaLa(x) : m, numerote = x.every(y => y.numero !== null);
  const trancher = (l, g, plus = () => ({})) => geste(y => { const z = y.dl.find(z => z.id === t.id), noms = l.map(k => k.nom); if (z) z.depots = g === "jeter" ? z.depots.filter(k => !noms.includes(k.nom)) : z.depots.map(k => noms.includes(k.nom) ? { ...k, etat: "force" } : k); }, async () => { for (const y of l) await api("depots/trancher", "POST", { nom: y.nom, geste: g, ...plus(y) }); },
    g === "jeter" ? l.length > 1 ? `${l.length} fichiers supprimés` : "Fichier supprimé" : g === "remplacer" ? l.length > 1 ? "Ils prendront la place des tiens une fois rangés" : "Il prendra la place du tien une fois rangé" : l.length > 1 ? "Grimmory va les ranger" : "Grimmory va le ranger");
  const ranger = nom => ({ nom, f: l => trancher(l || x, "ranger") }), jeter = nom => ({ nom, f: l => trancher(l || x, "jeter") }), numeroter = nom => ({ nom, champ: "Tome", f: (l, v) => trancher(l, "ranger", () => ({ numero: v })) });
  /* dans la fenêtre : garder l'un, l'autre, ou les deux */
  const choix = y => d => repete && d.gauche?.id ? [{ ...jeter("Garder le mien"), cote: "gauche" }, { nom: "Prendre le nouveau", f: l => trancher(l, "remplacer", z => ({ livre: z === y ? d.gauche.id : z.tien?.id })), cote: "droite" }, !m.startsWith("Un fichier du même nom") && ranger("Garder les deux")]
    : doute ? [ranger("C'est bien lui"), jeter("Ce n'est pas lui"), y.numero !== null && numeroter("C'est un autre tome")] : [sansNumero ? numeroter("Ranger") : ranger("Ranger quand même"), jeter("Supprimer"), inconnu && o.serie && numeroter("C'est ce tome")];
  const ouvrir = () => comparer(o.titre, x.map(y => ({ nom: y.numero !== null ? tirages([y.numero], lettre([y])) : y.nom, de: "comparer/depot?nom=" + encodeURIComponent(y.nom), question: m, cle: y, gestes: choix(y) })), !sansNumero);
  const sur = n ? `Supprimer les ${x.length} ?` : "Confirmer la suppression", oter = deuxFois("Supprimer", sur, () => trancher(x, "jeter"));
  /* le nouveau à la place du tien, ou les deux : la fenêtre n'est pas le seul endroit où répondre */
  const miens = x.map(y => y.tien?.id), nouveau = miens.every(Boolean) && new Set(miens).size === x.length;
  const suite = [repete && !m.startsWith("Un fichier du même nom") && { signe: "deux", nom: "Garder les deux", detail: n ? "Ils seront rangés à côté des tiens" : "Il sera rangé à côté du tien", f: () => trancher(x, "ranger") }, doute && numerote && { signe: "crayon", nom: n ? "Ce sont d'autres tomes" : "C'est un autre tome", detail: "Donner le bon numéro", f: ouvrir }, inconnu && o.serie && { signe: "crayon", nom: "C'est un tome de la série", detail: "Donner son numéro", f: ouvrir }].filter(Boolean);
  const gestes = repete ? [nouveau && vif(n ? "Prendre les nouveaux" : "Prendre le nouveau", () => trancher(x, "remplacer", z => ({ livre: z.tien.id })), sait?.conseil === "droite" ? "bouton" : "bouton doux"), vif(n ? "Garder les miens" : "Garder le mien", () => trancher(x, "jeter"), sait?.conseil === "gauche" ? "bouton" : "bouton doux")]
    : doute ? [...boutons(n ? [ranger("Ce sont bien eux"), jeter("Ce ne sont pas eux")] : [ranger("C'est bien lui"), jeter("Ce n'est pas lui")])] : sansNumero ? [vif(n ? "Donner leurs numéros" : "Donner son numéro", ouvrir, "bouton"), oter] : [vif("Ranger quand même", () => trancher(x, "ranger"), "bouton"), oter];
  const recu = "/api/comparer/couverture?nom=" + encodeURIComponent(x[0].nom);  // à défaut d'image du catalogue, celle du fichier
  return h("li", { class: "carte" + (doute && !n ? " a-comparer" : ""), "data-g": t.genre }, h("button", { type: "button", class: "vignette", "aria-label": "Comparer", onclick: ouvrir }, image([t.image, recu], o.titre)), doute && !n && h("button", { type: "button", class: "vignette", "aria-label": "Comparer", onclick: ouvrir }, image(recu, "Le fichier reçu")), h("div", { class: "corps-carte" }, tete(o, x.every(y => y.numero !== null) ? tirages(x.map(y => y.numero), lettre(x)) : n ? `${x.length} fichiers` : null), quiDe(t), h("p", { class: "question" }, question),
    h("div", { class: "actions" }, gestes)), coin(!sansNumero && ouvrir, suite.length > 0 && (() => ouvrirPlus(o.titre, suite)), { nom: inconnu ? "Regarder" : "Comparer", fort: repete && !sait?.conseil }));
}
/* la même version encore une fois, ou une autre. Sans demande derrière lui, personne d'autre ne le cherche */
const laDemande = t => trouver(t.demande);
const rate = t => h("li", { class: "carte", "data-g": t.genre }, h("span", { class: "vignette" }, image(t.image, t.titre)), h("div", { class: "corps-carte" }, tete({ ...t, titre: t.serie || t.titre }, t.numero !== null ? tirages([t.numero]) : null), quiDe(t), h("p", { class: "question ko" }, majuscule(t.message)), h("p", { class: "quoi" }, h("span", {}, t.version.titre)),
  h("div", { class: "actions" }, vif("Réessayer", () => geste(x => { const y = x.dl.find(z => z.id === t.id); if (y) Object.assign(y, { etat: "telechargement", message: "" }); }, () => api(`telechargements/${t.id}/reessayer`, "POST")), "bouton"), laDemande(t) ? vif("Chercher une autre version", () => geste(x => { x.dl = x.dl.filter(y => y.id !== t.id); }, () => api("telechargements/" + t.id, "DELETE"), "Tomarr cherche une autre version")) : vif("Oublier", () => retirerDl([t.id])))),
  coin(null, laDemande(t) && (() => plusDe(laDemande(t), null))));

/* la ronde a ouvert chaque livre rangé : voilà ceux qui ne sont pas les bons */
const lePareil = x => x.serie !== x.autre.serie || !x.serie ? `Les mêmes pages que ${x.autre.titre}` : x.autre.chapitre ? `Les mêmes pages que le chapitre ${num(x.autre.numero)}` : `Les mêmes pages que le tome ${num(x.autre.numero)}`;
function douteux(x) {
  const abime = ["pages", "ferme"].includes(x.mal), sans = y => { y.ronde = y.ronde.filter(z => z.id !== x.id); };
  const remplacer = y => () => geste(sans, () => api(`ronde/${y.id}/remplacer`, "POST"), abime ? "Un exemplaire sain est cherché. Le tien reste là en attendant." : "Il s'en va, le vrai est cherché");
  const garder = { nom: x.mal === "copie" ? "Garder les deux" : "Garder", f: () => geste(sans, () => api(`ronde/${x.id}/garder`, "POST"), "Gardé, cette question ne reviendra pas"), fin: true };
  /* deux exemplaires du même livre : il n'y a rien à chercher, seulement à en retirer un */
  const pareils = x.meme && x.titre.toLowerCase() === x.autre.titre.toLowerCase(), formats = pareils && x.format !== x.autre.format;
  const seul = (y, z) => ({ nom: !pareils ? `Ne garder que ${y.titre}` : formats ? `Ne garder que le ${y.format.toUpperCase()}` : y.id < z.id ? "Ne garder que le plus ancien" : "Ne garder que le plus récent", cote: y === x ? "gauche" : "droite", fin: true, f: () => geste(sans, () => api("livre/" + z.id, "DELETE"), "L'autre est retiré de ta bibliothèque") });
  const gestes = [...(x.meme ? (x.meilleur === x.id ? [seul(x, x.autre), seul(x.autre, x)] : [seul(x.autre, x), seul(x, x.autre)]) : x.mal === "copie" ? [x, x.autre].map((y, k) => ({ nom: x.serie && x.serie === x.autre.serie ? `Remplacer le ${num(y.numero)}` : `Remplacer ${y.titre}`, f: remplacer(y), cote: k ? "gauche" : "droite", fin: true })) : [{ nom: "Remplacer", f: remplacer(x), fin: true }]), garder];
  const dit = x.meme ? "Tu as ce livre deux fois" : x.mal === "copie" ? lePareil(x) : x.mal === "ferme" ? "Le fichier est abîmé" : x.mal === "pages" ? pluriel(x.pages, "page illisible", "pages illisibles") : majuscule(x.dit);
  const ouvrir = () => comparer(x.serie || x.titre, [{ nom: "", de: "comparer/livre/" + x.id, question: dit, gestes: () => gestes }]);
  return h("li", { class: "carte", "data-g": x.genre }, couv(x, () => aller({ vue: "livre", id: x.id })), h("div", { class: "corps-carte" }, tete({ genre: x.genre, titre: x.serie || x.titre }, x.serie ? tirages([x.numero], x.chapitre ? "Ch. " : "T") : null), h("p", { class: "question" }, dit),
    h("div", { class: "actions" }, boutons(gestes, x.mal !== "copie" || !!x.meme))), coin(x.mal !== "ferme" && ouvrir, null, { nom: abime ? "Regarder" : "Comparer", fort: x.mal === "copie" }));
}

/* ---------- en route : une carte, un trait qui avance ---------- */
/* des chapitres ne sont pas des tomes : leur fichier le dit */
const lettre = depots => (depots || []).some(x => /\bCh\. ?\d/.test(x.nom || "")) ? "Ch. " : "T";
const signe = d => d.chapitres ? "Ch. " : "T";
/* les tomes en peu de mots : ils tiennent sous une couverture */
function lesTomes(l, sorte = "T") { const n = (l || []).filter(x => x !== null && x !== undefined), t = tirages(n, sorte); return t.length <= 15 ? t : pluriel(n.length, sorte === "T" ? "tome" : "chapitre"); }
/* tout ce qui touche à une demande, au même endroit. `dit` : où elle en est, en entier */
function plusDe(d, dit, ...l) {
  const o = d.oeuvre, un = o.est_serie && d.voulus.length === 1 ? ` T${num(d.voulus[0])}` : "";
  const rang = { noeud: h("div", { class: "bascule haute" }, h("span", {}, "Priorité"), segments("Priorité", PRIORITES, String(d.priorite), v => geste(changer(d, y => { y.priorite = +v; }), () => api("demandes/" + d.id, "PATCH", { priorite: +v })))) };
  ouvrirPlus(nomDe(o), [dit && { noeud: h("p", { class: "dit" }, dit) }, ...l, { signe: "loupe", nom: "Chercher à la main", detail: "Voir tout ce que tes sources proposent", f: () => chercherMain(nomDe(o) + un, o) },
    admin() && !moi().seul && { signe: "personne", nom: "Changer qui l'a demandé", detail: d.qui.join(", ") || "Sans nom", f: () => changerQui(d) }, rang, { signe: "croix", nom: "Retirer cette demande", f: () => retirerDemande(d) }]);
}
const jauge = (part, muet) => h("span", { class: "jauge" + (muet ? " muet" : ""), role: "progressbar", "aria-label": "Avancée", "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(Math.round(part * 100)) }, h("i", { style: `width:${Math.max(1.5, part * 100).toFixed(1)}%` }));
const trajet = (o, { face, tomes, part, muet, dit, gens, geste: g }) => h("li", { class: "trajet", "data-g": o.genre }, face, h("div", {}, tete(o, tomes), jauge(part, muet), h("p", {}, dit), gens), g);
function enRoute(d) {
  const o = d.oeuvre, t = d.telechargements, prepare = t.filter(x => x.etat === "preparation"), part = t.reduce((s, x) => s + (x.etat === "preparation" ? 1 : x.progres), 0) / t.length, muets = t.filter(x => x.muet), arrive = [...new Set(t.flatMap(x => x.attendus))];
  const dit = muets.length === t.length ? `${majuscule(muets[0].message)}. Tomarr cherche une autre version.` : prepare.length === t.length ? majuscule(prepare[0].message || "Préparation des fichiers") : [`${Math.floor(part * 100)} %`, t.length > 1 && `${t.length} téléchargements`, minuscule(t.find(x => x.message && !x.muet)?.message)].filter(Boolean).join(", ");
  return trajet({ ...o, titre: nomDe(o) }, { face: couv(o, fiche(o, d.voulus), imagesDe(d)), tomes: arrive.length ? tirages(arrive, signe(d)) : null, part, muet: muets.length === t.length, dit: [dit, dite(d)], gens: qui(d.qui, d.cree, d), geste: petitVif("points", "Plus", () => plusDe(d)) });
}
function dlSeul(t) {
  const range = t.etat === "termine", n = (t.depots || []).filter(x => ["attente", "force"].includes(x.etat)).length, faits = (t.depots || []).filter(x => x.etat === "range").length;
  const dit = range ? `Grimmory lit ${n > 1 ? `${n} fichiers` : "le fichier"}${faits ? `, ${faits} déjà rangé${faits > 1 ? "s" : ""}` : ""}` : t.etat === "preparation" ? majuscule(t.message || "Préparation des fichiers") : [`${Math.floor(t.progres * 100)} %`, minuscule(t.message)].filter(Boolean).join(", ");
  const num_ = range ? t.depots.map(x => x.numero) : t.numero !== null ? [t.numero] : t.attendus;
  return trajet({ ...t, titre: t.serie || t.titre }, { face: h("span", { class: "vignette" }, image(t.image, t.titre)), tomes: num_.length && num_.every(x => x !== null) ? tirages(num_, lettre(t.depots)) : null, part: range ? faits / (faits + n) || 1 : t.etat === "preparation" ? 1 : t.progres, muet: t.muet, dit, gens: quiDe(t),
    geste: t.etat === "telechargement" && petitVif("croix", "Ne plus suivre ce téléchargement", () => retirerDl([t.id])) });
}

/* ---------- en couverture : ce qui se cherche, ce qui est arrivé, ce que tu suis ---------- */
/* `sous` : quoi ; `dit` : où ça en est ; `geste` : le seul bouton, [signe, nom, f] */
function affiche(o, { nom = nomDe(o), vers, sous, dit, ton = "", gens = [], geste: g, rond, img = o.image }) {
  const dos = h("span", { class: "dos" }, rond ? visage(null, nom) : image(img, nom, false, "petite", o.auteurs?.[0]), gens.length > 0 && !moi().seul && tetes(gens));
  return h("li", { class: "livre demandee" + (o.genre === "audio" || rond ? " carre" : ""), "data-g": o.genre }, h(vers ? "button" : "div", { type: vers ? "button" : null, class: "ouvrir", onclick: vers }, dos, h("span", { class: "nom", translate: "no", title: nom }, nom), h("span", { class: "qui" }, sous || " "), dit && h("span", { class: "ou-ca-en-est " + ton }, dit)),
    g && h("button", { type: "button", class: "plus", title: g[1], "aria-label": `${g[1]} : ${nom}`, onclick: g[2] }, icone(g[0])));
}
/* peu partagée : Tomarr ne la prend pas seul, mais c'est à toi de voir */
const quandMeme = (d, v) => ({ signe: "telecharger", nom: v.tomes.length ? `Prendre ${v.tomes.length > 1 ? "" : "le "}${tirages(v.tomes, signe(d))} quand même` : "Prendre quand même", detail: [pluriel(v.sources || 0, "seed"), v.taille && taille(v.taille), v.langue && v.langue !== d.veut && parlee(v.langue) && `en ${parlee(v.langue)}`, v.indexeur].filter(Boolean).join(", "),
  f: () => geste(changer(d, y => { y.cherche = true; y.faible = []; }), () => api(`demandes/${d.id}/chercher`, "POST", { forcer: true, signature: v.signature }), "Téléchargement demandé. Avec si peu de seeds, il peut durer longtemps.") });
function enRecherche(d) {
  const o = d.oeuvre, m = d.message, sort = /^Sort le/.test(m), rare = d.faible.length > 0, langue = /^Pas encore trouvé en /.test(m);
  const encours = d.cherche || !d.pret && !m && !d.file, essai = d.prochain && !sort ? `Essai ${dans(d.prochain)}` : "";
  const dit = encours ? "Recherche en cours" : d.file ? d.file > 3 ? `En file, ${d.file - 1} avant` : "Bientôt son tour" : sort ? m : rare ? "Trop peu de seeds" : langue ? `Pas encore en ${parlee(d.veut)}` : essai || "En attente";
  const entier = encours ? "Recherche en cours" : d.file ? `En file, encore ${pluriel(Math.max(1, d.file - 1), "demande")} avant.` : [m, essai && !/nouvel essai/.test(m) && essai].filter(Boolean).join(". ");
  return affiche(o, { img: imagesDe(d), vers: fiche(o, d.voulus), sous: o.est_serie ? lesTomes(d.voulus, signe(d)) || "Toute la série" : o.auteurs?.[0], dit, ton: rare && !encours && !d.file ? "attention" : "", gens: d.qui,
    geste: ["points", "Plus", () => plusDe(d, entier, ...(encours ? [] : d.faible.slice(0, 4).map(v => quandMeme(d, v))), !d.cherche && !sort && { signe: "recharger", nom: "Relancer la recherche", f: () => geste(changer(d, y => { y.cherche = true; }), () => api(`demandes/${d.id}/chercher`, "POST", {})) }, PARLEES.some(l => l[0] === d.langue) && { signe: "langues", nom: "Accepter une autre langue", detail: `En ${parlee(d.langue)} seulement pour l'instant`, f: () => geste(changer(d, y => { y.langue = ""; y.message = ""; }), () => api("demandes/" + d.id, "PATCH", { langue: "" }), `${o.titre} : une autre langue est de nouveau acceptée`) },
      d.officiel && { signe: "webtoon", nom: `${d.officiel.gratuit ? "À lire gratuitement" : "À lire"} sur ${d.officiel.site}`, detail: d.officiel.langue === "en" && d.veut !== "en" ? "En anglais" : null, href: d.officiel.url })] });
}
function arrives(l) {  /* un livre par couverture, même quand ses tomes sont venus en plusieurs fois */
  const m = new Map();
  for (const t of l) { const k = t.genre + (t.serie || t.titre), d = trouver(t.demande), x = m.get(k) || { ...t, titre: t.serie || t.titre, nums: [], ids: [], manque: [], gens: [], alertes: new Set() }; x.ids.push(t.id); x.fiche ||= d?.oeuvre || t.oeuvre; for (const n of d?.qui || []) if (!x.gens.includes(n)) x.gens.push(n); if (t.manque) x.manque.push(t.id); x.lettre = x.lettre === "T" ? "T" : lettre(t.depots); x.nums.push(...(t.depots.length ? t.depots.filter(y => y.etat === "range").map(y => y.numero) : t.numero !== null ? [t.numero] : t.attendus)); if (t.message) x.alertes.add(t.message); m.set(k, x); }
  return [...m.values()].sort((a, b) => (b.manque.length > 0) - (a.manque.length > 0));  // d'abord ce à quoi il manque quelque chose
}
function arrive(x) {
  const nums = [...new Set(x.nums.filter(n => n !== null && n !== undefined))], alerte = [...x.alertes][0], o = x.fiche;
  const oublier = { signe: "croix", nom: "Retirer de la liste", f: () => retirerDl(x.ids, () => api("telechargements/vider", "POST", { ids: x.ids })) };
  const reprendre = x.manque.length > 0 && { signe: "recharger", nom: "Reprendre ce qui manque", f: () => geste(y => { for (const z of y.dl) if (x.manque.includes(z.id)) Object.assign(z, { etat: "telechargement", message: "", manque: 0 }); }, async () => { for (const i of x.manque) await api(`telechargements/${i}/reessayer`, "POST"); }, "Tomarr reprend seulement ce qui manque") };
  return affiche(x, { nom: x.titre, vers: o && (() => aller({ vue: "fiche", oeuvre: pour(o), numero: null })), sous: lesTomes(nums, x.lettre) || o?.auteurs?.[0], dit: alerte ? majuscule(alerte) : majuscule(jours(x.maj || x.cree)), ton: alerte ? "attention" : "", gens: x.gens,
    geste: alerte || reprendre ? ["points", "Plus", () => ouvrirPlus(x.titre, [alerte && { noeud: h("p", { class: "dit" }, majuscule(alerte)) }, reprendre, oublier])] : [oublier.signe, oublier.nom, oublier.f] });
}
function suivie(d) {
  const o = d.oeuvre, a = d.avenir[0];
  return affiche(o, { img: imagesDe(d), vers: fiche(o), sous: d.total ? `${d.eus} sur ${d.total}` : o.auteurs?.[0], dit: a ? `T${num(a.numero)} le ${dateFr(a.date)}` : "", gens: d.qui,
    geste: ["cloche", "Ne plus suivre", () => geste(changer(d, y => { y.suivre = false; if (y.etape === "suivie") y.etape = "finie"; }), () => api("demandes/" + d.id, "PATCH", { suivre: false }), `Tu ne suis plus ${o.titre}`, false, ["Annuler", () => geste(changer(d, y => { y.suivre = true; }), () => api("demandes/" + d.id, "PATCH", { suivre: true }))])] });
}
const veille = v => affiche(v, { nom: v.titre, vers: () => window.open(v.url, "_blank", "noopener,noreferrer"), sous: v.nom, dit: v.message ? majuscule(v.message) : pluriel(v.nombre, "chapitre"), ton: v.message ? "attention" : "", geste: ["cloche", "Ne plus suivre", () => geste(x => { x.veilles = x.veilles.filter(y => y.id !== v.id); }, () => api("veilles/" + v.id, "DELETE"), `Tu ne suis plus ${v.titre}`)] });
function auteur(a) {
  const n = a.nouveautes[0];
  return affiche({ genre: { livre: "livre", audio: "audio" }[a.famille] || "bd" }, { nom: a.nom, rond: true, vers: () => aller({ vue: "auteur", nom: a.nom, famille: a.famille, ref: a.ref }), sous: n?.date ? dateFr(n.date) : "", dit: a.message || n?.titre || (a.pret ? "Rien de nouveau" : "Lecture de ses livres…"), gens: a.qui,
    geste: ["cloche", "Ne plus suivre", () => geste(x => { x.auteurs = x.auteurs.filter(y => y.id !== a.id); }, () => api("auteurs/" + a.id, "DELETE"), `Tu ne suis plus ${a.nom}`)] });
}
const finie = d => affiche(d.oeuvre, { img: imagesDe(d), vers: fiche(d.oeuvre), sous: d.oeuvre.auteurs?.[0], gens: d.qui, geste: ["croix", "Oublier cette demande", () => retirerDemande(d)] });

/* ---------- des listes dont seules les lignes qui changent sont redessinées ---------- */
export function tableau() {
const blocs = new Map(), lignes = new Map();
return function bloc(cle, titre, l, o = {}) {
  const { aide, signe, plie, outil, total, court, nu, classe = "suivis" + (cle === "decider" ? " cartes" : "") } = o;
  let b = blocs.get(cle);
  if (!b) {
    b = { liste: niveler(h("ul", { class: classe })), n: h("span", { class: "nombre" }), suite: h("button", { type: "button", class: "lien tous", onclick: () => { b.tout = true; bloc(cle, titre, b.l, o); } }) };
    const haut = h("h2", {}, signe && icone(signe), titre, b.n);
    b.e = plie ? h("details", { class: "volet" }, h("summary", {}, haut), aide && h("p", { class: "dit" }, aide), b.liste, b.suite) : h("section", { class: "volet" }, b.tete = h("div", { class: "volet-tete" }, haut, outil), aide && h("p", { class: "dit" }, aide), b.liste, b.suite);
    blocs.set(cle, b);
  }
  b.n.textContent = total ?? l.length; b.e.hidden = !l.length; b.l = l; if (b.tete) b.tete.hidden = !!nu; b.liste.className = classe;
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
/* ---------- cinq états, et de quoi retrouver une demande ---------- */
const ETATS = [["decider", "À décider"], ["route", "En route"], ["cherche", "En recherche"], ["arrives", "Arrivés"], ["suivis", "Suivis"]];
const CALME = { decider: ["Rien à décider", "Quand Tomarr hésite entre deux livres, il te le demande ici."], route: ["Rien en route", "Les téléchargements en cours s'affichent ici."], cherche: ["Tout est trouvé", "Aucune demande n'attend sa version."], arrives: ["Rien de nouveau", "Ce qui vient d'être rangé s'affiche ici."], suivis: ["Rien de suivi", "Sur la page d'une série, « Suivre » fait venir chaque nouveau tome tout seul."] };
const TRIS = { recent: ["Plus récentes", (a, b) => b.cree - a.cree], titre: ["De A à Z", (a, b) => nomDe(a.oeuvre).localeCompare(nomDe(b.oeuvre), "fr")], essai: ["Prochain essai", (a, b) => (a.prochain || 9e12) - (b.prochain || 9e12)] };
/* ce qu'une ligne a pour noms et pour catégorie, demande, téléchargement ou auteur */
const nomsDe = x => sansAccent([x.oeuvre?.serie, x.oeuvre?.titre, x.serie, x.titre, x.nom, ...(x.oeuvre?.auteurs || x.auteurs || [])].filter(Boolean).join(" ")), genreDe = x => x.oeuvre?.genre || x.genre || { livre: "livre", audio: "audio" }[x.famille] || "bd";
const garder = () => history.replaceState({ ...history.state, ...vu, qui: choisi }, "");
/* une liste de choix qui se met à jour sans se refermer sous la main */
function choix(e, options, valeur) {
  const c = JSON.stringify([options, valeur]); e.hidden = options.length < 3; e.classList.toggle("actif", !!valeur && valeur !== options[0][0]);
  if (e.dataset.cle === c || document.activeElement === e) return; e.dataset.cle = c; e.replaceChildren(...options.map(([v, n]) => h("option", { value: v, selected: v === valeur }, n)));
}
const compter = (l, f) => { const n = new Map(); for (const x of l) for (const k of [f(x)].flat()) if (k) n.set(k, (n.get(k) || 0) + 1); return n; };
const peindre = () => fixe(composer);
function composer() {
  const zone = document.getElementById("a-faire"), page = zone?.closest(".page"); if (!zone || !donnees) return;
  const trouver = page.querySelector(".trouver"), [parGenre, parQui, parTri] = page.querySelectorAll(".filtres select"), outils = page.querySelector(".outils");
  const parPersonne = compter([...donnees.demandes, ...(donnees.souhaits?.attente || [])], x => x.qui); if (!parPersonne.has(choisi)) choisi = "";
  const siens = deLui(donnees), parSorte = compter(siens.demandes, genreDe); if (vu.genre && !parSorte.has(vu.genre)) vu.genre = "";
  const cherche_ = sansAccent(vu.q || "").trim().split(/\s+/).filter(Boolean), garde = l => l.filter(([, x]) => (!vu.genre || genreDe(x) === vu.genre) && (!cherche_.length || cherche_.every(m => nomsDe(x).includes(m))));
  const { par, decider, route, venus } = repartir(siens), tri = TRIS[vu.tri] || TRIS.recent, ordre = l => l.sort((a, b) => (vu.tri ? 0 : b[1].priorite - a[1].priorite || /^Sort le/.test(a[1].message) - /^Sort le/.test(b[1].message)) || tri[1](a[1], b[1])), mur = { classe: "mur" + (vu.genre === "audio" ? " carres" : ""), court: 140 };
  const l = {
    decider: [["decider", "À décider", garde(decider), { classe: "suivis cartes deux" }]], route: [["route", "En route", garde(route), { classe: "trajets" }]],
    cherche: [["cherche", "En recherche", garde(ordre(par("cherche", enRecherche))), { ...mur, aide: donnees.auto ? null : "Chaque version trouvée te sera proposée." }]],
    arrives: [["arrives", "Arrivés", garde(venus.map(x => ["a" + x.ids[0], x, arrive])), mur], ["finies", "Demandes terminées", garde(par("finie", finie)), { ...mur, plie: true, aide: "Tout est là. Tomarr regarde de temps en temps s'il existe mieux." }]],
    suivis: [["suivies", "Séries", garde(ordre(siens.demandes.filter(x => x.suivre).map(x => ["v" + x.id, x, suivie]))), mur], ["auteurs", "Auteurs", garde(siens.auteurs.map(a => ["u" + a.id, a, auteur])), { ...mur, classe: "mur carres" }], ["veilles", "Depuis un lien", garde((siens.veilles || []).map(v => ["l" + v.id, v, veille])), mur]],
  };
  const combien = k => l[k].reduce((n, [c, , x]) => n + (c === "finies" ? 0 : x.length), 0), la = vu.onglet || ETATS.find(([k]) => combien(k))?.[0] || "decider", partout = cherche_.length > 0; vu.onglet = la;
  /* en cherchant un nom, tous les états répondent à la fois : on ne devine pas où il est */
  const vus = partout ? ETATS.flatMap(([k, nom]) => l[k].map(([c, n, x, o], i) => [c, k === "suivis" && !i ? "Séries suivies" : c === "auteurs" ? "Auteurs suivis" : n, x, { ...o, plie: false }])) : l[la], pleins = vus.filter(x => x[2].length);
  const onglets = page.querySelector(".etats"), cle = JSON.stringify([ETATS.map(([k]) => combien(k)), la, partout]);
  if (onglets.dataset.cle !== cle) { onglets.dataset.cle = cle; const tenait = onglets.contains(document.activeElement);
    onglets.replaceChildren(...ETATS.map(([k, nom]) => h("button", { type: "button", "data-id": k, class: combien(k) ? "" : "vide", "aria-pressed": String(!partout && k === la), onclick: () => { vu.onglet = k; if (vu.q) { vu.q = ""; trouver.querySelector("input").value = ""; } garder(); composer(); } }, h("b", {}, String(combien(k))), h("span", {}, nom)))); if (tenait) onglets.querySelector("[aria-pressed=true]")?.focus(); }
  const sections = pleins.map(([c, n, x, o]) => bloc(c + (partout ? "-partout" : ""), n, x, { ...o, nu: !partout && (c === "arrives" || pleins.length === 1 && c !== "finies") }));
  const rien = !sections.length && (partout || vu.genre || choisi ? h("div", { class: "rien" }, h("h2", {}, partout ? `Aucune demande « ${vu.q.trim()} »` : "Rien avec ce filtre")) : !donnees.demandes.length && !donnees.dl.length && !donnees.auteurs.length ? h("div", { class: "rien" }, h("h2", {}, "Rien de demandé"), h("p", {}, "Touche + sur une couverture : Tomarr trouve le livre et le range."), h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "decouvrir" }) }, "Découvrir")) : h("div", { class: "rien" }, h("h2", {}, CALME[la][0]), h("p", {}, CALME[la][1])));
  const voulu = rien ? [rien] : sections; if (rien ? zone.dataset.rien !== la + vu.q + vu.genre + choisi || !zone.querySelector(".rien") : zone.children.length !== voulu.length || voulu.some((e, i) => zone.children[i] !== e)) zone.replaceChildren(...voulu); zone.dataset.rien = rien ? la + vu.q + vu.genre + choisi : "";
  choix(parGenre, [["", "Catégorie"], ...GENRES.slice(1).filter(([g]) => parSorte.has(g)).map(([g, n]) => [g, `${n} (${parSorte.get(g)})`])], vu.genre || ""); parGenre.hidden = parSorte.size < 2;
  choix(parQui, [["", "Tout le monde"], ...[...parPersonne].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([n, k]) => [n, `${n} (${k})`])], choisi); choix(parTri, Object.entries(TRIS).map(([k, [n]]) => [k, n]), vu.tri || "recent");
  page.querySelector(".filtres").hidden = peu(donnees.demandes.length < 8);
  /* le geste qui vaut pour toute la liste */
  const cherchees = choisi ? l.cherche[0][2].map(x => x[1].id) : [], ids = l.arrives[0][2].flatMap(x => x[1].ids), c = [la, partout, choisi, la === "decider" ? decider.length : la === "cherche" ? cherchees : ids].join();
  if (outils.dataset.cle !== c) { outils.dataset.cle = c; outils.replaceChildren(...[!partout && (la === "decider" ? toutRefuser(l.decider[0][2]) : la === "cherche" && cherchees.length > 1 ? toutRetirer(cherchees) : la === "arrives" && ids.length > 1 && h("button", { type: "button", class: "lien", onclick: () => retirerDl(ids, () => api("telechargements/vider", "POST", { ids })) }, "Vider la liste"))].filter(Boolean)); }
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
  donnees = gardees?.a === moi().id ? gardees.d : null; bloc = tableau(); choisi = e?.qui || ""; vu = { onglet: e?.onglet || "", genre: e?.genre || "", tri: e?.tri || "", q: e?.q || "" };
  const liste = (nom, f, dit) => h("select", { class: "champ", "aria-label": nom, hidden: !dit, onchange: x => { f(x.target.value); x.target.blur(); garder(); composer(); } }, dit && h("option", {}, dit)); let t = 0;
  const champ = h("input", { class: "champ", type: "search", value: vu.q, placeholder: "Trouver une demande", "aria-label": "Trouver une demande", autocomplete: "off", spellcheck: "false", oninput: () => { clearTimeout(t); t = setTimeout(() => { vu.q = champ.value; garder(); composer(); }, 140); } });
  const zone = h("div", { id: "a-faire" }, enAttendant());
  const j = cadre("demandes", h("div", { class: "page" }, h("div", { class: "titre" }, h("h1", {}, "Demandes"), h("button", { type: "button", class: "bouton doux", onclick: () => chercherMain() }, icone("loupe"), "Chercher à la main")),
    h("div", { class: "etats", role: "group", "aria-label": "Où en sont les demandes ?" }, ETATS.map(([, nom]) => h("button", { type: "button", class: "vide", disabled: true }, h("b", {}, "\u00a0"), h("span", {}, nom)))), h("div", { class: "filtres", hidden: peu() }, h("label", { class: "trouver" }, icone("loupe"), champ), liste("Catégorie", v => { vu.genre = v; }, "Catégorie"), liste("Demandé par", v => { choisi = v; }), liste("Trier", v => { vu.tri = v === "recent" ? "" : v; }, TRIS.recent[0]), h("span", { class: "outils" })), zone)); couleur(null); S.ecran.montrer = d => { donnees = d; gardees = { a: moi().id, d }; peindre(); }; if (donnees) composer();
  const siens = bloc; S.ecran.revenir = () => { const x = history.state || {}; bloc = siens; choisi = x.qui || ""; vu = { onglet: x.onglet || "", genre: x.genre || "", tri: x.tri || "", q: x.q || "" }; vueDemandes.rafraichir(); };  // ces blocs-là sont ceux de cette page
  try { await lire(); } catch (x) { if (j === S.jeton) zone.replaceChildren(h("p", { class: "dit ko" }, x.message)); }
  suivre();
}
vueDemandes.rafraichir = () => (S.ecran?.lire ? S.ecran.lire() : lire()).catch(() => {});
S.vues.demandes = vueDemandes;
S.vues.telechargements = vueDemandes;
