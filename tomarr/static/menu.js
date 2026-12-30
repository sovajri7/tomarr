import { h, icone, fenetre, annoncer, majuscule } from "./outils.js";

/* ---------- les gestes d'une page : un grand bouton, trois ou quatre autres à portée de doigt, et tout le reste dans « Plus » ---------- */
export const geste = (signe, nom, f, { actif, titre } = {}) => h("button", { type: "button", class: "bouton doux" + (actif ? " oui" : ""), "aria-pressed": actif === undefined ? null : String(!!actif), title: titre, onclick: f }, icone(signe), nom);

/* une ligne : { signe, nom, detail, f }, ou { href } pour un lien, { volet } pour entrer plus loin, { sur } pour redemander avant d'agir, { noeud } pour un contenu à soi */
function ligne(x, d, entrer) {
  if (x.noeud) return x.noeud;
  const nom = h("b", {}, x.nom), dedans = [h("i", {}, icone(x.signe)), h("span", {}, nom, x.detail && h("small", {}, x.detail)), x.volet && icone("droite")];
  if (x.href) return h("a", { class: "vers", href: x.href, download: x.download, target: x.download === undefined ? "_blank" : null, rel: "noopener noreferrer", onclick: () => d.close() }, dedans);
  let arme = null;
  return h("button", { type: "button", class: "vers" + (x.sur ? " ko" : ""), onclick: async () => {
    if (x.volet) return entrer(x.volet, x.nom);
    if (x.sur && !arme) { nom.textContent = x.sur; arme = setTimeout(() => { arme = null; nom.textContent = x.nom; }, 5000); return; }
    clearTimeout(arme); d.close(); try { await x.f(); } catch (y) { annoncer(majuscule(y.message), true); }
  } }, dedans);
}
export function ouvrirPlus(titre, lignes) {
  const d = fenetre(titre, { class: "etroite suite-menu" }), tete = h("header"), corps = h("div", { class: "corps" });
  const montrer = (l, nom, dedans) => {
    tete.replaceChildren(...[dedans && h("button", { type: "button", class: "rond", title: "Retour", "aria-label": "Retour", onclick: () => montrer(lignes, titre) }, icone("gauche")), h("h2", {}, nom), h("button", { type: "button", class: "rond", title: "Fermer", "aria-label": "Fermer", onclick: () => d.close() }, icone("croix"))].filter(Boolean));
    corps.replaceChildren(...l.filter(Boolean).map(x => ligne(x, d, (v, n) => montrer(v, n, true)))); corps.scrollTop = 0;
  };
  montrer(lignes, titre); d.append(tete, corps); d.showModal(); document.activeElement?.blur();
}
/* le bouton qui l'ouvre ; rien à y mettre, pas de bouton */
export const plus = (titre, lignes) => lignes().some(Boolean) && geste("points", "Plus", () => ouvrirPlus(titre, lignes().filter(Boolean)), { titre: "Les autres actions" });
