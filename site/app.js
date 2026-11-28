// Veille OT Eau — affichage côté client.
// Sécurité : tout le contenu des items vient de sources externes NON FIABLES.
// On construit le DOM avec createElement + textContent uniquement (jamais innerHTML),
// et seuls les liens http(s) sont rendus cliquables.
"use strict";

(function () {
  const PAGE = 50;
  const CLE_LUS = "veille-ot:lus";
  const CLE_THEME = "veille-ot:theme";
  const CATEGORIES = {
    reglementaire: "Réglementaire", avis_securite: "Avis de sécurité",
    menace: "Menace", produit: "Produit", autre: "Autre",
  };

  const $ = (id) => document.getElementById(id);
  const etat = { items: [], sources: {}, lus: new Set(), limite: PAGE };

  // ---------- stockage local (peut être indisponible) ----------
  function lireStockage(cle) {
    try { return window.localStorage.getItem(cle); } catch (e) { return null; }
  }
  function ecrireStockage(cle, valeur) {
    try { window.localStorage.setItem(cle, valeur); } catch (e) { /* mode privé, etc. */ }
  }
  function chargerLus() {
    try {
      const v = JSON.parse(lireStockage(CLE_LUS) || "[]");
      if (Array.isArray(v)) etat.lus = new Set(v.filter((x) => typeof x === "string"));
    } catch (e) { etat.lus = new Set(); }
  }
  function sauverLus() { ecrireStockage(CLE_LUS, JSON.stringify([...etat.lus])); }

  // ---------- utilitaires DOM ----------
  function el(tag, attrs, ...enfants) {
    const n = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") n.className = v;
        else n.setAttribute(k, v);
      }
    }
    for (const e of enfants) {
      if (e === null || e === undefined) continue;
      n.append(typeof e === "string" ? document.createTextNode(e) : e);
    }
    return n;
  }
  function urlSure(u) {
    try {
      const p = new URL(u);
      return (p.protocol === "https:" || p.protocol === "http:") ? p.href : null;
    } catch (e) { return null; }
  }
  function lienExterne(url, texte, cls) {
    const sur = urlSure(url);
    if (!sur) return el("span", { class: cls }, texte);
    return el("a", { href: sur, target: "_blank", rel: "noopener noreferrer", class: cls }, texte);
  }
  const fmtDate = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeZone: "Europe/Paris" });
  const fmtDateHeure = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Paris" });
  function date(d, avecHeure) {
    const x = new Date(d);
    return isNaN(x) ? "—" : (avecHeure ? fmtDateHeure : fmtDate).format(x);
  }
  function nomSource(id) { return etat.sources[id] || id; }
  function sansAccents(s) {
    return String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  }

  // ---------- thème ----------
  const THEMES = ["auto", "light", "dark"];
  const LIBELLES_THEME = { auto: "auto", light: "clair", dark: "sombre" };
  function appliquerTheme(t) {
    if (t === "auto") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", t);
    $("theme").textContent = "Thème : " + LIBELLES_THEME[t];
  }
  function initTheme() {
    let t = lireStockage(CLE_THEME);
    if (!THEMES.includes(t)) t = "auto";
    appliquerTheme(t);
    $("theme").addEventListener("click", () => {
      t = THEMES[(THEMES.indexOf(t) + 1) % THEMES.length];
      ecrireStockage(CLE_THEME, t);
      appliquerTheme(t);
    });
  }

  // ---------- onglets ----------
  function afficherVue(vue) {
    document.querySelectorAll(".onglet").forEach((o) => {
      const actif = o.dataset.vue === vue;
      o.classList.toggle("actif", actif);
      o.setAttribute("aria-pressed", String(actif));
      $("vue-" + o.dataset.vue).hidden = !actif;
    });
  }
  function initOnglets() {
    document.querySelectorAll(".onglet").forEach((b) => {
      b.addEventListener("click", () => afficherVue(b.dataset.vue));
    });
    $("alerte-voir").addEventListener("click", () => afficherVue("sante"));
  }

  // ---------- liste ----------
  function filtrer() {
    const q = sansAccents($("q").value.trim());
    const termes = q ? q.split(/\s+/) : [];
    const src = $("f-source").value, four = $("f-fournisseur").value, cat = $("f-categorie").value;
    const periode = $("f-periode").value;
    const depuis = periode ? Date.now() - Number(periode) * 86400000 : 0;
    const nonLus = $("f-nonlus").checked;
    const res = etat.items.filter((it) =>
      (!src || it.source === src) &&
      (!four || it.fournisseur === four) &&
      (!cat || it.categorie === cat) &&
      (!depuis || it._t >= depuis) &&
      (!nonLus || !etat.lus.has(it.id)) &&
      termes.every((t) => it._texte.includes(t)));
    const tri = $("tri").value;
    res.sort(tri === "date" ? (a, b) => b._t - a._t : (a, b) => b.score - a.score || b._t - a._t);
    return res;
  }

  function carte(it) {
    const lu = etat.lus.has(it.id);
    const bouton = el("button", { type: "button", class: "lien-lu" }, lu ? "Marquer non lu" : "Marquer lu");
    const li = el("li", { class: "item" + (lu ? " lu" : "") },
      el("div", { class: "score" + (it.score >= 60 ? " fort" : ""), title: "Score" }, String(it.score)),
      el("div", { class: "item-corps" },
        lienExterne(it.url, it.titre, "item-titre"),
        el("div", { class: "meta" },
          el("span", null, nomSource(it.source)),
          el("span", null, date(it.date_publication)),
          el("span", { class: "etiquette " + it.categorie }, CATEGORIES[it.categorie] || it.categorie),
          it.fournisseur ? el("span", { class: "etiquette" }, it.fournisseur) : null,
          it.kev ? el("span", { class: "etiquette" }, "KEV") : null,
          it.cvss !== null && it.cvss !== undefined ? el("span", { class: "etiquette" }, "CVSS " + it.cvss) : null),
        it.resume_source ? el("p", { class: "extrait" }, it.resume_source) : null,
        el("div", { class: "actions" },
          el("details", null, el("summary", null, "Pourquoi ce score ?"),
            el("ul", null, ...(it.regles || []).map((r) => el("li", null, r)))),
          bouton)));
    bouton.addEventListener("click", () => {
      if (etat.lus.has(it.id)) etat.lus.delete(it.id); else etat.lus.add(it.id);
      sauverLus();
      afficherListe(false);
    });
    return li;
  }

  function afficherListe(reinitialiser) {
    if (reinitialiser) etat.limite = PAGE;
    const res = filtrer();
    const visibles = res.slice(0, etat.limite);
    $("liste").replaceChildren(...visibles.map(carte));
    $("compteur").textContent = res.length + " item(s)" + (res.length > visibles.length ? ", " + visibles.length + " affichés" : "");
    $("plus").hidden = res.length <= visibles.length;
  }

  function ligneCourte(it) {
    return el("li", null, lienExterne(it.url, it.titre),
      el("span", { class: "discret" }, "· " + nomSource(it.source) + " · " + it.score));
  }

  function afficherBandeaux() {
    const maintenant = Date.now();
    let top = etat.items.filter((it) => maintenant - it._t < 3 * 86400000);
    if (top.length < 3) top = etat.items.filter((it) => maintenant - it._t < 7 * 86400000);
    top = top.slice().sort((a, b) => b.score - a.score).slice(0, 5);
    $("top").replaceChildren(...(top.length ? top.map(ligneCourte) : [el("li", { class: "discret" }, "Rien de récent.")]));

    const regl = etat.items
      .filter((it) => it.categorie === "reglementaire" && maintenant - it._t < 30 * 86400000)
      .sort((a, b) => b._t - a._t).slice(0, 8);
    $("surveiller").replaceChildren(...(regl.length ? regl.map(ligneCourte)
      : [el("li", { class: "discret" }, "Aucun changement réglementaire détecté sur 30 jours.")]));
  }

  function remplirSelect(id, valeurs, libelle) {
    const s = $(id);
    for (const v of valeurs) s.append(el("option", { value: v }, libelle ? libelle(v) : v));
  }

  // ---------- santé ----------
  function afficherSante(sante) {
    const enAlerte = [];
    const lignes = sante.map((s) => {
      if (s.muette || s.statut !== "ok") enAlerte.push(s.nom);
      const ok = s.statut === "ok";
      return el("tr", { class: s.muette ? "muette" : null },
        el("td", null, lienExterne(s.url, s.nom)),
        el("td", { class: ok ? "statut-ok" : "statut-ko" },
          ok ? "OK" : ({ interdit: "Interdit (robots.txt)", instable: "Page instable" }[s.statut] || "Erreur"),
          s.muette ? el("div", { class: "discret" }, "Rien depuis " + s.alerte_silence_jours + " j") : null),
        el("td", null, s.dernier_succes ? date(s.dernier_succes, true) : "jamais"),
        el("td", null, s.derniere_publication ? date(s.derniere_publication) : "—"),
        el("td", null, String(s.items_total ?? 0)),
        el("td", null, s.erreur || ""));
    });
    $("sante").replaceChildren(...lignes);
    if (enAlerte.length) {
      $("badge-sante").textContent = String(enAlerte.length);
      $("badge-sante").hidden = false;
      $("alerte-texte").textContent = "⚠ " + enAlerte.length + " source(s) en alerte (erreur ou rien de nouveau) : "
        + enAlerte.join(", ") + ".";
      $("alerte-sources").hidden = false;
    }
  }

  async function charger(chemin) {
    const r = await fetch(chemin, { cache: "no-cache" });
    if (!r.ok) throw new Error(chemin + " : HTTP " + r.status);
    return r.json();
  }

  async function init() {
    initTheme();
    initOnglets();
    chargerLus();
    try {
      const [items, sante, meta] = await Promise.all(
        [charger("data/items.json"), charger("data/health.json"), charger("data/meta.json")]);
      etat.sources = meta.sources || {};
      $("genere").textContent = "Mis à jour le " + date(meta.genere_le, true);
      etat.items = items.map((it) => Object.assign(it, {
        _t: new Date(it.date_publication).getTime() || 0,
        _texte: sansAccents([it.titre, it.resume_source, it.fournisseur, (it.cves || []).join(" ")].join(" ")),
      }));
      remplirSelect("f-source", Object.keys(etat.sources), nomSource);
      remplirSelect("f-fournisseur", [...new Set(etat.items.map((i) => i.fournisseur).filter(Boolean))].sort());
      afficherBandeaux();
      afficherListe(true);
      afficherSante(sante);
    } catch (e) {
      $("erreur").textContent = "Impossible de charger les données : " + e.message;
      $("erreur").hidden = false;
    }
    let minuterie;
    $("q").addEventListener("input", () => { clearTimeout(minuterie); minuterie = setTimeout(() => afficherListe(true), 150); });
    $("filtres").addEventListener("change", () => afficherListe(true));
    $("filtres").addEventListener("submit", (e) => e.preventDefault());
    $("plus").addEventListener("click", () => { etat.limite += PAGE; afficherListe(false); });
  }

  init();
})();
