import { h, image, icone, lire, teinteDe, unites, signataires } from "./outils.js";
import { ronds } from "./envies.js";
import { cibleDe, versFiche, refaire, pasPourMoi } from "./cartes.js";

/* ---------- une idée de lecture : une grande carte à la couleur du livre, qui dit pourquoi. La carte mène à la fiche, le bouton ouvre le livre, la croix l'écarte ---------- */
/* le résumé prend les lignes entières qui restent sous le titre, et finit par des points de suspension */
const lignes = new ResizeObserver(l => { for (const d of new Set(l.map(x => x.target.closest(".conseil-dit")))) {
  const s = d?.querySelector("small"); if (!s) continue; s.hidden = false;
  const n = Math.floor((parseFloat(getComputedStyle(d).maxHeight) - (s.offsetTop - d.offsetTop) + 1) / parseFloat(getComputedStyle(s).lineHeight)); s.style.setProperty("--n", n); s.hidden = n < 1;
} });
/* « Parce que tu aimes One Piece » : la phrase ne se coupe que devant le titre, jamais au milieu de « tu aimes » */
const phrase = r => r.replace(/^(?:Parce que tu (?:as |veux )?\p{L}+|Un de tes genres :)/u, d => d.replace(/ /g, "\u00a0"));
export const nomIdee = x => ({ genre: x.genre, serie: x.serie, titre: x.titre });  // ce que retient un « non »
export function carteIdee(x, apresNon) {
  const nom = x.serie || x.titre, audio = x.genre === "audio", cible = cibleDe(x), e = h("article", { class: "conseil", "data-g": x.genre });
  const face = h("span", { class: "vignette" + (audio ? " carree" : "") }, image(x.image, nom, false, "petite", x.auteur)); face.former = r => e.style.setProperty("--r", r.toFixed(3));
  const vu = h("button", { type: "button", class: "conseil-quoi", onclick: () => versFiche(x), "aria-label": `Voir la fiche de ${nom}` }, face,
    h("span", { class: "conseil-dit" }, h("b", {}, nom), h("span", {}, x.tomes > 1 ? unites(x.tomes, x.titre) + (x.auteur ? `, ${signataires(x.auteur, 20)}` : "") : signataires(x.auteur, 28)), x.raison && h("em", {}, phrase(x.raison)), x.resume && h("small", { translate: "no" }, x.resume)));
  e.x = x;
  e.maj = () => refaire(e, vu, h("div", { class: "conseil-gestes" }, h("button", { type: "button", class: "bouton", "aria-label": `${audio ? "Écouter" : "Lire"} ${nom}`, onclick: () => lire(x.lire, x.genre) }, icone(audio ? "ecouter" : "lecture"), audio ? "Écouter" : "Lire"), ronds(cible, () => e.maj()),
    h("button", { type: "button", class: "rond", title: "Pas envie, ne plus me le proposer", "aria-label": `Ne plus me proposer ${nom}`, onclick: () => { pasPourMoi(nomIdee(x), e); apresNon?.(e); } }, icone("croix"))));
  e.maj(); for (const y of [vu.lastChild, ...vu.querySelectorAll("b,em")]) lignes.observe(y); teinteDe(x.image).then(c => { if (c) { e.style.setProperty("--ct", c.t.toFixed(1)); e.style.setProperty("--ck", c.k.toFixed(3)); } });
  return e;
}
