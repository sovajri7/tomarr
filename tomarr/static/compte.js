import { LANGUE, LOC, tr, changerLangue } from "./langue.js";
import { S, PARLEES, parlee, h, api, annoncer, majuscule, cadre, couleur, icone, fenetre, aller, admin, moi, pastille, demonter, monter, masquer, teinte, oublierEcrans, jours, pluriel, retour } from "./outils.js";
import { oublierRayons } from "./decouvrir.js";
import { ecarter } from "./cartes.js";
import { organiser } from "./organiser.js";
import { oublierBiblio } from "./biblio.js";
import { gardes, rendre, toutOublier } from "./hors.js";

/* ---------- ce que les pages de réglages partagent ---------- */
export const ROLES = { utilisateur: ["Lecteur", "Lit tout, et fait des demandes."], moderateur: ["Modérateur", "Accepte les demandes, choisit les versions et corrige les fiches."], admin: ["Admin", "Peut tout faire, y compris les réglages et les comptes."] };
export const champ = (nom, valeur, extra = {}, aide) => { const i = h("input", { class: "champ", value: valeur ?? "", autocomplete: "off", spellcheck: "false", ...extra }); return [i, h("label", { class: extra.large ? "large" : "" }, nom, i, aide && h("small", {}, aide))]; };
export const dire = (e, t, c) => { e.className = "dit " + (c || ""); e.textContent = t; };
export function formulaire(titre, aide, champs, envoyer, texte = "Tester et enregistrer") {
  const d = fenetre(titre), dit = h("p", { class: "dit", role: "status" }), b = h("button", { class: "bouton" }, texte);
  d.append(h("form", { class: "colonne", onsubmit: async e => { e.preventDefault(); b.disabled = true; dire(dit, "Un instant…"); try { const t = await envoyer(dit); if (t) { annoncer(t); d.close(); } } catch (x) { dire(dit, majuscule(x.message), "ko"); } b.disabled = false; } },
    h("header", {}, h("h2", {}, titre), aide && h("p", { class: "dit" }, aide)), h("div", { class: "corps formulaire" }, champs, h("div", { class: "large" }, dit)), h("footer", {}, b, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer"))));
  d.showModal(); return d;
}
export function segments(nom, options, valeur, f) { return h("div", { class: "segments", role: "radiogroup", "aria-label": nom }, options.map(([v, n]) => h("label", {}, h("input", { type: "radio", name: nom, checked: v === valeur, onchange: () => f(v) }), h("span", {}, n)))); }
export function bascule(nom, detail, coche, f) {
  const i = h("input", { type: "checkbox", role: "switch", class: "inter", checked: coche, onchange: async () => { i.disabled = true; try { if (await f(i.checked) === false) i.checked = !i.checked; } catch (x) { i.checked = !i.checked; annoncer(majuscule(x.message), true); } i.disabled = false; } });
  return h("label", { class: "bascule" }, h("span", {}, nom, detail && h("small", {}, detail)), i);
}
/* une ligne de réglages : son nom, ce qu'elle vaut, et on entre dedans */
export const porteVers = (signe, nom, detail, f, voyant) => { const dit = h("small", {}, detail), e = h("button", { type: "button", class: "vers", onclick: f }, typeof signe === "string" ? h("i", {}, icone(signe)) : signe, h("span", {}, h("b", {}, nom), dit), icone("droite")); e.dire = (t, c) => { dit.textContent = t; dit.className = c || ""; }; return e; };
export const groupe = (titre, ...l) => h("section", { class: "groupe-reglages" }, titre && h("h2", {}, titre), h("div", { class: "bloc-reglages" }, l));

/* la langue des livres : celle que l'on veut, puis celle que l'on accepte à défaut */
export function choixLangues(valeur, f) {
  const [une, deux = ""] = valeur === "toutes" ? ["toutes"] : valeur.split("-"), s = (nom, l, v, g) => h("select", { class: "champ", "aria-label": nom, onchange: e => g(e.target.value) }, l.map(([c, n]) => h("option", { value: c, selected: c === v }, n)));
  return h("span", { class: "paire langues" }, s("Langue des livres", [...PARLEES, ["toutes", "Toutes"]], une, v => f(v === "toutes" ? v : [v, v === deux ? une : deux].filter(Boolean).join("-"))),
    une !== "toutes" && s("À défaut", [["", "rien d'autre"], ...PARLEES.filter(l => l[0] !== une).map(([c, n]) => [c, `sinon ${n.toLowerCase()}`])], deux, v => f([une, v].filter(Boolean).join("-"))));
}
export function diteLangue(v) { const [une, deux] = v.split("-"), n = PARLEES.find(l => l[0] === une)?.[1]; return !n ? "Toutes les langues" : deux ? `${n}, sinon ${parlee(deux)}` : `${n} seulement`; }

/* ---------- donner un lien : la fenêtre de partage du téléphone, ou une copie ---------- */
async function donner(lien, texte) {
  if (navigator.share && matchMedia("(hover:none)").matches) { try { await navigator.share({ title: "Tomarr", text: tr(texte), url: lien }); return "Lien partagé"; } catch (x) { if (x.name === "AbortError") return ""; } }
  try { await navigator.clipboard.writeText(lien); return "Lien copié"; } catch { return ""; }
}
const lienDe = r => `${(r.adresse || location.origin).replace(/\/$/, "")}/#/invitation/${r.jeton}`;
function montrerLien(titre, dit, lien, texte) {
  const d = fenetre(titre, { class: "etroite" }), c = h("input", { class: "champ", readOnly: true, value: lien, "aria-label": "Lien", onfocus: e => e.target.select() });
  const mobile = navigator.share && matchMedia("(hover:none)").matches;
  const b = h("button", { type: "button", class: "bouton", onclick: async () => { const t = await donner(lien, texte); if (t) annoncer(t); else c.select(); } }, icone(mobile ? "partager" : "coche"), mobile ? "Partager le lien" : "Copier le lien");
  d.append(h("header", {}, h("h2", {}, titre), h("p", { class: "dit" }, dit)), h("div", { class: "corps" }, c), h("footer", {}, b, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
  d.showModal(); b.focus();
}

/* ---------- sa photo : recadrée au carré et réduite ici même, avant de partir ---------- */
async function reduire(f) {
  const i = new Image();
  try {
    /* lue en « data: », la seule forme locale que la page s'autorise à afficher */
    i.src = await new Promise((oui, non) => { const l = new FileReader(); l.onload = () => oui(l.result); l.onerror = non; l.readAsDataURL(f); }); await i.decode();
    const c = Math.min(i.naturalWidth, i.naturalHeight), t = Math.min(384, c), z = h("canvas", { width: t, height: t }), p = z.getContext("2d"); p.fillStyle = "#fff"; p.fillRect(0, 0, t, t);
    p.drawImage(i, (i.naturalWidth - c) / 2, (i.naturalHeight - c) * .35, c, c, 0, 0, t, t); return z.toDataURL("image/jpeg", .88);
  } catch { throw new Error("cette image ne s'ouvre pas dans ton navigateur"); }
}
function portrait(u, fini) {
  const envoyer = async (image, dit) => { try { await api("moi/photo", "PUT", { image }); await S.relireEtat(); demonter(); monter(); fini(); annoncer(dit); } catch (x) { annoncer(majuscule(x.message), true); } };
  const choix = h("input", { type: "file", accept: "image/*", hidden: true, onchange: async () => { const f = choix.files[0]; choix.value = ""; if (!f) return; try { await envoyer(await reduire(f), "Photo changée"); } catch (x) { annoncer(majuscule(x.message), true); } } });
  const la = !!S.etat.photos?.[u.nom];
  return [h("button", { type: "button", class: "portrait", title: la ? "Changer ma photo" : "Ajouter une photo", "aria-label": la ? "Changer ma photo" : "Ajouter une photo", onclick: () => choix.click() }, pastille(u.nom, "grande"), h("i", { "aria-hidden": "true" }, icone("appareil"))), choix,
    h("p", { class: "dit" }, ROLES[u.role][0], ", ", h("button", { type: "button", class: "lien", onclick: () => la ? envoyer("", "Photo retirée") : choix.click() }, la ? "retirer ma photo" : "ajouter une photo"))];
}

/* ---------- les personnes ---------- */
const LIMITES = [[0, "sans limite"], [3, "3 par semaine"], [5, "5 par semaine"], [10, "10 par semaine"], [20, "20 par semaine"]];
const choixRole = (v, f) => h("div", { class: "options", role: "radiogroup", "aria-label": "Rôle" }, Object.entries(ROLES).map(([k, [n, d]]) => h("label", { class: "option" }, h("input", { type: "radio", name: "role", checked: k === v, onchange: () => f(k) }), h("span", {}, n, h("small", {}, d)))));
/* les droits d'une personne : la même fenêtre pour inviter et pour changer d'avis */
function droits(u, change) {
  const zone = h("div", {});
  const peindre = () => {
    const limites = LIMITES.some(l => l[0] === u.limite) ? LIMITES : [...LIMITES, [u.limite, `${u.limite} par semaine`]].sort((a, b) => a[0] - b[0]);
    zone.replaceChildren(choixRole(u.role, async v => { await poser({ role: v }); peindre(); }), ...(u.role === "utilisateur" ? [
      bascule("Demandes acceptées d'office", "Sans attendre un accord.", !!u.direct, async v => { await poser({ direct: v }); peindre(); }),
      !u.direct && h("label", { class: "bascule" }, h("span", {}, "Demandes"), h("select", { class: "champ mince", onchange: e => poser({ limite: +e.target.value }) }, limites.map(([v, n]) => h("option", { value: v, selected: v === u.limite }, n))))] : []),
      bascule("Contenu pour adultes", null, !!u.adulte, v => poser({ adulte: v })));
  };
  const poser = async k => { const avant = { ...u }; Object.assign(u, k); try { await change?.(k); } catch (x) { Object.assign(u, avant); peindre(); annoncer(majuscule(x.message), true); return false; } };
  peindre(); return zone;
}
function inviter(fini) {
  const u = { role: "utilisateur", direct: false, adulte: false, limite: 0 }, d = fenetre("Inviter quelqu'un", { class: "etroite" });
  const b = h("button", { type: "button", class: "bouton", onclick: async () => {
    b.disabled = true;
    try { const r = await api("invitations", "POST", u); d.close(); montrerLien("Lien d'invitation", "Pour une seule personne, une seule fois, pendant 7 jours.", lienDe(r), "Je t'invite sur Tomarr, pour lire et demander des livres."); fini(); } catch (x) { annoncer(majuscule(x.message), true); b.disabled = false; }
  } }, "Créer le lien");
  d.append(h("header", {}, h("h2", {}, "Inviter quelqu'un")), h("div", { class: "corps" }, droits(u)), h("footer", {}, b, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer"))); d.showModal();
}
function regler(u, fini) {
  const d = fenetre(u.nom, { class: "etroite" }), moiMeme = u.id === moi().id;
  const fait = (t, f) => async e => { const b = e.currentTarget; b.disabled = true; try { await f(); if (t) annoncer(t); fini(); } catch (x) { annoncer(majuscule(x.message), true); } b.disabled = false; };
  let arme = 0; const enlever = h("button", { type: "button", class: "lien ko", onclick: async e => { if (!arme) { arme = 1; enlever.textContent = `Supprimer ${u.nom} pour de bon ?`; setTimeout(() => { arme = 0; enlever.textContent = "Supprimer ce compte"; }, 4000); return; } await fait(`${u.nom} n'a plus de compte`, async () => { await api("personnes/" + u.id, "DELETE"); d.close(); })(e); } }, "Supprimer ce compte");
  d.append(h("header", { class: "tete-personne" }, pastille(u.nom, "grande"), h("div", {}, h("h2", {}, u.nom), h("p", { class: "dit" }, [u.vu ? "Vu " + jours(u.vu) : "Pas encore venu", u.demandes && pluriel(u.demandes, "demande")].filter(Boolean).join(", ")))),
    h("div", { class: "corps" }, moiMeme ? h("p", { class: "note" }, "C'est toi. Un autre admin peut changer ton rôle.") : droits(u, async k => { await api("personnes/" + u.id, "PATCH", k); fini(); }),
      !moiMeme && h("div", { class: "pied" }, h("button", { type: "button", class: "bouton doux", onclick: fait("", async () => { await donnerLien(u); d.close(); }) }, "Mot de passe oublié"),
        h("button", { type: "button", class: "bouton doux", onclick: fait(u.actif ? `${u.nom} ne peut plus entrer` : `${u.nom} peut de nouveau entrer`, async () => { await api("personnes/" + u.id, "PATCH", { actif: !u.actif }); d.close(); }) }, u.actif ? "Suspendre" : "Rétablir"), enlever)),
    h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "Fermer")));
  d.showModal();
}
/* « Sacha voudrait entrer » : oui ou non, ici comme sur l'accueil */
export const repondreEntree = async (x, oui) => { await api("inscriptions/" + x.id, "POST", { oui }); annoncer(oui ? `${x.nom} peut entrer` : `${x.nom} n'entrera pas`); };
export const donnerLien = async u => { const r = await api("invitations", "POST", { pour: u.id }); montrerLien(`Nouveau mot de passe pour ${u.nom}`, "Il marche une seule fois, pendant 2 jours.", lienDe(r), "Voici de quoi choisir un nouveau mot de passe pour Tomarr."); };
const INSCRIPTIONS = [["ferme", "Sur invitation"], ["accord", "Avec ton accord"], ["ouvert", "Ouverte"]];
async function vuePersonnes() {
  if (!admin()) return S.vues.accueil({});
  const zone = h("div", { class: "etroit" }), j = cadre("personnes", h("div", { class: "page" }, retour("Réglages"), h("div", { class: "titre" }, h("h1", {}, "Personnes"), h("button", { type: "button", class: "bouton", onclick: () => inviter(lire) }, icone("plus"), "Inviter")), zone)); couleur(null);
  async function lire() {
    let r; try { r = await api("personnes"); } catch (x) { zone.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); return; }
    if (j !== S.jeton) return;
    const agir = f => async e => { e.currentTarget.disabled = true; try { await f(); } catch (x) { annoncer(majuscule(x.message), true); } lire(); };
    zone.replaceChildren(...(r.attente.length ? [groupe("Voudraient entrer", r.attente.map(x => h("div", { class: "ligne-reglage" }, h("span", {}, h("b", { translate: "no" }, x.nom), h("small", {}, [jours(x.cree), x.courriel].filter(Boolean).join(", "))), h("button", { type: "button", class: "bouton", onclick: agir(() => repondreEntree(x, true)) }, "Accepter"), h("button", { type: "button", class: "bouton doux", onclick: agir(() => repondreEntree(x, false)) }, "Refuser"))))] : []),
      ...(r.oublis.length ? [groupe("Mot de passe oublié", r.oublis.map(x => h("div", { class: "ligne-reglage" }, h("span", {}, h("b", { translate: "no" }, x.nom), h("small", {}, `Demandé ${jours(x.quand)}`)), h("button", { type: "button", class: "bouton", onclick: agir(() => donnerLien(x)) }, "Donner un lien"), h("button", { type: "button", class: "rond", title: "Ignorer", "aria-label": `Ignorer ${x.nom}`, onclick: agir(() => api("oublis/" + x.id, "DELETE")) }, icone("croix")))))] : []),
      groupe(null, r.personnes.map(u => h("button", { type: "button", class: "vers" + (u.actif ? "" : " eteint"), onclick: () => regler(u, lire) }, pastille(u.nom), h("span", {}, h("b", {}, u.nom), h("small", {}, [ROLES[u.role][0], !u.actif ? "suspendu" : u.role === "utilisateur" && u.direct ? "demandes acceptées d'office" : u.role === "utilisateur" && u.limite ? `${u.limite} demandes par semaine` : null, u.id === moi().id ? "toi" : u.vu ? "vu " + jours(u.vu) : null].filter(Boolean).join(", "))), icone("droite")))),
      ...(r.invitations.length ? [groupe("Invitations en attente", r.invitations.map(v => h("div", { class: "ligne-reglage" }, h("span", {}, h("b", {}, ROLES[v.role][0]), h("small", {}, `Créée ${jours(v.cree)}, valable jusqu'au ${new Date(v.expire * 1000).toLocaleDateString(LOC, { day: "numeric", month: "long" })}`)), h("button", { type: "button", class: "bouton doux", onclick: async () => { try { await api("invitations/" + v.id, "DELETE"); lire(); } catch (x) { annoncer(majuscule(x.message), true); } } }, "Annuler"))))] : []),
      r.personnes.length < 2 && !r.invitations.length ? h("p", { class: "dit apres" }, "Invite un ami : il reçoit un lien, choisit son nom, et c'est prêt.") : "",
      groupe("Inscription", h("div", { class: "bascule haute" }, h("span", {}, "Créer un compte soi-même", h("small", {}, { ferme: "Personne n'entre sans un lien de toi.", accord: "Tu dis oui ou non à chacun.", ouvert: "Toute personne qui connaît l'adresse peut entrer." }[r.inscription])), segments("Inscription", INSCRIPTIONS, r.inscription, async v => { try { await api("reglages", "PUT", { inscription: v }); } catch (y) { annoncer(majuscule(y.message), true); } lire(); }))),
      groupe("Adresse de Tomarr", h("form", { class: "ligne-reglage", onsubmit: async e => { e.preventDefault(); try { const x = await api("reglages", "PUT", { adresse: e.target.elements[0].value }); e.target.elements[0].value = x.adresse; annoncer("Enregistré"); } catch (y) { annoncer(majuscule(y.message), true); } } }, h("input", { class: "champ", value: r.adresse || "", placeholder: location.origin, "aria-label": "Adresse publique de Tomarr", inputmode: "url", autocomplete: "off" }), h("button", { class: "bouton doux" }, "Enregistrer"))));
  }
  lire();
}

/* ---------- mon compte ---------- */
export function changerTeinte(v) { teinte(v); api("moi", "PATCH", { theme: v }).catch(x => annoncer(majuscule(x.message), true)); }
function revoir(l, fini) {  /* changer d'avis sur un titre écarté */
  const d = fenetre("Ce que tu as écarté");
  d.append(h("header", {}, h("h2", {}, "Ce que tu as écarté")), h("ul", { class: "corps sites" }, l.map(x => { const [sorte, famille] = x.cle.split("|"), e = h("li", { class: "site" }, h("div", {}, h("h3", { translate: "no" }, x.nom), h("p", { class: "dit" }, sorte === "serie" ? "Série laissée incomplète" : "N'est plus proposé")), h("button", { type: "button", class: "bouton doux", onclick: async () => { try { await ecarter(sorte, famille === "dessin" ? "manga" : famille, x.nom, false); e.remove(); oublierRayons(); oublierEcrans(); oublierBiblio(); fini(); } catch (y) { annoncer(majuscule(y.message), true); } } }, "Remettre")); return e; })), h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
  d.showModal();
}
/* se déconnecter efface les livres gardés ici : on le dit avant */
function partir(f) {
  if (!gardes().length) return f(); const d = fenetre("Se déconnecter", { class: "etroite" });
  d.append(h("header", {}, h("h2", {}, "Se déconnecter")), h("div", { class: "corps" }, h("p", {}, gardes().length > 1 ? `Les ${gardes().length} livres téléchargés seront effacés de cet appareil.` : "Le livre téléchargé sera effacé de cet appareil.")), h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => { d.close(); f(); } }, "Se déconnecter"), h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Annuler")));
  d.showModal();
}
async function vueCompte() {
  const u = moi(), zone = h("div", { class: "etroit" }, h("p", { class: "dit" }, "Lecture…"));
  const [cadreur, choix, role] = portrait(u, () => aller({ vue: "compte" }, true));
  const j = cadre("compte", h("div", { class: "page" }, h("div", { class: "titre moi" }, cadreur, choix, h("div", {}, h("h1", { translate: "no" }, u.nom), role)), zone)); couleur(null);
  async function lire() {
    let r; try { r = await api("moi"); } catch (x) { zone.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); return; }
    if (j !== S.jeton) return;
    zone.replaceChildren(...[
      r.niveau >= 3 && groupe("La maison", porteVers("reglages", "Réglages", "Téléchargements, sources, connexions", () => aller({ vue: "reglages" })), porteVers("personnes", "Personnes", "Inscriptions, invitations, rôles", () => aller({ vue: "personnes" }))),
      groupe("À l'écran", h("div", { class: "bascule" }, h("span", {}, "Teinte"), segments("Teinte", [["sombre", "Sombre"], ["clair", "Claire"], ["auto", "Auto"]], r.theme, changerTeinte)),
        h("div", { class: "bascule" }, h("span", {}, "Langue de Tomarr"), h("span", { translate: "no" }, segments("Langue", [["fr", "Français"], ["en", "English"]], LANGUE, async v => { try { await api("moi", "PATCH", { langue: v }); changerLangue(v); } catch (x) { annoncer(majuscule(x.message), true); } }))),
        h("label", { class: "bascule" }, h("span", {}, "Langue de mes livres", h("small", {}, "Pour ce que je demande.")), h("select", { class: "champ mince", onchange: async e => { try { await api("moi", "PATCH", { livres: e.target.value }); await S.relireEtat(); oublierEcrans(); } catch (x) { annoncer(majuscule(x.message), true); } } }, [["", `Comme la maison : ${parlee(r.maison)}`], ...PARLEES].map(([v, n]) => h("option", { value: v, selected: v === r.livres }, n)))),
        porteVers("ajuster", "Mon accueil", "Ses sections et leur ordre", organiser),
        bascule("Le mot de soutien", "Tout en bas de l'accueil.", r.soutien, async v => { await api("moi", "PATCH", { soutien: v }); S.etat.soutien = v; oublierEcrans(); }),
        bascule("Cacher ce que j'ai", "Dans Découvrir seulement.", r.masquer, async v => { await api("moi", "PATCH", { masquer: v }); masquer(v); }),
        r.niveau >= 3 && bascule("Contenu pour adultes", null, r.adulte, async v => { await api("moi", "PATCH", { adulte: v }); oublierRayons(); oublierEcrans(); }),
        r.ecartes.length > 0 && porteVers("oeil", "Ce que tu as écarté", pluriel(r.ecartes.length, "titre"), () => revoir(r.ecartes, lire))),
      groupe("Lire ailleurs", porteVers("telecharger", "Téléchargements", gardes().length ? `${pluriel(gardes().length, "livre")} sur cet appareil` : "À lire même sans réseau", () => aller({ vue: "hors" })), porteVers("liseuse", "Liseuses", "Kindle, Kobo, PocketBook, applications", () => aller({ vue: "liseuses" }))),
      groupe("Mon compte", porteVers("personne", "Nom", r.nom, () => { const [n, l] = champ("Ton prénom ou un pseudo", r.nom, { large: true, maxlength: "40", autocomplete: "username" }); formulaire("Changer de nom", null, [l], async () => { await api("moi", "PATCH", { nom: n.value }); await S.relireEtat(); demonter(); monter(); aller({ vue: "compte" }, true); return "Nom changé"; }, "Enregistrer"); }),
        porteVers("courriel", "Adresse e-mail", r.courriel || "Si tu perds ton mot de passe", () => { const [a, la] = champ("Adresse e-mail", r.courriel, { type: "email", large: true, autocomplete: "email" }), [m, lm] = champ("Mot de passe actuel", "", { type: "password", large: true, autocomplete: "current-password" }); formulaire("Adresse e-mail", "Un lien y partira si tu perds ton mot de passe.", [la, lm], async () => { await api("moi/courriel", "PUT", { adresse: a.value, mdp: m.value }); lire(); return a.value.trim() ? "Adresse enregistrée" : "Adresse retirée"; }, "Enregistrer"); }),
        porteVers("cle", "Mot de passe", r.appareils > 1 ? `Connecté sur ${r.appareils} appareils` : "Le changer", () => { const [a, la] = champ("Mot de passe actuel", "", { type: "password", autocomplete: "current-password" }), [n, ln] = champ("Nouveau mot de passe", "", { type: "password", autocomplete: "new-password", minlength: "8" }); let aussi = true; formulaire("Changer de mot de passe", "Tes autres appareils devront se reconnecter.", [la, ln, h("div", { class: "large" }, bascule("Déconnecter aussi mes liseuses", "Utile si quelqu'un a vu ton mot de passe.", true, v => { aussi = v; }))], async () => { await api("motdepasse", "PUT", { ancien: a.value, nouveau: n.value, liseuses_aussi: aussi }); lire(); return "Mot de passe changé"; }, "Changer"); }),
        porteVers("livre", "Mes lectures", r.relie ? `Gardées aussi dans Grimmory, compte ${r.grimmory}` : "Gardées dans Tomarr", () => { const [n, l] = champ("Utilisateur Grimmory", r.grimmory || "", { autocomplete: "off" }), [m, lm] = champ("Mot de passe", "", { type: "password", autocomplete: "new-password" }); formulaire("Mes lectures", "Relie ton compte Grimmory pour retrouver ce que tu y lis.", [l, lm], async () => { await api("moi/grimmory", "PUT", { nom: n.value, mdp: m.value }); await S.relireEtat(); oublierBiblio(); oublierEcrans(); lire(); return n.value.trim() ? "Compte relié" : "Compte détaché"; }, "Relier"); }),
        porteVers("sortir", "Se déconnecter", "Sur cet appareil", () => partir(async () => { await rendre().catch(() => {}); try { await api("deconnexion", "POST"); } catch { /* la session était déjà fermée */ } await toutOublier(); history.replaceState(null, "", "/"); oublierRayons(); oublierBiblio(); S.demarrer(); })))].filter(Boolean));
  }
  lire();
}
Object.assign(S.vues, { compte: vueCompte, personnes: vuePersonnes });
