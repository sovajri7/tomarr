/* ce que Découvrir, l'accueil et la bibliothèque ont en commun : les genres rangés en allées dans leur panneau, et les rangées qui défilent de côté */
import { S, h, icone, signal, fenetre, niveler, echelle, doux } from "./outils.js";

/* ---------- les allées : tous les genres, rangés comme en librairie. `n`, quand on le connaît, dit combien il y en a ---------- */
export function allees(coins, actif, choisir) {
  const lots = new Map(); for (const c of coins) lots.has(c.famille) ? lots.get(c.famille).push(c) : lots.set(c.famille, [c]);
  const b = (id, nom, signe, n) => h("button", { type: "button", "data-coin": id, "aria-pressed": String(id === actif), onclick: () => choisir(id) }, signal(signe), h("span", {}, nom), n > 0 && h("small", {}, String(n)));
  return [b("", "Tous les genres", "livre"), ...[...lots].map(([f, l]) => h("div", { class: "famille" }, f && h("h3", {}, f), l.map(c => b(c.id, c.nom, c.icone, c.n))))];
}
/* tous d'un coup : le menu s'ouvre sous le bouton, ou en bas d'un téléphone. Une famille reste entière, et chaque colonne commence par un titre */
function menuGenres(bouton, coins, coin, choisir) {
  const d = fenetre("Choisir un genre", { class: "plan" }), [tous, ...familles] = allees(coins, coin, id => { d.close(); choisir(id); });
  d.append(h("header", {}, h("h2", {}, "Choisir un genre")), h("div", { class: "corps allees" }, tous, h("div", { class: "familles" }, familles))); d.showModal();
  if (innerWidth <= 820) return; const b = bouton.getBoundingClientRect(), { offsetWidth: l, offsetHeight: H } = d, entre = (a, x, z) => Math.max(a, Math.min(x, z));
  Object.assign(d.style, { margin: "0", left: entre(16, b.left + b.width / 2 - l / 2, innerWidth - l - 16) + "px", top: entre(16, b.bottom + 8, innerHeight - H - 16) + "px" });
}
export function choixGenre(coins, coin, choisir) {
  const c = coins.find(x => x.id === coin);
  return h("button", { type: "button", class: "choix-genre", "aria-haspopup": "dialog", "aria-pressed": String(!!c), onclick: e => menuGenres(e.currentTarget, coins, coin, choisir) }, c ? signal(c.icone) : icone("filtre"), c ? c.nom : [h("span", { class: "long" }, "Tous les genres"), h("span", { class: "court" }, "Genres")], icone("bas"));
}
/* les genres toujours sous les yeux : une colonne à gauche, ou une ligne qui défile et reste en haut sur un petit écran. Seul ce qui change se redessine */
export function colonneGenres(choisir) {
  const trait = () => h("button", { type: "button", disabled: true }, h("span", { class: "trait" })), e = h("nav", { class: "allees", "aria-label": "Genres" }, Array.from({ length: 15 }, trait)); let su = "", coins = [], coin = "";
  e.poser = (l, c) => {
    const cle = JSON.stringify(l.map(x => [x.id, x.n])), neuf = c !== coin || !su; coins = l; coin = c;
    if (cle !== su) { const avant = su, x = avant && e.scrollLeft, y = avant && e.scrollTop; su = cle; e.replaceChildren(h("button", { type: "button", class: "tout-voir", title: "Tous les genres", "aria-label": "Voir tous les genres", onclick: v => menuGenres(v.currentTarget, coins, coin, choisir) }, icone("filtre")), ...allees(l, c, choisir)); if (avant) { e.scrollLeft = x; e.scrollTop = y; } }
    for (const b of e.querySelectorAll("[data-coin]")) b.setAttribute("aria-pressed", String(b.dataset.coin === c)); if (neuf) enVueDans(e);
  };
  return e;
}
/* dans une ligne ou une colonne qui défile, ce qui est choisi reste en vue. Regardé une fois la page dessinée : la mesurer plus tôt la ralentirait */
export const enVueDans = (e, vite = true) => requestAnimationFrame(() => setTimeout(() => {
  const b = e.querySelector("[aria-pressed=true]"); if (!b || e.scrollWidth <= e.clientWidth + 2 && e.scrollHeight <= e.clientHeight + 2) return;
  const r = b.getBoundingClientRect(), q = e.getBoundingClientRect(), left = r.left < q.left + 12 || r.right > q.right - 12 ? r.left - q.left - (q.width - r.width) / 2 : 0, top = r.top < q.top || r.bottom > q.bottom - 12 ? r.top - q.top - (q.height - r.height) / 2 : 0;
  if (left || top) e.scrollBy({ left, top, behavior: vite || doux.matches ? "instant" : "smooth" });
}));
/* des choix côte à côte. Les mêmes que tout à l'heure : seul celui qui est pris change, la ligne ne bouge pas et le clavier reste où il est. `bout` : ce qui vient après eux */
export function poserOnglets(e, l, actif, choisir, bout) {
  const cle = JSON.stringify(l.map(x => [x.id, x.nom, x.n])), ici = e.contains(document.activeElement) ? document.activeElement.dataset.id : null;
  if (e.choix !== cle) {
    e.choix = cle; e.replaceChildren(...l.map(x => h("button", { type: "button", "data-id": x.id, "data-g": x.g, onclick: () => choisir(x.id) }, x.signe && icone(x.signe), x.nom, x.n > 0 && h("small", {}, String(x.n)))), ...(bout ? [bout()] : []));
    if (ici != null) [...e.children].find(b => b.dataset.id === ici)?.focus({ preventScroll: true });
  }
  for (const b of e.children) if (b.dataset.id != null) b.setAttribute("aria-pressed", String(b.dataset.id === actif)); enVueDans(e, false);
}

