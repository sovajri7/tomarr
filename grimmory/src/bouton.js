/* Le lien vers Tomarr dans le menu de Grimmory, pour les administrateurs. Il copie l'allure de la ligne « Tableau de bord ». */
(() => {
  const ADRESSE = "@ADRESSE@", ID = "lien-tomarr";
  const SIGNE = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 6.5C9.5 4.6 6 4.3 2.5 5v5.5c3-.6 5.5-.4 7.5.8M12 6.5C14.5 4.6 18 4.3 21.5 5v5.5c-3-.6-5.5-.4-7.5.8M12 6.5V20.5M9 18l3 3 3-3"/></svg>';
  let admin = null, demande = false, attente = 0;
  const jeton = () => { for (const k of ["accessToken_Internal", "accessToken"]) { const v = localStorage.getItem(k); if (v) return v.replace(/^"|"$/g, ""); } return null; };
  async function verifier() {
    const j = jeton(); if (!j || demande) return;
    demande = true;
    try { const r = await fetch("/api/v1/users/me", { headers: { Authorization: "Bearer " + j } }); if (r.ok) { const u = await r.json(); admin = !!(u.permissions && (u.permissions.admin || u.permissions.isAdmin)); } } catch { /* au prochain passage */ }
    setTimeout(() => { demande = false; }, 5000);
    if (admin) poser();
  }
  /* la ligne du menu qui mène à tous les livres : on remonte jusqu'à l'élément dont les voisins sont aussi des lignes */
  function ligne() {
    const m = document.querySelector("app-sidebar") || document.querySelector("aside, nav"); if (!m) return null;
    for (const ou of ["/all-books", "/series", "/authors"]) for (const a of m.querySelectorAll(`a[href="${ou}"]`)) {
      let e = a; while (e.parentElement && e.parentElement !== m && [...e.parentElement.querySelectorAll("a[href]")].every(x => e.contains(x) || x.closest("#" + ID))) e = e.parentElement;
      if (e.parentElement && e.parentElement !== m) return e;
    }
    return null;
  }
  function poser() {
    if (!jeton()) { admin = null; document.getElementById(ID)?.remove(); return; }
    if (admin === null) { verifier(); return; }
    if (!admin) return;
    const la = document.getElementById(ID), modele = ligne();
    if (!modele || la && la.parentElement === modele.parentElement) return;
    la?.remove();
    const n = modele.cloneNode(true), a = n.matches("a") ? n : n.querySelector("a"); n.id = ID;
    if (a !== n) [...a.parentElement.children].forEach(e => e !== a && e.remove());  // le nombre de livres et le menu de la ligne copiée
    n.querySelectorAll("button, .tabular-nums").forEach(b => b.remove());
    a.setAttribute("href", ADRESSE); a.setAttribute("title", "Ouvrir Tomarr"); a.removeAttribute("aria-current");
    for (const e of [a, ...a.querySelectorAll("*")]) for (const x of [...e.attributes]) if (/^(aria-describedby|id)$/.test(x.name)) e.removeAttribute(x.name);
    const signe = n.querySelector("app-icon-display") || n.querySelector("svg, i"); if (signe) { signe.innerHTML = ""; signe.innerHTML = SIGNE; }
    const nom = n.querySelector(".truncate"); if (nom) nom.textContent = "Tomarr"; else return;
    const groupe = [...modele.parentElement.children].filter(e => e.tagName === modele.tagName && e.querySelector("a[href]")); (groupe.at(-1) || modele).after(n);
  }
  const plus_tard = () => { if (!attente) attente = setTimeout(() => { attente = 0; poser(); }, 120); };
  new MutationObserver(plus_tard).observe(document.documentElement, { childList: true, subtree: true });
  plus_tard();
})();
