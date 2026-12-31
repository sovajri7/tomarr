import { noterDemande } from "./decouvrir.js";
import { NOMS, h, api, annoncer, majuscule, minuscule, num, image, pluriel, dateFr, tirages, fenetre, partout, modere, moi } from "./outils.js";

/* ---------- ajouter aux demandes ---------- */
export const famille = g => g === "audio" ? "audio" : g === "livre" ? "livre" : "dessin";
let file = Promise.resolve();  // les demandes partent dans l'ordre, une à la fois
export function demander(o, { numero = null, tomes = null, apres } = {}) {
  const accord = !moi().direct;  // la demande attendra le feu vert d'un modérateur
  const d = fenetre("Ajouter aux demandes", { class: "demande", "data-g": o.genre });
  const serie = o.est_serie || (o.serie && o.numero !== null && o.genre !== "audio");
  const seul = !o.est_serie && serie ? o.numero : numero;
  let choix = seul !== null && serie ? "liste" : "tout", pris = new Set(seul !== null ? [seul] : []);
  const compte = h("span", { class: "dit" }), options = h("div", { class: "options", role: "radiogroup", "aria-label": "Que demander ?" }), puces = h("div", { class: "numeros", hidden: true });
  const bouton = h("button", { type: "button", class: "bouton", onclick: envoyer });
  const caseSerie = h("input", { type: "checkbox", role: "switch", class: "inter", checked: o.demande ? o.demande.suivre : serie && o.etat === "En cours", onchange: dire });
  const auteurs = modere() ? o.auteurs.slice(0, 2) : [], casesAuteurs = auteurs.map(() => h("input", { type: "checkbox", role: "switch", class: "inter", onchange: dire }));
  const manquants = () => (tomes || []).filter(t => !t.possede && !t.depose).map(t => t.numero);
  const radio = (v, nom, detail) => h("label", { class: "option" }, h("input", { type: "radio", name: "choix", value: v, checked: choix === v, onchange: () => { choix = v; if (v === "futurs") caseSerie.checked = true; peindre(); } }), h("span", {}, nom, detail && h("small", {}, detail)));
  function peindre() {
    if (serie) {
      const m = manquants(), n = tomes?.length;
      compte.textContent = !tomes ? "Lecture des tomes…" : !n ? "La liste des tomes n'est pas connue." : `${pluriel(n, "tome")} ${n > 1 ? "sortis" : "sorti"}` + (n > m.length ? `, ${n - m.length} déjà chez toi` : "");
      const f = options.contains(document.activeElement);
      options.replaceChildren(
        radio("tout", n && m.length < n ? "Les tomes qui me manquent" : "Toute la série", n ? (m.length ? tirages(m) : "Tu as déjà tout") : null),
        radio("liste", "Choisir les tomes", choix === "liste" && pris.size ? tirages(pris) : null), puces,
        radio("futurs", "Seulement les prochains", "Rien maintenant, puis chaque nouveau tome"));
      if (f) options.querySelector("input:checked")?.focus();
      puces.hidden = choix !== "liste" || !(n || pris.size);
      const nums = [...new Set([...(tomes || []).map(t => t.numero), ...pris])].sort((a, b) => a - b), eus = new Set((tomes || []).filter(t => t.possede || t.depose).map(t => t.numero));
      puces.replaceChildren(...nums.map(k => h("button", { type: "button", class: eus.has(k) ? "eu" : "", title: eus.has(k) ? "Déjà chez toi" : null, disabled: eus.has(k), "aria-pressed": String(pris.has(k)), onclick: ev => { pris.has(k) ? pris.delete(k) : pris.add(k); ev.currentTarget.setAttribute("aria-pressed", String(pris.has(k))); options.querySelectorAll("small")[1]?.remove(); dire(); } }, num(k))));
    }
    dire();
  }
  function dire() {
    const m = manquants().length, n = choix === "liste" ? pris.size : m;
    caseSerie.disabled = choix === "futurs";
    const rien = serie && (choix === "liste" ? !pris.size : choix === "tout" && tomes?.length > 0 && !m && !caseSerie.checked);
    bouton.disabled = rien;
    bouton.textContent = !serie ? "Demander ce livre" : choix === "futurs" || choix === "tout" && tomes?.length > 0 && !m ? "Suivre la série" : n ? `Demander ${pluriel(n, "tome")}` : choix === "liste" ? "Choisis un tome" : "Demander la série";
  }
  function envoyer() {  /* la fenêtre part tout de suite : on peut en demander dix à la suite sans attendre */
    const avant = o.demande, suivre = !!serie && caseSerie.checked;
    const entiere = serie && !o.est_serie && choix !== "liste";  // « toute la série », demandée depuis un seul tome
    const corps = { oeuvre: entiere ? { ...o, est_serie: true, titre: o.serie, numero: null, isbn13: null } : o, choix: serie ? choix : "tout", numeros: !serie || choix === "futurs" ? [] : choix === "liste" ? [...pris] : manquants(), suivre, priorite, suivre_auteurs: auteurs.filter((_, i) => casesAuteurs[i].checked) };
    file = file.then(() => api("demandes", "POST", corps)).then(r => { o.demande = { id: r.id, suivre, attend: true, accord: r.accord }; marquerDemande(o); apres?.(); },
      x => { o.demande = avant; marquerDemande(o); apres?.(); annoncer(`${o.serie || o.titre} : ${minuscule(x.message)}`, true); });
    o.demande = { id: avant?.id, suivre, attend: true, accord };
    marquerDemande(o); apres?.(); d.close(); annoncer(accord ? `${o.serie || o.titre} : demande envoyée, tu seras prévenu ici` : suivre ? `${o.serie || o.titre} : demandé et suivi` : `${o.titre} : ajouté aux demandes`);
  }
  let priorite = o.demande?.priorite ?? 1;
  const urgence = h("div", { class: "segments", role: "radiogroup", "aria-label": "Priorité" }, [["Basse", 0], ["Normale", 1], ["Haute", 2]].map(([nom, v]) => h("label", {}, h("input", { type: "radio", name: "priorite", checked: v === priorite, onchange: () => { priorite = v; } }), h("span", {}, nom))));
  const inter = (c, nom, detail) => h("label", { class: "bascule" }, h("span", {}, nom, h("small", {}, detail)), c);
  d.append(h("header", {}, h("span", { class: "vignette" }, image(o.image, o.titre, true)), h("div", {}, h("h2", {}, serie ? o.serie || o.titre : o.titre), h("p", { class: "dit" }, [NOMS[o.genre], o.etat, o.auteurs.slice(0, 2).join(", ")].filter(Boolean).join(", ")), serie && compte)),
    h("div", { class: "corps" }, o.demande && h("p", { class: "note" }, modere() ? "Déjà dans les demandes. Ce que tu choisis ici s'y ajoute." : "Déjà demandé. Ce que tu choisis ici s'y ajoute."), accord && h("p", { class: "note" }, "Un modérateur doit d'abord accepter."), o.langue === "en" && S.etat.livres !== "en" && h("p", { class: "note" }, "Ce titre est en anglais : Tomarr prendra la version anglaise."), o.date > new Date().toISOString().slice(0, 10) && h("p", { class: "note" }, `Sort le ${dateFr(o.date)} : la recherche commencera ce jour-là.`), serie && options,
      serie && inter(caseSerie, "Suivre la série", "Chaque nouveau tome s'ajoute tout seul."),
      auteurs.map((a, i) => inter(casesAuteurs[i], `Suivre ${a}`, "Ses prochains titres s'ajoutent tout seuls.")),
      modere() && h("div", { class: "bascule" }, h("span", {}, "Priorité", h("small", {}, "Haute : cherchée deux fois plus souvent.")), urgence)),
    h("footer", {}, bouton, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
  peindre(); d.showModal(); bouton.focus();
  const lire = async rapide => {
    try {
      const r = await api("fiche", "POST", { oeuvre: o.est_serie ? o : { ...o, est_serie: true, titre: o.serie, numero: null }, rapide });
      tomes = r.partiel && rapide && !r.tomes.length ? null : r.tomes; if (r.partiel && rapide && d.isConnected) lire(false);  // la BnF n'a pas fini : la liste vient
    } catch { tomes ??= []; }
    if (d.isConnected) peindre();
  };
  if (serie && !tomes) lire(true);
}

/* toutes les couvertures de cette œuvre, même sur les pages quittées, montrent qu'elle est demandée */
function marquerDemande(o) {
  const pareille = x => x.id === o.id || x.genre === o.genre && x.titre === o.titre && x.auteurs[0] === o.auteurs[0];
  partout(e => { if (e.o && pareille(e.o)) { e.o.demande = o.demande; e.maj(); } }); noterDemande(o, pareille);
}
