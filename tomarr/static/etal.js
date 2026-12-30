/* ce que Découvrir, l'accueil et la bibliothèque ont en commun : les genres rangés en allées, et les rangées qui défilent de côté */
import { h, icone, signal, fenetre } from "./outils.js";

/* ---------- les allées : tous les genres, rangés comme en librairie. `n`, quand on le connaît, dit combien il y en a ---------- */
export function allees(coins, actif, choisir) {
  const lots = new Map(); for (const c of coins) lots.has(c.famille) ? lots.get(c.famille).push(c) : lots.set(c.famille, [c]);
  const b = (id, nom, signe, n) => h("button", { type: "button", "data-coin": id, "aria-pressed": String(id === actif), onclick: () => choisir(id) }, signal(signe), h("span", {}, nom), n > 0 && h("small", {}, String(n)));
  return [b("", "Tous les genres", "livre"), ...[...lots].map(([f, l]) => h("div", { class: "famille" }, f && h("h3", {}, f), l.map(c => b(c.id, c.nom, c.icone, c.n))))];
}
export function choixGenre(coins, coin, choisir) {
  const c = coins.find(x => x.id === coin);
  return h("button", { type: "button", class: "choix-genre", "aria-haspopup": "dialog", "aria-pressed": String(!!c), onclick: () => {
    const d = fenetre("Choisir un genre", { class: "plan" });
    d.append(h("header", {}, h("h2", {}, "Choisir un genre")), h("div", { class: "corps allees" + (coins.some(x => x.famille) ? "" : " court") }, allees(coins, coin, id => { d.close(); choisir(id); }))); d.showModal();
  } }, c ? signal(c.icone) : icone("filtre"), c ? c.nom : "Tous les genres", icone("bas"));
}

/* ---------- une piste : elle défile de côté, à la molette, au doigt ou avec ses deux flèches ---------- */
export function piste(classe = "") {
  const p = h("div", { class: "piste " + classe }), pousser = s => p.scrollBy({ left: s * Math.max(240, p.clientWidth - 160), behavior: "smooth" });
  const f = (s, nom) => h("button", { type: "button", class: "fleche", "aria-label": nom, onclick: () => pousser(s) }, icone(s < 0 ? "gauche" : "droite")), avant = f(-1, "Revenir en arrière"), apres = f(1, "Voir la suite"), e = h("span", { class: "fleches" }, avant, apres);
  /* quatre livres dans une rangée faite pour dix laisseraient un grand vide : ils se couchent, le titre à côté de la couverture */
  const ranger = () => { const l = [...p.children], col = (classe.includes("grande") ? 192 : 156) * (+getComputedStyle(document.documentElement).getPropertyValue("--gr") || 1); p.classList.toggle("peu", l.length > 0 && l.length * col < p.clientWidth * .62 && l.every(x => x.classList.contains("livre"))); };
  const dire = () => { avant.disabled = p.scrollLeft < 8; apres.disabled = p.scrollLeft > p.scrollWidth - p.clientWidth - 8; e.hidden = avant.disabled && apres.disabled; };
  p.addEventListener("scroll", dire, { passive: true }); new ResizeObserver(() => { ranger(); dire(); }).observe(p); new MutationObserver(() => { ranger(); dire(); }).observe(p, { childList: true });
  return { p, e };
}
/* la suite arrive avant qu'on touche le bord. `suivantes(n)` rend les cartes du paquet n, ou rien quand il n'y en a plus ; `bout` reste toujours en dernier */
export function sansFin(p, suivantes, bout) {
  let n = 0, occupe = false, fini = false; p.suite?.();
  const plus = async () => {
    if (occupe || fini) return; occupe = true;
    try {
      for (let vides = 0; vides < 4;) {
        const l = await suivantes(++n); if (p.sienne !== plus) return;
        if (!l) { fini = true; break; }
        if (l.length) { bout?.isConnected ? bout.before(...l) : p.append(...l); break; } vides++;
      }
    } catch { fini = true; } occupe = false;
  };
  const guette = () => p.scrollLeft > p.scrollWidth - p.clientWidth * 2.2 && p.scrollLeft > 0 && plus();
  p.sienne = plus; p.addEventListener("scroll", guette, { passive: true }); p.suite = () => { p.removeEventListener("scroll", guette); p.sienne = null; };
}
/* un mur : la suite se pose avant qu'on touche le bas de la page */
export function couler(m, l, carte, pas = 48) {
  let n = pas; m.append(...l.slice(0, pas).map(carte)); if (l.length <= pas) return m;
  const g = new IntersectionObserver(x => { if (!m.isConnected && n > pas) return g.disconnect(); if (!x.some(y => y.isIntersecting)) return; g.disconnect(); m.append(...l.slice(n, n + pas).map(carte)); n += pas; if (n < l.length) g.observe(m.lastChild); }, { rootMargin: "1200px 0px" });
  g.observe(m.lastChild); return m;
}
/* une longue liste déjà connue : elle se pose par paquets */
export function derouler(p, l, carte, bout, pas = 24) {
  p.replaceChildren(...l.slice(0, pas).map(carte), ...(bout ? [bout] : []));
  sansFin(p, n => { const x = l.slice(n * pas, (n + 1) * pas); return x.length ? x.map(carte) : null; }, bout);
}
