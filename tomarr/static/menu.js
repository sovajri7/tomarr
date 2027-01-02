import { h, icone, fenetre, annoncer, majuscule } from "./outils.js";

/* ---------- les gestes d'une page : un grand bouton, trois ou quatre autres à portée de doigt, et tout le reste dans « Plus » ---------- */
export const geste = (signe, nom, f, { actif, titre } = {}) => h("button", { type: "button", class: "bouton doux" + (actif ? " oui" : ""), "aria-pressed": actif === undefined ? null : String(!!actif), title: titre, onclick: f }, icone(signe), nom);

/* une ligne : { signe, nom, detail, f }, ou { href } pour un lien, { volet } pour entrer plus loin, { sur } pour redemander avant d'agir, { noeud } pour un contenu à soi ; `trait` : un dessin déjà fait, à la place de `signe` */
function ligne(x, d, entrer) {
  if (x.noeud) return x.noeud;
  const nom = h("b", {}, x.nom), dedans = [h("i", {}, x.trait || icone(x.signe)), h("span", {}, nom, x.detail && h("small", {}, x.detail)), x.volet && icone("droite")];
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

/* ---------- au doigt : un appui long sur une couverture ouvre tout ce que la souris y trouve au survol ---------- */
const TENUES = ".livre,.sortie,.conseil", FACES = ".ouvrir,.sortie-quoi,.conseil-quoi"; let appui = null, avale = false, touchee = false;  // `avale` : le doigt qui se lève après un appui long ne doit rien ouvrir d'autre
/* dit une seule fois, au premier livre ouvert du doigt */
const sait = () => { try { if (localStorage.getItem("tomarr-appui")) return true; localStorage.setItem("tomarr-appui", "1"); return false; } catch { return true; } };
function tenir(carte) {
  const l = [...carte.querySelectorAll(`button:not(${FACES},:disabled)`)]; if (!l.length) return false;
  const nom = b => b.title || b.getAttribute("aria-label") || b.textContent, rang = b => b.matches(".plus,.bouton") ? 0 : b.matches(".refuser,.choisir .rond,.conseil-gestes>:last-child") ? 2 : 1; navigator.vibrate?.(10); sait();
  if (l.length === 1 && l[0].matches(".ouvre")) l[0].click();
  else ouvrirPlus(carte.querySelector(".nom,.sortie-quoi b,.conseil-dit b")?.textContent || "", l.sort((a, b) => rang(a) - rang(b)).map(b => ({ trait: b.querySelector("svg")?.cloneNode(true), nom: nom(b), f: () => b.click() })));
  return true;
}
const lacher = () => { clearTimeout(appui?.t); appui = null; };
addEventListener("pointerdown", e => {
  lacher(); avale = touchee = false; const carte = e.pointerType !== "mouse" && e.isPrimary && e.target.closest?.(TENUES); if (!carte || !e.target.closest(FACES)) return; touchee = carte.matches(".livre");
  appui = { x: e.clientX, y: e.clientY, t: setTimeout(() => { appui = null; avale = tenir(carte); }, 450) };
}, true);
addEventListener("pointermove", e => { if (appui && Math.hypot(e.clientX - appui.x, e.clientY - appui.y) > 9) lacher(); }, { capture: true, passive: true });
for (const n of ["pointerup", "pointercancel", "scroll"]) addEventListener(n, lacher, { capture: true, passive: true });
addEventListener("click", e => {
  if (avale) { avale = false; e.preventDefault(); e.stopPropagation(); } else if (touchee) { touchee = false; if (!sait()) annoncer("Garde le doigt sur une couverture pour l'aimer, la ranger ou la lire", false, null, true); }
}, true);
addEventListener("contextmenu", e => { if ((avale || appui) && e.target.closest?.(TENUES + ",dialog")) e.preventDefault(); }, true);