/* ---------- une piste : elle défile de côté, à la molette, au doigt ou avec ses deux flèches, qui viennent à ses bords quand la souris y est ---------- */
export function piste(classe = "") {
  const p = niveler(h("div", { class: "piste " + classe }), true), pousser = s => p.scrollBy({ left: s * Math.max(240, p.clientWidth - 160), behavior: "smooth" });
  const f = (s, nom) => h("button", { type: "button", class: "fleche", "aria-label": nom, onclick: () => pousser(s) }, icone(s < 0 ? "gauche" : "droite")), avant = f(-1, "Revenir en arrière"), apres = f(1, "Voir la suite"), e = h("span", { class: "fleches" }, avant, apres);
  /* quatre livres dans une rangée faite pour dix laisseraient un grand vide : ils se couchent, le titre à côté de la couverture */
  let large = pleine.l === innerWidth ? pleine.p : 0, pres = false;
  const ranger = () => { const l = p.children, col = (classe.includes("grande") ? 192 : 156) * echelle(); if (large) p.classList.toggle("peu", l.length > 0 && l.length * col < large * .62 && [...l].every(x => x.classList.contains("livre"))); };
  const dire = () => { avant.disabled = p.scrollLeft < 8; apres.disabled = p.scrollLeft > p.scrollWidth - p.clientWidth - 8; e.hidden = avant.disabled && apres.disabled; };
  const placer = () => { const c = p.firstElementChild, d = c?.querySelector(".dos") || c, ou = p.offsetParent; if (!d || !ou) return; const a = d.getBoundingClientRect(), milieu = a.top - ou.getBoundingClientRect().top + a.height / 2; e.style.setProperty("--y", Math.round(milieu) + "px"); };
  /* les flèches ne se montrent qu'à la souris ou au clavier : elles ne se placent qu'à ce moment-là */
  const fleches = () => { if (pres) { dire(); placer(); } }; p.approcher = () => { pres = true; fleches(); };
  p.addEventListener("scroll", () => { p.glissee = true; if (pres) dire(); }, { passive: true });
  new ResizeObserver(([x]) => { large = x.borderBoxSize?.[0]?.inlineSize || p.clientWidth; if (large) pleine = { l: innerWidth, p: large }; ranger(); fleches(); }).observe(p); new MutationObserver(() => { ranger(); fleches(); }).observe(p, { childList: true });
  return { p, e };
}
let survolee = null, pleine = { l: 0, p: 0 };  // la largeur des rangées, la même pour toutes
for (const quand of ["pointerover", "focusin"]) document.addEventListener(quand, x => { const s = x.target.closest?.("section"); if (!s || s === survolee && quand === "pointerover") return; survolee = s; for (const p of s.querySelectorAll(".piste")) p.approcher?.(); }, { passive: true });
export const attente = (n = 14) => Array.from({ length: n }, () => h("span", { class: "fantome", "aria-hidden": "true" }));
/* une page qui arrive : des couvertures en attente, à la place où elles seront */
export const enAttendant = (n = 18) => niveler(h("div", { class: "mur", role: "status", "aria-label": "Lecture…" }, attente(n)));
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
/* un mur : d'abord de quoi remplir l'écran, un peu plus dès qu'il est dessiné, et la suite avant qu'on touche le bas de la page */
export function couler(m, l, carte, pas = 48) {
  let n = 0; const poser = k => { m.append(...l.slice(n, n + k).map(carte)); n += k; }, suivre = () => n < l.length && guet.observe(m.lastChild);
  const guet = new IntersectionObserver(x => { if (!m.closest(".ecran")) return guet.disconnect(); if (!x.some(y => y.isIntersecting)) return; guet.disconnect(); poser(pas); suivre(); }, { rootMargin: "1200px 0px" });
  if (S.remonte || l.length < pas) { poser(S.remonte ? 480 : pas); suivre(); return m; }  // une page que l'on retrouve à mi-hauteur se pose d'un coup, pour tomber juste
  poser(pas / 2); requestAnimationFrame(() => setTimeout(() => { if (m.closest(".ecran")) { poser(pas / 2); suivre(); } })); return m;
}
/* où l'on en est dans une rangée : le premier livre en vue, et sa place à l'écran. Redessinée, la rangée le remet au même endroit, même si un autre est arrivé avant lui */
const noms = new WeakMap(), nomDe = y => String(y?.id ?? y?.livre?.id ?? y?.oeuvre?.id ?? y?.nom ?? ""), bord = e => e.getBoundingClientRect().left;
const repere = p => { if (!p.glissee) return { x: 0, n: p.children.length }; const e = p.scrollLeft > 8 && [...p.children].find(c => noms.get(c) && bord(c) - bord(p) > -60); return { x: p.scrollLeft, n: p.children.length, nom: e && noms.get(e), d: e && bord(e) - bord(p) }; };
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
