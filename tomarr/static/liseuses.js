import { S, h, api, annoncer, majuscule, icone, fenetre, admin, jours, pluriel, mesure } from "./outils.js";
import { champ, dire, formulaire, bascule, porteVers, groupe, enDeux } from "./compte.js";

/* ---------- mes liseuses, gardées une minute ---------- */
let garde = null, quand = 0;
const lireLiseuses = async frais => { if (frais || !garde || quand < Date.now() - 6e4) { garde = await api("liseuses"); quand = Date.now(); } return garde; };
const oublier = () => { garde = null; };
const SORTES = { navigateur: "Liseuse, par son navigateur", appli: "Application", courriel: "Liseuse, par e-mail", kobo: "Kobo, synchronisée toute seule" };
const sansNom = l => l.auto && l.nom === "Application", nomDe = l => sansNom(l) ? "Application sans nom" : l.auto ? majuscule(l.nom) : l.nom;
const copier = async (t, quoi) => { try { await navigator.clipboard.writeText(t); annoncer(`${quoi} copié${quoi === "Adresse" || quoi === "Ligne" ? "e" : ""}`); } catch { annoncer("Sélectionne le texte pour le copier", true); } };
const aCopier = (nom, v) => h("div", { class: "a-copier" }, h("span", {}, h("small", {}, nom), h("code", {}, v)), h("button", { type: "button", class: "bouton doux", onclick: () => copier(v, nom) }, "Copier"));
const etapes = (...l) => h("ol", { class: "marche" }, l.filter(Boolean).map(x => h("li", {}, x)));

/* ---------- une application de lecture : pour quel appareil, et où y ajouter Tomarr ---------- */
const APPLIS = [
  ["moon", "Moon+ Reader", "Android", ["Ouvre « Bibliothèque en ligne »", "Touche +, puis OPDS, et coche l'authentification"]],
  ["librera", "Librera", "Android", ["Ouvre l'onglet « Réseau »", "Touche +"]],
  ["panels", "Panels", "iPhone et iPad, version payante", ["Ouvre « Bibliothèque », puis « Connecter un service »", "Choisis OPDS"]],
  ["koreader", "KOReader", "Android et liseuses", ["Touche la loupe, puis « Catalogue OPDS »", "Ouvre le menu en haut à gauche, puis « Ajouter un catalogue »"]],
  ["autre", "Une autre", "Toute application qui connaît OPDS", ["Cherche « OPDS » ou « Catalogue » dans ses réglages", "Ajoute un catalogue"]]];
const troisLignes = x => [aCopier("Adresse", x.adresse), aCopier("Nom", x.nom), x.mdp ? aCopier("Mot de passe", x.mdp) : h("div", { class: "a-copier" }, h("span", {}, h("small", {}, "Mot de passe"), h("b", {}, "Celui de ton compte Tomarr")))];
/* la page où l'on en est, partagée entre KOReader et Tomarr */
function maPage() {
  const zone = h("div"), b = h("button", { type: "button", class: "lien", onclick: async () => { b.disabled = true; try { const k = await api("liseuses/koreader", "POST"); b.remove(); zone.append(h("h3", {}, "Ta page, partout"), h("p", { class: "dit" }, "Dans KOReader, ouvre un livre, puis Outils, Synchronisation de la progression, Serveur personnalisé."), ...troisLignes(k)); } catch (y) { annoncer(majuscule(y.message), true); b.disabled = false; } } }, "Garder ma page entre KOReader et Tomarr");
  zone.append(b); return zone;
}

