import { LANGUE, prete, changerLangue } from "./langue.js";
import { S, GENRES, racine, h, api, afficher, quitter, demonter, annoncer, masquer, teinte, allure, fichier, majuscule, poserTete, aller, sienne } from "./outils.js";
import "./carnet.js";
import { oublierAccueil } from "./accueil.js";
import { oublierRayons } from "./decouvrir.js";
import "./recherche.js";
import "./fiche.js";
import "./demandes.js";
import "./biblio.js";
import "./liste.js";
import "./profil.js";
import "./livre.js";
import "./calendrier.js";
import { demanderPublic } from "./communaute.js";
import "./lire.js";
import "./ecoute.js";
import "./reglages.js";
import "./compte.js";
import "./liseuses.js";
import "./lien.js";
import "./deposer.js";
import "./manuel.js";
import "./premiers.js";
import { horsLigne, verifierHors } from "./hors.js";
import { suivre, arreter } from "./telechargements.js";
import { oublierBiblio } from "./biblio.js";
import { oublierCalendrier } from "./calendrier.js";

history.scrollRestoration = "manual";
/* la page que désigne l'adresse, quand on arrive par un lien */
const selonAdresse = () => {
  let a = location.hash.slice(1); const propre = t => { try { return decodeURIComponent(t); } catch { return t; } };  // adresse mal copiée : on la prend telle quelle
  const [vue, x, y, z] = a.startsWith("/") ? a.slice(1).split("/").map(propre) : [], n = /^\d+$/.test(x || "") ? +x : null;
  a = propre(a);
  if (vue === "accueil" && x && x !== "tout" && GENRES.some(g => g[0] === x)) return { vue: "categorie", genre: x, coin: y?.startsWith("d-") ? y : undefined, liste: y?.startsWith("d-") ? z : y };
  if (n && ["livre", "lire"].includes(vue)) return { vue, id: n };  // « livre » est aussi une catégorie : un numéro derrière, c'est un livre à soi
  if (GENRES.some(g => g[0] === vue && vue !== "tout")) return { vue: "categorie", genre: vue, coin: x?.startsWith("d-") ? x : undefined, liste: x?.startsWith("d-") ? y : x };
  if (vue === "bibliotheque") return { vue: "collection" };
  if (vue === "ma-liste") return { vue: "liste", sorte: x };
  if (vue === "liste" && /^-?\d+$/.test(x || "")) return { vue: "laliste", id: +x };
  if (vue === "chez" && x) return { vue, q: x };
  if (vue === "serie" && y) return { vue, dessin: +x, nom: y };
  if (vue === "lire") return { vue: "collection" };
  if (vue === "reglages") return { vue, partie: x };
  if (vue === "communaute") return { vue, qui: n || undefined };
  return S.vues[vue] && vue !== "recherche" ? { vue } : !a.replace(/^\/+/, "") || vue || ["fiche", "auteur"].includes(a) ? { vue: "accueil" } : { vue: "recherche", q: a };
};
window.addEventListener("popstate", e => { document.querySelectorAll("dialog").forEach(d => d.close()); if (!S.etat.connecte || document.querySelector(".question-public")) return demarrer(); quitter(); afficher(sienne(e.state) || selonAdresse(), true); });
window.addEventListener("keydown", e => {  /* « / » ou Ctrl K : chercher, d'où que l'on soit */
  if (document.querySelector(".liseuse")) return;
  if ((e.key === "/" && !e.target.closest("input,textarea,select")) || (e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey))) { const q = document.getElementById("q"); if (q && !document.querySelector("dialog[open]")) { e.preventDefault(); q.focus(); q.select(); } }
});

addEventListener("scroll", poserTete, { passive: true });

