import { S, h, api, annoncer, majuscule, cadre, couleur, icone, aller, admin, moi, pluriel } from "./outils.js";
import { champ, dire, segments } from "./compte.js";
import { sources } from "./sources.js";
import { reglerQbit, reglerGrimmory, DEPARTS } from "./reglages.js";

/* ---------- les premiers pas : relier la bibliothèque, le téléchargement et les sources, puis dire ce que l'on aime ---------- */
const bouton = (nom, f, doux) => h("button", { type: "button", class: "bouton" + (doux ? " doux" : ""), onclick: f }, nom);
async function premiersPas() {
  if (!admin()) return S.vues.accueil({});
  const liste = h("ol", { class: "pas-liste" }), finir = async () => { try { await api("premiers-pas/fini", "POST"); await S.relireEtat(); } catch { /* la page reviendra, rien de grave */ } aller({ vue: "accueil" }); };
  const j = cadre("premiers", h("div", { class: "page" }, h("header", { class: "premiers-tete" }, h("h1", {}, "Premiers pas"), h("p", {}, "Quatre étapes, puis Tomarr se débrouille. Tout se change ensuite dans les réglages.")), liste, h("footer", { class: "premiers-pied" }, bouton("Découvrir Tomarr", finir), h("p", { class: "dit" }, "Tu peux partir avant la fin et revenir par Réglages, Premiers pas.")))); couleur(null);
  const vivant = () => j === S.jeton;
  let r, ouverte = null, attente = null;
  try { r = await api("reglages"); } catch (x) { if (vivant()) liste.replaceChildren(h("li", { class: "dit ko" }, majuscule(x.message))); return; }
  if (!vivant()) return;

  /* une étape : ce qu'elle est, où elle en est, et de quoi la faire */
  const etape = (cle, numero, nom) => {
    const marque = h("i", { "aria-hidden": "true" }, String(numero)), dit = h("small", {}, "Vérification…"), corps = h("div", { class: "etape-corps" }), tete = h("button", { type: "button", class: "etape-tete", "aria-expanded": "false", onclick: () => ouvrir(ouverte === cle ? "" : cle) }, marque, h("span", {}, h("b", {}, nom), dit), icone("bas")), li = h("li", {}, tete, corps);
    corps.hidden = true;
    return { cle, li, corps, montrer: oui => { corps.hidden = !oui; tete.setAttribute("aria-expanded", String(oui)); }, poser(fait, texte, contenu, ko) {
      this.fait = fait; li.classList.toggle("faite", fait); marque.replaceChildren(fait ? icone("coche") : String(numero)); dit.textContent = texte; dit.className = ko ? "ko" : "";
      if (!corps.contains(document.activeElement) || document.activeElement.tagName !== "INPUT") corps.replaceChildren(...contenu.filter(Boolean));  // on n'efface pas ce que quelqu'un est en train d'écrire
    } };
  };
  const E = [etape("grimmory", 1, "Ta bibliothèque"), etape("qbit", 2, "Les téléchargements"), etape("sources", 3, "Tes sources"), etape("gouts", 4, "Ce que tu préfères")], [G, Q, C, P] = E;
  liste.replaceChildren(...E.map(e => e.li));
  const ouvrir = cle => { ouverte = cle; E.forEach(e => e.montrer(e.cle === cle)); };
  const suivante = () => { const e = E.find(x => !x.fait); ouvrir(e ? e.cle : ""); };
  const p = (...t) => h("p", {}, ...t), rangee = (...l) => h("div", { class: "etape-gestes" }, ...l);

  async function voirGrimmory() {
    const e = await api("premiers-pas"); if (!vivant()) return;
    if (e.grimmory === "relie") {
      let t; try { t = await api("tester/grimmory", "POST", { ...r.grimmory, doux: true }); } catch (x) { if (vivant()) G.poser(false, majuscule(x.message), [p("Tomarr connaît Grimmory mais n'arrive pas à lui parler."), rangee(bouton("Revoir la connexion", () => reglerGrimmory(r, tout)))], true); return; }
      if (!vivant()) return;
      const n = t.bibliotheques.length;
      return G.poser(n > 0, n ? `Grimmory relié, ${pluriel(n, "bibliothèque")}` : "Grimmory relié, sans bibliothèque", [n ? p("Tes livres iront dans : ", t.bibliotheques.map(b => b.nom).join(", "), ".") : p("Crée au moins une bibliothèque dans Grimmory, par exemple « Livres » ou « BD ». Tomarr y rangera ce qu'il trouve."), rangee(bouton("Changer la connexion", () => reglerGrimmory(r, tout), true), !n && bouton("Vérifier à nouveau", tout))]);
    }
    if (e.grimmory === "neuf") return preparer();
    if (e.grimmory === "demarre") { clearTimeout(attente); attente = setTimeout(() => vivant() && voirGrimmory().then(() => { if (ouverte === "grimmory") G.montrer(true); }), 4000); return G.poser(false, "Grimmory démarre…", [p("Le premier démarrage prend une minute ou deux. Cette page se met à jour toute seule.")]); }
    if (!r.grimmory.url && e.adresse) r.grimmory.url = e.adresse;
    G.poser(false, "À relier", [p("Grimmory garde tes livres, et Tomarr les y range et te les fait lire. Il te faut son adresse et un compte administrateur."), rangee(bouton("Relier Grimmory", () => reglerGrimmory(r, tout))), e.grimmory === "absent" && h("p", { class: "dit" }, "Tu ne l'as pas encore ? Sur le serveur, ", h("code", {}, "./installer.sh grimmory"), " l'ajoute à côté de Tomarr.")]);
  }
  /* un Grimmory tout neuf : un nom, un mot de passe, et Tomarr fait le reste */
  function preparer() {
    if (G.corps.querySelector("form")) return;
    const [nom, lNom] = champ("Ton nom dans Grimmory", moi().nom, { required: true, maxlength: "40", autocomplete: "username" }), [mdp, lMdp] = champ("Son mot de passe", "", { type: "password", required: true, minlength: "8", autocomplete: "new-password" }, "Huit caractères au moins. Il sert seulement si tu veux ouvrir Grimmory lui-même."), dit = h("p", { class: "dit", role: "status" }), b = h("button", { class: "bouton" }, "Tout préparer");
    G.poser(false, "Prêt à être installé", [p("Grimmory garde tes livres. Tomarr peut y créer ton compte et une bibliothèque par genre, puis s'y relier."), h("form", { onsubmit: async ev => {
      ev.preventDefault(); b.disabled = true; dire(dit, "Tomarr prépare Grimmory…");
      try { const v = await api("premiers-pas/grimmory", "POST", { nom: nom.value, mdp: mdp.value }); r = await api("reglages"); await S.relireEtat(); annoncer(v.manque.length ? `Grimmory est prêt. Sans dossier pour : ${v.manque.join(", ")}` : "Grimmory est prêt"); document.activeElement?.blur(); await tout(); }
      catch (x) { dire(dit, majuscule(x.message), "ko"); b.disabled = false; }
    } }, h("div", { class: "formulaire" }, lNom, lMdp), rangee(b, bouton("J'ai déjà un compte", () => reglerGrimmory(r, tout), true)), dit)]);
  }
  async function voirQbit(essai = 0) {
    if (!r.qbit.url) return Q.poser(false, "À relier", [p("qBittorrent télécharge ce que Tomarr choisit. Sans lui, seuls les livres en téléchargement direct arrivent."), rangee(bouton("Relier qBittorrent", () => reglerQbit(r, tout)))]);
    try {
      const t = await api("tester/qbit", "POST", r.qbit); if (!vivant()) return;
      const perdu = t.visible === false;
      Q.poser(!perdu, perdu ? "Connecté, mais dossier introuvable" : `qBittorrent ${t.version} relié`, [p(perdu ? `Tomarr ne voit pas ${t.dossier}. Indique où se trouve ce dossier.` : "Rien d'autre à faire : Tomarr lui envoie les fichiers et récupère les livres."), rangee(bouton(perdu ? "Indiquer le dossier" : "Changer la connexion", () => reglerQbit(r, tout), !perdu))], perdu);
    } catch (x) {
      if (!vivant()) return;
      if (essai < 12 && /injoignable/.test(x.message)) setTimeout(() => vivant() && voirQbit(essai + 1), 5000);
      Q.poser(false, majuscule(x.message), [p("S'il vient d'être installé, laisse-lui une minute. Sinon, vérifie son adresse et ses identifiants."), rangee(bouton("Revoir la connexion", () => reglerQbit(r, tout)))], true);
    }
  }
  async function voirSources() {
    const l = await api("sources"); if (!vivant()) return;
    const outils = sources(null, vivant, tout), miennes = l.filter(s => !["libre", "ligne"].includes(s.type)), sites = miennes.flatMap(s => s.sites), libres = l.filter(s => ["libre", "ligne"].includes(s.type)).flatMap(s => s.sites), gerable = miennes.find(s => s.gerable && !s.erreur), panne = miennes.find(s => s.erreur);
    C.poser(sites.length > 0, panne ? `${panne.nom} : ${panne.erreur}` : sites.length ? `${pluriel(sites.length, "site")} à toi, ${libres.length} déjà là` : `${pluriel(libres.length, "site")} déjà là, ajoute les tiens`, [
      p(`Tomarr cherche déjà dans ${libres.length} sites sans compte ni réglage. Ajoute ceux que tu connais, par leur adresse ou avec un outil comme Jackett.`), sites.length > 0 && p("Les tiens : ", sites.slice(0, 8).map(s => s.nom).join(", "), sites.length > 8 ? "…" : "."),
      rangee(gerable && bouton(`Choisir dans ${gerable.nom}`, () => outils.catalogue(gerable)), bouton("Ajouter une source", () => outils.choisir(), !!gerable), bouton("Tout voir", () => aller({ vue: "reglages", partie: "sources" }), true))], !!panne);
  }
  function voirGouts() {
    const LANGUES = [["fr-en", "Français, sinon anglais"], ["fr", "Français"], ["toutes", "Toutes"]], langue = LANGUES.find(l => l[0] === r.choix.langue)?.[1] || "";
    P.poser(true, `${DEPARTS.find(d => d[0] === r.depart)?.[1] || "À ta façon"}, ${langue.toLowerCase()}`, [
      h("div", { class: "departs", role: "radiogroup", "aria-label": "Ce que Tomarr prend" }, DEPARTS.map(([id, n, d]) => h("button", { type: "button", role: "radio", "aria-checked": String(r.depart === id), onclick: async () => { try { Object.assign(r, await api("depart", "POST", { nom: id })); voirGouts(); } catch (x) { annoncer(majuscule(x.message), true); } } }, h("b", {}, n), h("span", {}, d)))),
      h("div", { class: "etape-langue" }, h("b", {}, "Langue"), segments("Langue", LANGUES, r.choix.langue, async v => { try { Object.assign(r, await api("reglages", "PUT", { choix: { langue: v } })); voirGouts(); } catch (x) { annoncer(majuscule(x.message), true); } }))]);
  }
  /* tout relire, puis montrer la première étape qui reste */
  async function tout() {
    if (!vivant()) return;
    voirGouts();
    await Promise.all([voirGrimmory, voirQbit, voirSources].map((f, k) => f().catch(x => vivant() && E[k].poser(false, majuscule(x.message), [rangee(bouton("Réessayer", tout))], true))));
    if (vivant()) suivante();
  }
  tout();
}
S.vues["premiers-pas"] = premiersPas;