/* ---------- envoyer : un geste quand il n'y a qu'une liseuse ---------- */
async function partir(l, ids, titre) {
  let envois = [];
  for (let k = 0; k < ids.length; k += 60) envois = envois.concat((await api(`liseuses/${l.id}/envoyer`, "POST", { ids: ids.slice(k, k + 60) })).envois);
  oublier();
  if (l.sorte === "courriel" || l.sorte === "kobo") { annoncer(`${titre} part vers ${l.nom}`); suivre(l, envois, titre); }
  else annoncer(l.sorte === "appli" ? `${titre} t'attend dans « Envoyés ici », sur ${l.nom}` : `${titre} t'attend sur ${l.nom}`);
}
function suivre(l, envois, titre, tours = 0) {
  setTimeout(async () => {
    let e; try { e = await api("envois?ids=" + envois.slice(0, 60).join(",")); } catch { return; }
    if (e.some(x => ["attente", "cours"].includes(x.etat))) { if (tours < 90) suivre(l, envois, titre, tours + 1); return; }
    const ko = e.filter(x => x.etat === "erreur"); oublier();
    if (ko.length) annoncer(ko.length > 1 ? `${ko.length} livres n'ont pas pu partir. ${ko[0].message}` : ko[0].message, true); else annoncer(l.sorte === "kobo" ? `${titre} : synchronise ta Kobo pour le recevoir` : `${titre} est parti vers ${l.nom}`);
  }, tours < 5 ? 1200 : 3000);
}
export async function envoyer(ids, titre) {
  let r; try { r = await lireLiseuses(); } catch (x) { return annoncer(majuscule(x.message), true); }
  if (!r.liseuses.length) return ajouter(async i => { const l = (await lireLiseuses(true)).liseuses.find(x => x.id === i); if (l) await partir(l, ids, titre).catch(x => annoncer(majuscule(x.message), true)); });
  if (r.liseuses.length === 1) return partir(r.liseuses[0], ids, titre).catch(x => annoncer(majuscule(x.message), true));
  const d = fenetre("Envoyer sur une liseuse", { class: "etroite" });
  d.append(h("header", {}, h("h2", {}, "Envoyer sur…"), h("p", { class: "dit" }, titre)), h("div", { class: "corps" }, groupe(null, r.liseuses.map(l => porteVers(l.sorte === "appli" ? "telephone" : "liseuse", nomDe(l), SORTES[l.sorte], async () => { d.close(); try { await partir(l, ids, titre); } catch (x) { annoncer(majuscule(x.message), true); } })))), h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer"), h("button", { type: "button", class: "lien", onclick: () => { d.close(); ajouter(); } }, "Ajouter une liseuse")));
  d.showModal();
}
/* une série : le tome qui vient, les suivants, ou tout */
export function envoyerSerie(nom, livres, suivant) {
  const mot = mesure(livres[0].titre).toLowerCase(), k = Math.max(0, livres.findIndex(x => x.id === suivant?.id)), l = livres.slice(k), choix = [[1, `Le ${mot} ${l[0].numero}`], [3, `Les 3 prochains ${mot}s`], [5, `Les 5 prochains ${mot}s`], [10, `Les 10 prochains ${mot}s`]].filter(([n]) => n <= l.length);
  if (livres.length === 1) return envoyer([livres[0].id], `${nom}, ${mot} ${livres[0].numero}`);
  const d = fenetre("Envoyer sur ma liseuse", { class: "etroite" }), part = (x, dit) => () => { d.close(); envoyer(x.map(y => y.id), dit); };
  d.append(h("header", {}, h("h2", {}, "Envoyer sur ma liseuse"), h("p", { class: "dit" }, nom)), h("div", { class: "corps" }, groupe(null, choix.map(([n, t]) => porteVers("livre", t, n > 1 ? `Du ${l[0].numero} au ${l[n - 1].numero}` : "", part(l.slice(0, n), n > 1 ? `${nom} (${n} ${mot}s)` : `${nom}, ${mot} ${l[0].numero}`))), porteVers("collection", "Toute la série", pluriel(livres.length, mot), part(livres, nom)))), h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
  d.showModal();
}

/* ---------- ajouter une liseuse : on part de ce que la personne a dans les mains ---------- */
export async function ajouter(fini, depart) {
  let r; try { r = await lireLiseuses(true); } catch (x) { return annoncer(majuscule(x.message), true); }
  const d = fenetre("Ajouter une liseuse", { class: "etroite haute" }), tete = h("header"), pas = h("div", { class: "corps" }), pied = h("footer", {});
  const fermer = () => h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer"), revenir = f => h("button", { type: "button", class: "bouton doux", onclick: f }, icone("gauche"), "Retour");
  const montrer = (titre, corps, ...bas) => { tete.replaceChildren(h("h2", {}, titre)); pas.replaceChildren(...[corps].flat().filter(Boolean)); pied.replaceChildren(...bas.filter(Boolean)); pas.scrollTop = 0; pas.querySelector(".code")?.focus({ preventScroll: true }); };
  const pose = async i => { oublier(); S.ecran?.relire?.(); await fini?.(i); };
  const essayer = (b, dit, f) => async e => { e?.preventDefault?.(); b.disabled = true; dire(dit, "Un instant…"); try { await f(); } catch (x) { dire(dit, majuscule(x.message), "ko"); } b.disabled = false; };

  /* arrivé droit sur cet appareil depuis la page, il n'y a rien derrière */
  const debut = depart ? fermer : () => revenir(choisir);
  function choisir() { montrer("Quel appareil ?", groupe(null, appareils(x => pas_[x]())), fermer()); }
  function navigateur(nom, avant, chemin) {
    const [c, lc] = champ("Le code affiché sur la liseuse", "", { large: true, maxlength: "9", autocapitalize: "characters", placeholder: "ABC 234", class: "champ code" }), [n, ln] = champ("Son nom", nom, { large: true, maxlength: "40" }), dit = h("p", { class: "dit", role: "status" }), b = h("button", { class: "bouton" }, "Relier");
    const f = h("form", { id: "relier", onsubmit: essayer(b, dit, async () => { const x = await api("liseuses", "POST", { sorte: "navigateur", nom: n.value, code: c.value }); annoncer(`${n.value.trim() || nom} est reliée`); d.close(); await pose(x.id); }) },
      etapes(h("span", {}, "Sur la liseuse, ouvre le navigateur", chemin && h("small", {}, chemin)), h("span", {}, "Va à cette adresse", h("code", {}, r.ici.replace(/^https:\/\//, "") + "/liseuse")), "Un code s'affiche, tape-le ici"), h("div", { class: "formulaire une" }, lc, ln), dit);
    b.setAttribute("form", "relier"); montrer("Par son navigateur", f, b, avant ? revenir(avant) : debut());
  }
  function kobo() {
    montrer("Ta Kobo", groupe(null, porteVers("planete", "Par son navigateur", "Prêt en une minute", () => navigateur("Ma Kobo", kobo, "Plus, Fonctions bêta, Navigateur Web")), r.grimmory && porteVers("etincelle", "Toute seule", "Un câble une fois, puis tout arrive seul", koboSeule)), debut());
  }
  async function koboSeule() {
    const dit = h("p", { class: "dit", role: "status" }, "Un instant…"); montrer("Kobo toute seule", dit, revenir(kobo));
    try { const x = await api("liseuses", "POST", { sorte: "kobo" }); montrer("Kobo toute seule", ligneKobo(x.ligne), h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "C'est fait")); await pose(x.id); } catch (x) { dire(dit, majuscule(x.message), "ko"); }
  }
  function kindle() {
    if (!r.courriel.pret) return montrer("Ta Kindle", [h("p", {}, admin() ? "Une Kindle reçoit ses livres par e-mail. Règle d'abord l'envoi." : "Une Kindle reçoit ses livres par e-mail, et l'envoi n'est pas encore réglé ici. Demande à un admin.")], admin() && h("button", { type: "button", class: "bouton", onclick: () => reglerCourriel(async () => { r = await lireLiseuses(true); kindle(); }) }, "Régler l'envoi"), debut());
    const [a, la] = champ("L'adresse de ta Kindle", "", { large: true, type: "email", placeholder: "prenom_abc@kindle.com", inputmode: "email" }), [n, ln] = champ("Son nom", "Ma Kindle", { large: true, maxlength: "40" }), dit = h("p", { class: "dit", role: "status" }), b = h("button", { class: "bouton", form: "kindle" }, "Ajouter");
    montrer("Ta Kindle", h("form", { id: "kindle", onsubmit: essayer(b, dit, async () => { const x = await api("liseuses", "POST", { sorte: "courriel", nom: n.value, adresse: a.value }); annoncer(`${n.value.trim() || "Ta Kindle"} est prête`); d.close(); await pose(x.id); }) },
      etapes(h("span", {}, "Ouvre les réglages de tes documents chez Amazon", h("small", {}, h("a", { class: "lien", href: "https://www.amazon.fr/hz/mycd/myx#/home/settings/pdoc", target: "_blank", rel: "noopener" }, "Contenu et appareils, Préférences, Documents personnels"))),
        h("div", {}, "Ajoute cette adresse aux expéditeurs approuvés", aCopier("Expéditeur", r.courriel.de)), "Recopie ici l'adresse de ta Kindle, écrite sur la même page"), h("div", { class: "formulaire une" }, la, ln), dit), b, debut());
  }
  function appli() {
    montrer("Quelle application ?", [groupe(null, APPLIS.map(([id, nom, pour]) => porteVers("telephone", nom, pour, () => guide(id)))), h("p", { class: "dit" }, "Sans application, Tomarr s'ouvre aussi dans le navigateur, et ses livres se lisent hors ligne.")], debut());
  }
  function guide(id, x) {
    const [, nom, , marche] = APPLIS.find(y => y[0] === id);
    montrer(id === "autre" ? "Ton application" : nom, [etapes(...marche, h("div", {}, "Recopie ces trois lignes", ...troisLignes(x || { adresse: r.ici + "/opds", nom: r.nom }), x && h("small", {}, "Ce mot de passe ne sera plus montré.")), "Ouvre le catalogue et touche un livre"),
      h("div", { class: "apres" }, !x && h("button", { type: "button", class: "lien", onclick: () => aPart(id) }, "Lui donner un autre mot de passe"), id === "koreader" && r.grimmory && maPage())],
      h("button", { type: "button", class: "bouton", onclick: () => { d.close(); if (!x) annoncer("L'application s'ajoutera à tes appareils dès sa première visite"); } }, "C'est fait"), revenir(appli));
  }
  function aPart(id) {
    const [n, ln] = champ("Son nom", id === "autre" ? "Mon application" : APPLIS.find(y => y[0] === id)[1], { large: true, maxlength: "40" }), dit = h("p", { class: "dit", role: "status" }), b = h("button", { class: "bouton", form: "appli" }, "Créer");
    montrer("Un autre mot de passe", h("form", { id: "appli", onsubmit: essayer(b, dit, async () => { const x = await api("liseuses", "POST", { sorte: "appli", nom: n.value }); guide(id, x); await pose(x.id); }) },
      h("p", {}, "Il n'ouvre que tes livres, et tu peux le retirer quand tu veux."), h("div", { class: "formulaire une" }, ln), dit), b, revenir(() => guide(id)));
  }
  const pas_ = { kindle, kobo, navigateur: () => navigateur("Ma liseuse"), appli, autre: () => navigateur("Mon appareil") };
  d.append(tete, pas, pied); (pas_[depart] || choisir)(); d.showModal();
}
const appareils = f => [["kindle", "liseuse", "Kindle", "Les livres arrivent par e-mail"], ["kobo", "liseuse", "Kobo", "Par son navigateur, ou toute seule"], ["navigateur", "liseuse", "PocketBook, Vivlio, Tolino, Boox", "Par leur navigateur"],
  ["appli", "telephone", "Téléphone ou tablette", "Dans une application de lecture"], ["autre", "planete", "Autre appareil", "N'importe quel navigateur"]].map(([id, signe, nom, dit]) => porteVers(signe, nom, dit, () => f(id)));
const ligneKobo = ligne => [etapes("Branche la Kobo à un ordinateur et ouvre son dossier", h("span", {}, "Ouvre ce fichier avec le Bloc-notes", h("code", {}, ".kobo/Kobo/Kobo eReader.conf"), h("small", {}, "Le dossier .kobo est caché : affiche les éléments masqués.")), h("div", {}, "Remplace la ligne qui commence par api_endpoint", aCopier("Ligne", ligne)), "Débranche, puis touche Synchroniser"), h("p", { class: "dit" }, "Garde cette ligne pour toi : elle ouvre tes livres.")];
const acces = x => [h("p", { class: "dit" }, "Mets-le dans l'application. Il ne sera plus montré."), ...troisLignes(x)];

/* ---------- le compte qui envoie les e-mails : l'admin seulement ---------- */
export async function reglerCourriel(fini) {
  let r; try { r = await api("courriel"); } catch (x) { return annoncer(majuscule(x.message), true); }
  const [ho, lho] = champ("Serveur", r.hote, { placeholder: "smtp.exemple.fr" }), [po, lpo] = champ("Port", r.port, { inputmode: "numeric" }), [ut, lut] = champ("Utilisateur", r.utilisateur), [mp, lmp] = champ("Mot de passe", r.mdp, { type: "password", autocomplete: "new-password" }), [de, lde] = champ("Adresse qui envoie", r.de, { placeholder: "livres@exemple.fr", type: "email" }), [ma, lma] = champ("Poids maximum, en Mo", r.maxi, { inputmode: "numeric" }, "Celui que ton serveur accepte."), [es, les] = champ("Essayer vers", "", { placeholder: "Ton adresse", type: "email", large: true }, "Facultatif, pour recevoir un essai.");
  const se = h("select", { class: "champ" }, [["starttls", "STARTTLS (587)"], ["ssl", "SSL (465)"], ["aucune", "Aucune"]].map(([v, n]) => h("option", { value: v, selected: v === r.securite }, n)));
  const gmail = h("div", { class: "large" }, h("button", { type: "button", class: "lien", onclick: () => { ho.value = "smtp.gmail.com"; po.value = "587"; se.value = "starttls"; aide.hidden = false; ut.value ? mp.focus() : ut.focus(); } }, "C'est un compte Gmail"));
  const aide = h("p", { class: "dit", hidden: r.hote !== "smtp.gmail.com" }, "Le mot de passe est un ", h("a", { class: "lien", href: "https://myaccount.google.com/apppasswords", target: "_blank", rel: "noopener noreferrer" }, "mot de passe d'application"), ", pas celui de ton compte."); gmail.append(aide);
  formulaire("Envoi par e-mail", "Pour les Kindle et les mots de passe oubliés.", [gmail, lho, lpo, h("label", {}, "Protection", se), lde, lut, lmp, lma, les], async () => {
    await api("courriel", "PUT", { hote: ho.value, port: +po.value || 587, securite: se.value, utilisateur: ut.value, mdp: mp.value, de: de.value, maxi: +ma.value || 25, essai: es.value, ici: location.origin }); oublier(); fini?.();
    return ho.value.trim() ? (es.value.trim() ? "E-mail d'essai envoyé" : "Enregistré") : "Envoi par e-mail coupé";
  }, "Enregistrer");
}

/* ---------- la page ---------- */
const ETATS = { attente: "en préparation", cours: "en préparation", pret: "prêt", envoye: "envoyé" };
export function pageLiseuses(zone, vivant) {
  zone.append(h("p", { class: "dit" }, "Lecture…"));
  async function lire() {
    let r; try { r = await lireLiseuses(true); } catch (x) { zone.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); return; }
    if (!vivant()) return;
    const siens = r.liseuses.length > 0 && groupe("Tes appareils", r.liseuses.map(l => porteVers(l.sorte === "appli" ? "telephone" : "liseuse", nomDe(l), faits(l), () => regler(l, lire)))), autres = groupe("Ajouter un appareil", appareils(x => ajouter(null, x)));
    zone.replaceChildren(h("p", { class: "dit" }, "Pour envoyer un livre, ouvre sa page, touche « Plus », puis « Envoyer sur ma liseuse »."), siens ? enDeux(siens, autres) : autres);
    if (r.liseuses.some(l => l.envois.some(e => ["attente", "cours"].includes(e.etat)))) setTimeout(() => vivant() && lire(), 2500);
  }
  S.ecran.relire = S.ecran.revenir = lire; lire();
}
function faits(l) {
  const attend = l.envois.filter(e => e.etat === "pret" && !e.pris).length, part = l.envois.filter(e => ["attente", "cours"].includes(e.etat)).length, rate = l.envois.filter(e => e.etat === "erreur").length;
  return [l.sorte === "courriel" ? l.adresse : SORTES[l.sorte], rate ? `${pluriel(rate, "livre")} en échec` : part ? `${pluriel(part, "livre")} en préparation` : attend ? `${pluriel(attend, "livre")} à prendre` : l.vu ? "utilisée " + jours(l.vu) : l.sorte === "appli" || l.sorte === "navigateur" ? "pas encore utilisée" : null].filter(Boolean).join(", ");
}
function regler(l, fini) {
  const nom = nomDe(l), d = fenetre(nom, { class: "etroite" }), corps = h("div", { class: "corps" }), [n, ln] = champ("Son nom", sansNom(l) ? "" : nom, { large: true, maxlength: "40", placeholder: "Moon+ Reader" });
  n.onchange = async () => { try { await api("liseuses/" + l.id, "PATCH", { nom: n.value }); annoncer("Nom changé"); fini(); } catch (x) { annoncer(majuscule(x.message), true); } };
  const nomme = l.sorte === "appli" ? "cette application" : "cette liseuse";
  let arme = 0; const enlever = h("button", { type: "button", class: "lien ko", onclick: async () => { if (!arme) { arme = 1; enlever.textContent = `Retirer ${nomme} pour de bon ?`; setTimeout(() => { arme = 0; enlever.textContent = `Retirer ${nomme}`; }, 4000); return; } enlever.disabled = true; try { await api("liseuses/" + l.id, "DELETE"); oublier(); d.close(); annoncer(l.auto ? `${nom} est retirée` : `${nom} n'a plus accès à la bibliothèque`); fini(); } catch (x) { annoncer(majuscule(x.message), true); enlever.disabled = false; } } }, `Retirer ${nomme}`);
  const revoir = (t, f) => h("button", { type: "button", class: "bouton doux", onclick: async e => { const b = e.currentTarget; b.disabled = true; try { corps.replaceChildren(...[await f()].flat().filter(Boolean)); } catch (x) { annoncer(majuscule(x.message), true); b.disabled = false; } } }, t);
  const envois = l.envois.slice(0, 8).map(e => h("div", { class: "ligne-reglage envoi" }, h("span", {}, h("b", { translate: "no" }, e.titre), h("small", { class: e.etat === "erreur" ? "ko" : "" }, e.etat === "erreur" ? e.message : e.pris && e.etat === "pret" ? "récupéré " + jours(e.pris) : `${majuscule(ETATS[e.etat] || e.etat)} ${jours(e.quand)}`)),
    h("button", { type: "button", class: "ote", title: "Retirer de la liste", "aria-label": `Retirer ${e.titre}`, onclick: async ev => { ev.currentTarget.closest(".envoi").remove(); try { await api("envois/" + e.id, "DELETE"); oublier(); fini(); } catch (x) { annoncer(majuscule(x.message), true); } } }, icone("croix"))));
  corps.append(h("div", { class: "formulaire une" }, ln), l.sorte === "navigateur" ? h("div", { class: "bloc-reglages" }, bascule("Alléger les BD et les mangas", "Bien plus rapides sur une liseuse.", l.leger, async v => { await api("liseuses/" + l.id, "PATCH", { leger: v }); l.leger = v; })) : "", envois.length ? groupe("Envoyés", envois) : "",
    h("div", { class: "pied" }, l.sorte === "appli" && !l.auto && revoir("Refaire son mot de passe", async () => acces(await api(`liseuses/${l.id}/cle`, "POST"))), l.sorte === "kobo" && revoir("Revoir la ligne à copier", async () => ligneKobo((await api(`liseuses/${l.id}/kobo`)).ligne)), enlever));
  d.append(h("header", {}, h("h2", {}, nom), h("p", { class: "dit" }, l.auto ? "Elle entre avec ton mot de passe Tomarr. Pour lui fermer la porte, change-le." : l.adresse || SORTES[l.sorte])), corps, h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "Fermer"))); d.showModal();
}
