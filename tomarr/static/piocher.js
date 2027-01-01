import { h, fil, annoncer, majuscule, icone, fenetre, image, sansAccent, num, niveler } from "./outils.js";
import { lireCollection, trouver } from "./biblio.js";

/* ---------- choisir des livres : des propositions, une recherche ici puis dans les catalogues, et l'on touche ceux que l'on veut ----------
   Un choix est { cible, nom, image, auteur, genre } ; une cible est celle des cœurs et des signets ({o}, {s} ou {x}).
   `pris(cible)` : y est-il déjà ? `toucher(cible, oui)` : l'enregistrer. `proposer()` : d'autres idées à chaque appel, une liste vide quand il n'y en a plus */
export const deSerie = s => ({ cible: { s }, nom: s.nom, image: s.image, auteur: s.auteur, genre: s.genre });
export const deLivre = x => ({ cible: { x }, nom: x.s && x.numero !== null ? `${x.s.nom} ${num(x.numero)}` : x.titre, image: x.image, auteur: x.auteur, genre: x.genre });
export const deCatalogue = o => ({ cible: { o }, nom: o.serie || o.titre, image: o.image, auteur: o.auteurs[0], genre: o.genre });
export async function piocher({ titre, signe, proposer, pris, toucher, dire, fini }) {
  const d = fenetre(titre, { class: "choix-livre dire-gouts " + signe }), place = niveler(h("div", { class: "mur serre" })), n = h("p", { class: "dit" }), autres = h("button", { type: "button", class: "bouton doux", onclick: () => remplir() }, icone("recharger"), "D'autres titres");
  const q = h("input", { type: "search", class: "champ", placeholder: "Titre, série ou auteur", "aria-label": "Chercher un livre", autocomplete: "off", spellcheck: "false", enterkeyhint: "search" });
  let bouges = 0, tour = 0, minuterie = null, coupe = null; const compter = () => { n.textContent = dire(); };
  d.append(h("header", {}, h("h2", {}, titre), n, h("form", { class: "chercher-ici", onsubmit: e => { e.preventDefault(); q.blur(); } }, q)), h("div", { class: "corps" }, place), h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "Terminé"), autres));
  function carte(c) {
    const e = h("button", { type: "button", class: "gout", "data-g": c.genre, "aria-pressed": String(!!pris(c.cible)), "aria-label": c.nom, onclick: async () => {
      const oui = e.getAttribute("aria-pressed") !== "true";
      e.setAttribute("aria-pressed", String(oui)); bouges++; e.disabled = true;
      try { await toucher(c.cible, oui); } catch (y) { e.setAttribute("aria-pressed", String(!oui)); annoncer(majuscule(y.message), true); } e.disabled = false; compter();
    } }, h("span", { class: "dos" }, image(c.image, c.nom, false, "petite", c.auteur)), h("i", {}, icone(signe === "coche" ? "plus" : signe), icone(signe)), h("span", {}, c.nom)); return e;
  }
  const enHaut = () => { d.querySelector(".corps").scrollTop = 0; }, vide = t => h("p", { class: "dit" }, t);
  async function remplir() {
    const t = ++tour; autres.disabled = true;
    try { const l = await proposer(); if (t !== tour) return; autres.hidden = !l.length; const gardes = [...place.querySelectorAll(".gout[aria-pressed=true]")]; place.replaceChildren(...gardes, ...l.map(carte)); if (!place.firstChild) place.append(vide("Cherche un titre pour l'ajouter.")); enHaut(); } catch (x) { annoncer(majuscule(x.message), true); }
    autres.disabled = false;
  }
  /* ici d'abord, à chaque lettre ; les catalogues ensuite, quand on s'arrête de taper */
  function chercher() {
    clearTimeout(minuterie); coupe?.abort(); const t = ++tour, mots = q.value.trim(); if (mots.length < 2) return remplir(); autres.hidden = true;
    const r = trouver(mots), ici = [...r.series.map(deSerie), ...r.livres.map(deLivre)].slice(0, 30), noms = new Set(ici.map(c => sansAccent(c.nom))); place.replaceChildren(...ici.map(carte)); enHaut();
    const attend = vide("Recherche…"); place.append(attend); coupe = new AbortController();
    minuterie = setTimeout(async () => {
      try { for await (const m of fil(`recherche?q=${encodeURIComponent(mots)}`, { signal: coupe.signal })) {
        if (t !== tour) return; const l = Object.values(m[m.length - 1].rayons || {}).flat().map(deCatalogue).filter(c => !noms.has(sansAccent(c.nom)) && noms.add(sansAccent(c.nom)));
        attend.before(...l.map(carte)); if (place.querySelectorAll(".gout").length > 40) break;
      } } catch (x) { if (x.name === "AbortError") return; }
      if (t === tour) place.querySelector(".gout") ? attend.remove() : attend.replaceWith(vide("Rien à ce nom."));
    }, 350);
  }
  q.addEventListener("input", chercher); d.addEventListener("close", () => { clearTimeout(minuterie); coupe?.abort(); tour++; fini?.(bouges); });
  compter(); await lireCollection().catch(() => null); await remplir(); d.showModal(); if (matchMedia("(hover:none)").matches) document.activeElement?.blur();
}
