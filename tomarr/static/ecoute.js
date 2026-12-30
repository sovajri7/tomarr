import { S, h, api, annoncer, majuscule, icone, image, fenetre } from "./outils.js";
import { memoire, reprise, nomDe } from "./lire.js";
import { adresseHors, sonHors } from "./hors.js";

/* ---------- écouter : un seul lecteur, posé en bas, qui continue pendant que l'on se promène ---------- */
const VITESSES = [.8, 1, 1.15, 1.25, 1.5, 1.75, 2], temps = s => { s = Math.max(0, Math.floor(s || 0)); const H = Math.floor(s / 3600), M = Math.floor(s / 60) % 60, X = String(s % 60).padStart(2, "0"); return H ? `${H}:${String(M).padStart(2, "0")}:${X}` : `${M}:${X}`; };
let A = null;
S.taire = () => { if (!A) return; A.m.partir(); Object.values(A.entiers).forEach(u => u && setTimeout(() => URL.revokeObjectURL(u), 1000)); A.son.pause(); A.son.removeAttribute("src"); A.son.load(); A.barre.remove(); A.panneau?.close(); clearInterval(A.rythme); clearTimeout(A.sommeil); document.body.classList.remove("ecoute"); if (navigator.mediaSession) navigator.mediaSession.metadata = null; A = null; };
S.ecouter = async id => {
  if (A?.d.id === id) { A.son.play().catch(() => {}); return ouvrirPanneau(); }
  const son = new Audio(adresseHors(id, `/api/livre/${id}/son/0`)); son.preload = "auto"; son.muted = true; son.play().catch(() => {});  // le geste de la personne autorise la lecture, même si la fiche arrive juste après
  let d; try { d = await api(adresseHors(id, `livre/${id}/pages`)); } catch (x) { return annoncer(majuscule(x.message), true); }
  if (d.genre !== "son") return annoncer("Ce livre ne s'écoute pas.", true);
  S.taire();
  const pistes = d.son.pistes, debuts = []; let somme = 0; for (const p of pistes) { debuts.push(somme); somme += p.duree; }
  const a = A = { d, son, m: memoire(d), pistes, debuts, total: somme || 1, piste: 0, vise: null, sommeil: null, entiers: {} }, r = reprise(d), pos = r && r.part < 99.5 ? r.position : null;
  const s = { jouer: h("button", { type: "button", class: "jouer", "aria-label": "Lire ou mettre en pause", onclick: basculer }, icone("lecture")), titre: h("b", {}), chap: h("small", {}), fil: h("i", {}) };
  a.s = s; const nom = nomDe(d); s.titre.textContent = nom;
  a.barre = h("aside", { class: "platine", "aria-label": "Écoute en cours" }, h("span", { class: "platine-fil" }, s.fil), h("button", { type: "button", class: "platine-quoi", "aria-label": `${nom}, ouvrir le lecteur`, onclick: ouvrirPanneau }, h("span", { class: "vignette" }, image(d.image, d.titre, true)), h("span", {}, s.titre, s.chap)),
    h("button", { type: "button", class: "rond", title: "30 secondes en arrière", "aria-label": "30 secondes en arrière", onclick: () => sauter(-30) }, icone("recule")), s.jouer, h("button", { type: "button", class: "rond", title: "30 secondes en avant", "aria-label": "30 secondes en avant", onclick: () => sauter(30) }, icone("avance")), h("button", { type: "button", class: "rond", title: "Arrêter l'écoute", "aria-label": "Arrêter l'écoute", onclick: () => S.taire() }, icone("croix")));
  document.body.append(a.barre); document.body.classList.add("ecoute");
  son.addEventListener("timeupdate", peindre); son.addEventListener("play", peindre); son.addEventListener("pause", () => { peindre(); retenir(); A?.m.partir(); });
  son.addEventListener("ended", () => { if (A !== a) return; if (a.piste < pistes.length - 1) aller_(a.piste + 1, 0, true); else { a.m.poser({ piste: a.piste, ms: Math.round(1000 * pistes[a.piste].duree) }, 100); a.m.partir(); annoncer(`${nom} : terminé`); } });
  son.addEventListener("error", async () => {
    if (A !== a || !son.getAttribute("src")) return; const k = a.piste, t = a.vise ?? son.currentTime ?? 0;
    if (son.getAttribute("src").includes("hors=1") && !(k in a.entiers)) { a.entiers[k] = await sonHors(id, k).catch(() => null); if (A === a && a.piste === k && a.entiers[k]) return aller_(k, t, true); if (A !== a) return; }
    annoncer("L'écoute s'est interrompue. Appuie sur lecture pour reprendre.", true); 
  });
  son.addEventListener("loadedmetadata", () => { if (a.vise !== null) { son.currentTime = a.vise; a.vise = null; } son.playbackRate = vitesse(); });
  a.rythme = setInterval(() => { if (!son.paused) retenir(); }, 10000);
  if (navigator.mediaSession) {
    navigator.mediaSession.metadata = new MediaMetadata({ title: nom, artist: d.auteur || "", album: "Tomarr", artwork: d.image ? [{ src: d.image, sizes: "512x512" }] : [] });
    for (const [k, f] of [["play", () => son.play()], ["pause", () => son.pause()], ["seekbackward", () => sauter(-30)], ["seekforward", () => sauter(30)], ["previoustrack", () => chapitre(-1)], ["nexttrack", () => chapitre(1)]]) try { navigator.mediaSession.setActionHandler(k, f); } catch { /* ce navigateur ne connaît pas ce bouton */ }
  }
  aller_(Math.min(pistes.length - 1, pos?.piste || 0), (pos?.ms || 0) / 1000, true); peindre(); ouvrirPanneau();
};
const vitesse = () => +localStorage.getItem("tomarr-vitesse") || 1;
const ici = () => A ? A.debuts[A.piste] + (A.vise ?? A.son.currentTime ?? 0) : 0;
function basculer() { if (!A) return; if (A.son.error) return aller_(A.piste, ici() - A.debuts[A.piste], true); A.son.paused ? A.son.play().catch(x => { if (x.name === "NotAllowedError") annoncer("Appuie encore une fois sur lecture.", true); }) : A.son.pause(); }
function aller_(piste, s, jouer) {
  const a = A; a.piste = piste; a.vise = Math.max(0, s); const u = a.entiers[piste] || adresseHors(a.d.id, `/api/livre/${a.d.id}/son/${piste}`); a.son.muted = false;
  if (a.son.getAttribute("src") !== u || a.son.error) { a.son.src = u; a.son.load(); } else if (a.son.readyState > 0) { a.son.currentTime = a.vise; a.vise = null; }
  if (jouer) a.son.play().catch(() => {}); peindre();
}
function vers(t) { if (!A) return; t = Math.max(0, Math.min(A.total - 1, t)); let k = A.debuts.length - 1; while (k > 0 && A.debuts[k] > t) k--; aller_(k, t - A.debuts[k], !A.son.paused); retenir(); }
const sauter = n => vers(ici() + n), chapitres = () => A.d.son.chapitres.map(c => ({ ...c, t: A.debuts[c.piste] + c.debut }));
const enCours = () => { let r = -1; const t = ici() + .5; chapitres().forEach((c, i) => { if (c.t <= t) r = i; }); return r; };
function chapitre(n) { const l = chapitres(), k = enCours(); if (n < 0 && ici() - (l[k]?.t || 0) > 4) return vers(l[k].t); if (l[k + n]) vers(l[k + n].t + .05); else if (n < 0) vers(0); }
function retenir() { if (!A) return; const t = ici(); A.m.poser({ piste: A.piste, ms: Math.round(1000 * (t - A.debuts[A.piste])) }, 100 * t / A.total); }
function peindre() {
  if (!A) return; const { s, son, total } = A, t = ici(), pause = son.paused, k = enCours(), l = A.d.son.chapitres;
  if (s.etat !== pause) { s.etat = pause; s.jouer.replaceChildren(icone(pause ? "lecture" : "pauser")); if (navigator.mediaSession) navigator.mediaSession.playbackState = pause ? "paused" : "playing"; }
  s.fil.style.width = `${100 * t / total}%`; s.chap.textContent = `${l[k]?.titre ? l[k].titre + ", " : ""}reste ${temps(total - t)}`; A.maj?.(t, k, pause);
}
function ouvrirPanneau() {
  if (!A || A.panneau) return; const { d, total } = A, l = chapitres(), p = A.panneau = fenetre("Écoute", { class: "ecouteur" });
  const fil = h("input", { type: "range", min: "0", max: String(Math.floor(total)), step: "1", "aria-label": "Position dans le livre" }), gauche = h("span", {}), droite = h("span", {}), chap = h("p", { class: "dit" }), jouer = h("button", { type: "button", class: "jouer grand", "aria-label": "Lire ou mettre en pause", onclick: basculer }); let tient = false, etat = null, vu = null;
  fil.addEventListener("input", () => { tient = true; gauche.textContent = temps(+fil.value); }); fil.addEventListener("change", () => { tient = false; vers(+fil.value); });
  const liste = l.length > 1 && h("div", { class: "chapitres" }, l.map((c, i) => h("button", { type: "button", onclick: () => vers(c.t + .05) }, h("span", {}, c.titre), h("small", {}, temps((l[i + 1]?.t ?? total) - c.t)))));
  const v = h("select", { class: "champ mince", "aria-label": "Vitesse", onchange: () => { localStorage.setItem("tomarr-vitesse", v.value); if (A) A.son.playbackRate = +v.value; } }, VITESSES.map(x => h("option", { value: x, selected: x === vitesse() }, `Vitesse ${String(x).replace(".", ",")}`)));
  const z = h("select", { class: "champ mince", "aria-label": "Minuteur", onchange: () => { clearTimeout(A.sommeil); A.dort = z.value; if (+z.value) { A.sommeil = setTimeout(() => { if (A) { A.son.pause(); A.dort = ""; annoncer("Bonne nuit, l'écoute est en pause"); } }, +z.value * 6e4); annoncer(`Pause dans ${z.value} minutes`); } } }, [["", "Minuteur"], ["15", "Pause dans 15 min"], ["30", "Pause dans 30 min"], ["45", "Pause dans 45 min"], ["60", "Pause dans 1 h"]].map(([x, n]) => h("option", { value: x, selected: x === (A.dort || "") }, n)));
  p.append(h("div", { class: "corps" }, h("div", { class: "ecouteur-tete" }, h("span", { class: "jaquette" }, image(d.image, d.titre, true, "grande")), h("div", { class: "ecouteur-dit" }, h("h2", {}, nomDe(d)), h("p", {}, d.auteur), chap)), fil, h("div", { class: "durees" }, gauche, droite),
    h("div", { class: "manettes" }, l.length > 1 && h("button", { type: "button", class: "rond", title: "Chapitre précédent", "aria-label": "Chapitre précédent", onclick: () => chapitre(-1) }, icone("gauche")), h("button", { type: "button", class: "saut", "aria-label": "30 secondes en arrière", onclick: () => sauter(-30) }, icone("recule"), "30 s"), jouer, h("button", { type: "button", class: "saut", "aria-label": "30 secondes en avant", onclick: () => sauter(30) }, "30 s", icone("avance")), l.length > 1 && h("button", { type: "button", class: "rond", title: "Chapitre suivant", "aria-label": "Chapitre suivant", onclick: () => chapitre(1) }, icone("droite"))),
    h("div", { class: "pied" }, v, z), liste), h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => p.close() }, "Réduire"), h("button", { type: "button", class: "lien", onclick: () => S.taire() }, "Arrêter l'écoute")));
  A.maj = (t, k, pause) => { if (!tient) { fil.value = String(Math.floor(t)); gauche.textContent = temps(t); } droite.textContent = "-" + temps(total - t); chap.textContent = l[k]?.titre || ""; if (etat !== pause) { etat = pause; jouer.replaceChildren(icone(pause ? "lecture" : "pauser")); } if (liste && vu !== k) { liste.children[vu]?.removeAttribute("aria-current"); vu = k; const c = liste.children[k]; if (c) { c.setAttribute("aria-current", "true"); liste.scrollTop = c.offsetTop - liste.offsetTop - 60; } } };
  p.addEventListener("close", () => { if (A) { A.panneau = null; A.maj = null; } }); p.showModal(); jouer.focus(); peindre();
}
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden" && A) { retenir(); A.m.partir(); } });
addEventListener("pagehide", () => { if (A) { retenir(); A.m.partir(); } });