/* ---------- la porte : entrer, arriver par une invitation, ou ouvrir Tomarr pour la première fois ---------- */
const enseigne = titre => [h("div", { class: "entree" }, h("img", { src: fichier("entree.svg"), alt: "" })), h("h1", { class: titre === "Tomarr" && "sr" }, titre)];
const saisie = (nom, extra) => { const i = h("input", { class: "champ", required: true, ...extra }); return [i, h("label", {}, nom, i)]; };
function porte({ titre, dit, champs, bouton, envoyer, apres = [] }) {
  const mot = h("p", { class: "dit ko", role: "alert" }), b = h("button", { class: "bouton" }, bouton);
  racine.replaceChildren(h("div", { class: "porte" }, h("div", {}, enseigne(titre), dit && h("p", {}, dit), h("form", { onsubmit: async e => {
    e.preventDefault(); mot.textContent = ""; b.disabled = true;
    try { const suite = await envoyer(); if (suite) return suite(); history.replaceState(null, "", "/"); if (S.servi) return location.reload(); await demarrer(); } catch (x) { mot.textContent = x.message; b.disabled = false; champs[champs.length - 1][0].select(); }
  } }, champs.map(c => c[1]), b, mot), apres.some(Boolean) && h("div", { class: "porte-suite" }, apres), h("button", { type: "button", class: "lien autre-langue", translate: "no", onclick: () => { try { sessionStorage.setItem("tomarr-langue-porte", "1"); } catch { /* navigation privée */ } changerLangue(LANGUE === "fr" ? "en" : "fr"); } }, LANGUE === "fr" ? "English" : "Français"))));
  (champs.find(c => !c[0].value) || champs[0])[0].focus();
}
const motDePasse = (nom, neuf) => saisie(nom, { type: "password", autocomplete: neuf ? "new-password" : "current-password", ...(neuf ? { minlength: "8" } : {}) });
const nomDe = v => saisie("Ton prénom ou un pseudo", { value: v || "", autocomplete: "username", maxlength: "40", autocapitalize: "words" });
/* un message à la porte, et un seul geste pour en sortir */
const annonce = (titre, dit, bouton = "Revenir") => racine.replaceChildren(h("div", { class: "porte" }, h("div", {}, enseigne(titre), h("p", {}, dit), h("button", { type: "button", class: "bouton", onclick: () => { history.replaceState(null, "", "/"); demarrer(); } }, bouton))));
const versPorte = (nom, ou, classe = "lien") => h("button", { type: "button", class: classe, onclick: () => { history.pushState(null, "", ou); demarrer(); } }, nom);
const adresseDe = () => saisie("Adresse e-mail", { type: "email", required: false, autocomplete: "email", inputmode: "email", placeholder: "Facultatif, si tu perds ton mot de passe" });
/* s'inscrire soi-même : on entre tout de suite, ou quand l'admin a dit oui */
function sInscrire() {
  const nom = nomDe(), adresse = adresseDe(), mdp = motDePasse("Choisis un mot de passe", true);
  porte({ titre: "Créer un compte", champs: [nom, adresse, mdp], bouton: "Créer mon compte", apres: [versPorte("J'ai déjà un compte", "/")], envoyer: async () => {
    const r = await api("inscription", "POST", { nom: nom[0].value, adresse: adresse[0].value, mdp: mdp[0].value, langue: LANGUE });
    return r.attente ? () => annonce("Presque", "L'admin doit encore dire oui. Reviens ensuite avec ton nom et ton mot de passe.") : null;
  } });
}
function oublie() {
  const qui = saisie("Ton nom ou ton e-mail", { autocomplete: "username", maxlength: "200" });
  porte({ titre: "Mot de passe oublié", champs: [qui], bouton: "Demander un lien", apres: [versPorte("Revenir", "/")], envoyer: async () => {
    await api("oubli", "POST", { qui: qui[0].value });
    return () => annonce("C'est parti", S.etat.courriel ? "Si ton compte a une adresse e-mail, un lien vient d'y partir. Sinon, l'admin est prévenu et t'en donnera un." : "L'admin est prévenu, il te donnera un lien.");
  } });
}
async function parInvitation(jeton) {
  let v; try { v = await api("invitation", "POST", { jeton }); } catch (x) {
    return annonce("Ce lien ne marche plus", majuscule(x.message), "Aller à Tomarr");
  }
  const nom = v.pour ? null : nomDe(), adresse = v.pour ? null : adresseDe(), mdp = motDePasse(v.pour ? "Nouveau mot de passe" : "Choisis un mot de passe", true);
  porte({ titre: v.pour ? `Bonjour ${v.pour}` : "Bienvenue", dit: v.pour ? "Choisis un nouveau mot de passe pour ton compte." : `${v.par || "Quelqu'un"} t'invite sur Tomarr : des livres, des BD, des mangas et des livres audio, à lire ou à demander.`,
    champs: [nom, adresse, mdp].filter(Boolean), bouton: v.pour ? "Enregistrer et entrer" : "Créer mon compte", envoyer: () => api("invitation/accepter", "POST", { jeton, nom: nom?.[0].value || "", adresse: adresse?.[0].value || "", mdp: mdp[0].value }).then(() => null) });
}

