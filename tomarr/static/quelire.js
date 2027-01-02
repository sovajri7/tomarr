import { S, GENRES, h, api, annoncer, majuscule, icone, fenetre, pluriel } from "./outils.js";
import { basculer, envieDe, envies, lireEnvies } from "./envies.js";
import { piocher } from "./piocher.js";
import { cibleDe } from "./cartes.js";
import { carteIdee } from "./idee.js";

/* ---------- « que lire ? » : une envie, une durée, et trois livres qui y répondent ---------- */
export async function queLire(humeur = "", tete = [], genre = "") {
  const d = fenetre("Que lire ?", { class: "que-lire" }), choix = h("div", { class: "envies-du-moment" }), place = h("div", { class: "reponses", "aria-live": "polite" }), dit = h("p", { class: "dit" });
  const autre = h("button", { type: "button", class: "bouton", onclick: () => chercher(true) }, icone("recharger"), "Autre chose");
  d.append(h("header", {}, h("h2", {}, "Que lire ?")), h("div", { class: "corps" }, choix, dit, place), h("footer", {}, autre, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
  const q = { genre, humeur, temps: "" }; let vus = [], tour = 0, options = null;
  const puces = (cle, nom, l) => h("div", { class: "puces", role: "group", "aria-label": nom }, l.map(([id, t, signe]) => h("button", { type: "button", "aria-pressed": String(q[cle] === id), onclick: () => { q[cle] = q[cle] === id ? "" : id; vus = []; peindre(); chercher(); } }, signe && icone(signe), t)));
  const peindre = () => choix.replaceChildren(puces("humeur", "Envie de quoi ?", options.humeurs.map(x => [x.id, x.nom, x.icone])), puces("temps", "Combien de temps ?", options.durees.map(x => [x.id, x.nom, "horloge"])), puces("genre", "Quelle catégorie ?", options.genres.map(g => [g, GENRES.find(x => x[0] === g)[1], g])));
  async function chercher(suite) {
    const n = ++tour; autre.disabled = true;
    try {
      let r = await api("quelire?" + new URLSearchParams({ ...q, sauf: vus.join(), tete: vus.length ? "" : tete.join() })); if (n !== tour) return;
      if (!r.livres.length && suite && vus.length) { vus = []; r = await api("quelire?" + new URLSearchParams(q)); if (n !== tour) return; }
      options ||= r; if (!choix.firstChild) peindre(); vus.push(...r.livres.map(x => x.id));
      dit.textContent = !r.livres.length ? "Rien à lire de ce côté pour l'instant. Essaie une autre envie." : r.large === "temps" ? "Rien d'aussi long ou d'aussi court : voici ce qui s'en approche." : r.large === "humeur" ? "Rien dans cette envie ici : voici autre chose." : ""; dit.hidden = !dit.textContent;
      place.replaceChildren(...r.livres.map(x => carteIdee(x, e => { e.remove(); if (!place.firstChild) chercher(true); })));
    } catch (x) { if (n === tour) annoncer(majuscule(x.message), true); }
    autre.disabled = false;
  }
  d.addEventListener("click", e => { if (e.target.closest(".conseil-quoi,.conseil-gestes .bouton")) d.close(); });
  await Promise.all([chercher(), lireEnvies().catch(() => null)]); d.showModal();
}

/* ---------- dire ses goûts : toucher ce que l'on a aimé, et les conseils partent de là ---------- */
export async function direSesGouts(fini) {
  const vus = []; await lireEnvies().catch(() => null);
  await piocher({ titre: "Qu'as-tu aimé ?", signe: "coeur", pris: c => !!envieDe(c).aime, toucher: c => basculer(c, "aime", true),
    dire: () => { const n = envies().filter(x => x.aime).length; return n ? `${pluriel(n, "coup de cœur", "coups de cœur")}. Plus tu en donnes, mieux Tomarr te conseille.` : "Touche ceux que tu as aimés."; },
    proposer: async () => { const r = await api("gouts?sauf=" + vus.join()); vus.push(...r.livres.map(x => x.id)); return r.livres.map(x => ({ cible: cibleDe(x), nom: x.serie || x.titre, image: x.image, auteur: x.auteur, genre: x.genre })); },
    fini: n => { if (n) { annoncer("C'est noté, tes conseils changent"); S.vues.accueil.rafraichir(true); } fini?.(n); } });
}
