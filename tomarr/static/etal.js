/* ce que Découvrir, l'accueil et la bibliothèque ont en commun : les genres rangés en allées, et les rangées qui défilent de côté */
import { h, icone, signal, fenetre, asseoir } from "./outils.js";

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
  const ranger = () => { const l = [...p.children], bas = p.classList.contains("trapu"); if (p.classList.toggle("trapu", l.some(x => x.dataset.g) && l.every(x => !x.dataset.g || ["bd", "webtoon"].includes(x.dataset.g))) !== bas) p.querySelectorAll(".dos>img").forEach(i => i.naturalWidth && asseoir(i)); const col = (classe.includes("grande") ? 192 : 156) * (+getComputedStyle(document.documentElement).getPropertyValue("--gr") || 1); p.classList.toggle("peu", l.length > 0 && l.length * col < p.clientWidth * .62 && l.every(x => x.classList.contains("livre"))); };
  const dire = () => { avant.disabled = p.scrollLeft < 8; apres.disabled = p.scrollLeft > p.scrollWidth - p.clientWidth - 8; e.hidden = avant.disabled && apres.disabled; };
  p.addEventListener("scroll", dire, { passive: true }); new ResizeObserver(() => { ranger(); dire(); }).observe(p); new MutationObserver(() => { ranger(); dire(); }).observe(p, { childList: true });
  return { p, e };
}
export const attente = (n = 14) => Array.from({ length: n }, () => h("span", { class: "fantome", "aria-hidden": "true" }));
/* la suite arrive avant qu'on touche le bord. `suivantes(n)` rend les cartes du paquet n, ou rien quand il n'y en a plus ; `bout` reste toujours en dernier */
export function sansFin(p, suivantes, bout) {
  let n = 0, occupe = false, fini = false, rates = 0; p.suite?.(); const vides_ = attente(5), oter = () => vides_.forEach(x => x.remove());
  const plus = async () => {
    if (occupe || fini) return; occupe = true;
    const lent = setTimeout(() => { if (p.sienne === plus) bout?.isConnected ? bout.before(...vides_) : p.append(...vides_); }, 120);
    try {
      for (let vides = 0; vides < 4;) {
        const l = await suivantes(n + 1); if (p.sienne !== plus) return oter(); n++;
        if (!l) { fini = true; break; }
        if (l.length) { oter(); bout?.isConnected ? bout.before(...l) : p.append(...l); break; } vides++;
      }
    } catch { fini = ++rates > 2; } finally { clearTimeout(lent); oter(); occupe = false; }  // une coupure d'un instant ne termine pas la liste
  };
  const guette = () => p.scrollLeft > p.scrollWidth - p.clientWidth * 2.2 && p.scrollLeft > 0 && plus();
  p.sienne = plus; p.addEventListener("scroll", guette, { passive: true }); p.suite = () => { p.removeEventListener("scroll", guette); p.sienne = null; }; return plus;
}
/* un mur : la suite se pose avant qu'on touche le bas de la page */
export function couler(m, l, carte, pas = 48) {
  let n = pas; m.append(...l.slice(0, pas).map(carte)); if (l.length <= pas) return m;
  const g = new IntersectionObserver(x => { if (!m.isConnected && n > pas) return g.disconnect(); if (!x.some(y => y.isIntersecting)) return; g.disconnect(); m.append(...l.slice(n, n + pas).map(carte)); n += pas; if (n < l.length) g.observe(m.lastChild); }, { rootMargin: "1200px 0px" });
  g.observe(m.lastChild); return m;
}
/* où l'on en est dans une rangée : le premier livre en vue, et sa place à l'écran. Redessinée, la rangée le remet au même endroit, même si un autre est arrivé avant lui */
const noms = new WeakMap(), nomDe = y => String(y?.id ?? y?.livre?.id ?? y?.oeuvre?.id ?? y?.nom ?? ""), bord = e => e.getBoundingClientRect().left;
const repere = p => { const e = p.scrollLeft > 8 && [...p.children].find(c => noms.get(c) && bord(c) - bord(p) > -60); return { x: p.scrollLeft, n: p.children.length, nom: e && noms.get(e), d: e && bord(e) - bord(p) }; };
function remettre(p, { x, n, nom, d }) {
  if (x <= 8) return; p.jusqua?.(n); const e = nom && [...p.children].find(c => noms.get(c) === nom);
  p.scrollTo({ left: e ? p.scrollLeft + bord(e) - bord(p) - d : x, behavior: "instant" });
}
/* une longue liste déjà connue : elle se pose par paquets */
export function derouler(p, l, carte, bout, pas = 24) {
  const la = repere(p); let n = 0; const paquet = () => { const y = l.slice(n, n + pas).map(z => { const e = carte(z); noms.set(e, nomDe(z)); return e; }); n += y.length; return y.length ? y : null; };
  p.replaceChildren(...(paquet() || []), ...(bout ? [bout] : [])); sansFin(p, paquet, bout);
  p.jusqua = k => { while (p.children.length < k) { const y = paquet(); if (!y) break; bout?.parentNode === p ? bout.before(...y) : p.append(...y); } }; remettre(p, la);
}
/* une page qui se redessine en entier rend à chaque rangée la place qu'elle avait */
export function memesRangs(noeud, f) {
  const titre = p => p.closest("section")?.querySelector("h2")?.textContent, rangs = () => [...noeud.querySelectorAll(".piste")], avant = new Map(rangs().map(p => [titre(p), repere(p)]));
  f(); for (const p of rangs()) if (avant.has(titre(p))) remettre(p, avant.get(titre(p)));
}