/* ---------- démarrage ---------- */
/* la langue du compte l'emporte sur celle de l'appareil, sauf quand on vient de la changer à l'entrée. Vrai : la page repart */
async function accorder() {
  let ici, neuve; try { ici = localStorage.getItem("tomarr-langue"); neuve = sessionStorage.getItem("tomarr-langue-porte"); sessionStorage.removeItem("tomarr-langue-porte"); } catch { return false; }
  if (neuve) { if (S.etat.langue !== LANGUE) api("moi", "PATCH", { langue: LANGUE }).catch(() => {}); return false; }
  if (!S.etat.langue || S.etat.langue === LANGUE || ici === S.etat.langue) return false;
  changerLangue(S.etat.langue); return true;
}
async function demarrer() {
  arreter(); oublierBiblio(); oublierRayons(); oublierCalendrier(true); S.fermerLecture?.(); S.jeton = -1; demonter(); document.querySelectorAll("dialog").forEach(d => d.close());
  let hors = false; try { const tot = window.tomarrEtat; window.tomarrEtat = null; const r = await tot || await fetch("/api/etat"); S.etat = await r.json(); hors = r.headers.get("X-Hors") === "1"; } catch { return racine.replaceChildren(h("div", { class: "porte" }, h("div", {}, h("h1", {}, "Tomarr"), h("p", {}, "Le serveur ne répond pas. Recharge la page dans un instant.")))); }
  const invite = /^#\/invitation\/([\w-]{20,})$/.exec(location.hash);
  if (S.etat.connecte && !invite && await accorder()) return;
  if (S.etat.connecte && !invite) { S.servi = true; masquer(S.etat.masquer); teinte(S.etat.theme); allure(); if (S.etat.choisir && !hors) return demanderPublic(demarrer); horsLigne(hors); verifierHors(); suivre(); return S.etat.accueillir ? aller({ vue: "premiers-pas" }, true) : afficher(sienne(history.state) || (/^(#\/?)?$/.test(location.hash) ? { vue: S.etat.ecran?.depart || "accueil" } : selonAdresse())); }
  S.taire?.(); oublierAccueil();
  if (invite) return parInvitation(invite[1]);
  if (S.etat.initialise && location.hash === "#/inscription" && S.etat.inscription) return sInscrire();
  if (S.etat.initialise && location.hash === "#/oubli") return oublie();
  const neuf = !S.etat.initialise, nom = S.etat.seul && !neuf ? null : nomDe(), mdp = motDePasse(neuf ? "Choisis un mot de passe" : "Mot de passe", neuf), code = neuf && S.etat.code && saisie("Code écrit dans le journal de Tomarr", { autocomplete: "off", autocapitalize: "characters", maxlength: "20", placeholder: "docker logs tomarr" });
  porte({ titre: "Tomarr", dit: neuf ? "Ce premier compte sera celui de l'admin." : null, champs: [nom, mdp, code].filter(Boolean), bouton: neuf ? "Créer et entrer" : "Entrer",
    apres: neuf ? [] : [S.etat.inscription && versPorte("Créer un compte", "#/inscription", "bouton doux"), versPorte("Mot de passe oublié ?", "#/oubli")],
    envoyer: () => api(neuf ? "initialiser" : "connexion", "POST", { nom: nom?.[0].value || "", mdp: mdp[0].value, ...(neuf ? { langue: LANGUE, code: code ? code[0].value : "" } : {}) }).then(() => null) });
}
S.demarrer = demarrer;
S.relireEtat = async () => { S.etat = await api("etat"); allure(); };
prete.then(demarrer).catch(x => annoncer(x.message, true));
