/* avant tout affichage : la teinte et la langue choisies la dernière fois */
try { document.documentElement.dataset.theme = localStorage.getItem("tomarr-teinte") || "sombre"; } catch { document.documentElement.dataset.theme = "sombre"; }
try { const e = JSON.parse(localStorage.getItem("tomarr-ecran")), r = document.documentElement; if (e) { r.dataset.taille = e.taille; r.dataset.sous = e.sous; if (e.t !== undefined) for (const [k, v] of [["--t", e.t], ["--k", .5], ["--p", .55]]) r.style.setProperty(k, v); } } catch { /* rien de retenu */ }
window.tomarrLangue = (() => { let v = ""; try { v = localStorage.getItem("tomarr-langue"); } catch { /* navigation privée */ } return v || ((navigator.languages || [navigator.language || "fr"]).some(l => /^fr/i.test(l)) ? "fr" : "en"); })();
if (window.tomarrLangue !== "fr") window.tomarrMots = fetch(new URL(window.tomarrLangue + ".json", document.currentScript.src)).then(r => r.ok ? r.json() : null).catch(() => null);
/* qui est là ? demandé tout de suite, pendant que le reste se charge */
window.tomarrEtat = fetch("/api/etat").catch(() => null);
/* l'accueil aussi, quand c'est lui que l'on ouvre et que l'on est déjà venu */
try { if (/^#?(\/accueil)?$/.test(location.hash) && localStorage.getItem("tomarr-accueil")) window.tomarrAccueil = fetch("/api/accueil", { headers: { "X-Tomarr": "1" } }).then(r => r.ok ? r.json() : null).catch(() => null); } catch { /* l'accueil le demandera lui-même */ }
