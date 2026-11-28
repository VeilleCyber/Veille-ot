// Veille OT Eau — tableau de bord côté client.
// Sécurité : tout le contenu des items vient de sources externes NON FIABLES.
// Le DOM (y compris le SVG des graphiques) est construit avec createElement(NS) et
// textContent uniquement — jamais innerHTML — et seuls les liens http(s) sont cliquables.
"use strict";

(function () {
  const PAGE = 50;
  const JOUR = 86400000;
  const CLE_LUS = "veille-ot:lus";
  const CLE_THEME = "veille-ot:theme";
  const SVG = "http://www.w3.org/2000/svg";
  // Ordre fixe des catégories = ordre de la palette catégorielle (voir style.css).
  const CATEGORIES = [
    ["reglementaire", "Réglementaire"], ["avis_securite", "Avis de sécurité"],
    ["menace", "Menace"], ["produit", "Produit"], ["autre", "Autre"],
  ];
  const NOM_CAT = Object.fromEntries(CATEGORIES);

  const $ = (id) => document.getElementById(id);
  const etat = { items: [], sources: {}, sante: [], lus: new Set(), limite: PAGE, ouverts: new Set() };

  // ---------- stockage local (peut être indisponible) ----------
  function lireStockage(cle) { try { return window.localStorage.getItem(cle); } catch (e) { return null; } }
  function ecrireStockage(cle, v) { try { window.localStorage.setItem(cle, v); } catch (e) { /* mode privé */ } }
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
    appliquer(n, attrs, enfants);
    return n;
  }
  function svg(tag, attrs, ...enfants) {
    const n = document.createElementNS(SVG, tag);
    appliquer(n, attrs, enfants);
    return n;
  }
  function appliquer(n, attrs, enfants) {
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") n.setAttribute("class", v);
        else n.setAttribute(k, v);
      }
    }
    for (const e of enfants) {
      if (e === null || e === undefined || e === false) continue;
      n.append(typeof e === "string" || typeof e === "number" ? document.createTextNode(String(e)) : e);
    }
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
  const fmtDate = new Intl.DateTimeFormat("fr-FR", { day: "2-digit", month: "short", year: "numeric", timeZone: "Europe/Paris" });
  const fmtDateHeure = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Paris" });
  const fmtJour = new Intl.DateTimeFormat("fr-CA", { timeZone: "Europe/Paris" }); // AAAA-MM-JJ
  const fmtJourCourt = new Intl.DateTimeFormat("fr-FR", { day: "2-digit", month: "2-digit", timeZone: "Europe/Paris" });
  const fmtJourLong = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long", timeZone: "Europe/Paris" });
  function date(d, avecHeure) {
    const x = new Date(d);
    return isNaN(x) ? "—" : (avecHeure ? fmtDateHeure : fmtDate).format(x);
  }
  function nomSource(id) { return etat.sources[id] || id; }
  function sansAccents(s) { return String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, ""); }
  function couleurCat(cat) { return "var(--cat-" + (NOM_CAT[cat] ? cat : "autre") + ")"; }
  function scoreChip(score) {
    const n = score >= 60 ? 4 : score >= 30 ? 3 : score >= 15 ? 2 : 1;
    return el("span", { class: "score n" + n, title: "Score" }, String(score));
  }
  function categorie(cat) {
    const p = el("span", { class: "puce" });
    p.style.background = couleurCat(cat);
    return el("span", { class: "cat" }, p, NOM_CAT[cat] || cat);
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
    document.querySelectorAll(".onglet").forEach((b) => b.addEventListener("click", () => afficherVue(b.dataset.vue)));
    $("alerte-voir").addEventListener("click", () => afficherVue("sante"));
  }

  // ---------- indicateurs ----------
  function kpi(libelle, valeur, detail, petit) {
    return el("div", { class: "kpi" },
      el("div", { class: "kpi-libelle" }, libelle),
      el("div", { class: "kpi-valeur" + (petit ? " kpi-valeur-texte" : "") }, valeur),
      detail ? el("div", { class: "kpi-detail" }, detail) : null);
  }
  function depuis(jours) { return Date.now() - jours * JOUR; }
  function afficherKpis() {
    const it = etat.items;
    const j1 = it.filter((i) => i._t >= depuis(1));
    const j7 = it.filter((i) => i._t >= depuis(7));
    const j7prec = it.filter((i) => i._t >= depuis(14) && i._t < depuis(7));
    const regl = it.filter((i) => i.categorie === "reglementaire" && i._t >= depuis(30));
    const kev = it.filter((i) => i.kev && i._t >= depuis(30));
    const ok = etat.sante.filter((s) => s.statut === "ok").length;
    const alertes = etat.sante.filter((s) => s.alerte).length;
    const ecart = j7.length - j7prec.length;
    const etatSources = el("span", { class: "kpi-etat " + (alertes ? "ko" : "ok") },
      alertes ? "✕ " + alertes + " en alerte" : "✓ aucune alerte");
    $("kpis").replaceChildren(
      kpi("Dernières 24 h", String(j1.length), j1.filter((i) => i.score >= 60).length + " à score élevé (≥ 60)"),
      kpi("7 derniers jours", String(j7.length), (ecart >= 0 ? "+" : "") + ecart + " vs 7 jours précédents"),
      kpi("Réglementaire · 30 j", String(regl.length), regl.filter((i) => i.changement).length + " changement(s) de page détecté(s)"),
      kpi("Exploitées (KEV) · 30 j", String(kev.length), "CVE au catalogue CISA KEV"),
      kpi("Sources", ok + " / " + etat.sante.length, etatSources));
  }

  // ---------- graphique : news par jour, empilées par catégorie ----------
  function graduations(max) {
    const brut = max / 4;
    const p = Math.pow(10, Math.floor(Math.log10(Math.max(brut, 1))));
    const pas = [1, 2, 5, 10].map((m) => m * p).find((s) => s >= brut) || p * 10;
    const haut = Math.max(pas, Math.ceil(max / pas) * pas);
    const t = [];
    for (let v = 0; v <= haut; v += pas) t.push(v);
    return { haut, t };
  }
  function afficherVolume() {
    const NB = 14;
    const jours = [];
    for (let k = NB - 1; k >= 0; k--) {
      const d = new Date(Date.now() - k * JOUR);
      jours.push({ cle: fmtJour.format(d), date: d, parCat: Object.fromEntries(CATEGORIES.map(([c]) => [c, 0])), total: 0 });
    }
    const index = Object.fromEntries(jours.map((j, i) => [j.cle, i]));
    for (const it of etat.items) {
      if (it._t < depuis(NB + 1)) continue;
      const i = index[fmtJour.format(new Date(it._t))];
      if (i === undefined) continue;
      const c = NOM_CAT[it.categorie] ? it.categorie : "autre";
      jours[i].parCat[c]++;
      jours[i].total++;
    }
    const presentes = CATEGORIES.filter(([c]) => jours.some((j) => j.parCat[c] > 0));

    // Légende (toujours présente : plusieurs séries).
    $("legende").replaceChildren(...presentes.map(([c, nom]) => {
      const p = el("span", { class: "puce" }); p.style.background = couleurCat(c);
      return el("li", null, p, nom);
    }));

    const W = 640, H = 210, G = 30, D = 6, Hb = 22, Ht = 8;
    const larg = W - G - D, haut = H - Hb - Ht;
    const { haut: maxY, t } = graduations(Math.max(1, ...jours.map((j) => j.total)));
    const y = (v) => Ht + haut - (v / maxY) * haut;
    const pasX = larg / NB, barre = Math.min(26, pasX - 6);
    const racine = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Nombre de news par jour sur 14 jours, par catégorie" });

    for (const v of t) {
      racine.append(svg("line", { class: v === 0 ? "ligne-base" : "ligne-grille", x1: G, x2: W - D, y1: y(v), y2: y(v) }));
      racine.append(svg("text", { class: "axe", x: G - 6, y: y(v) + 3, "text-anchor": "end" }, String(v)));
    }
    jours.forEach((j, i) => {
      const x = G + i * pasX + (pasX - barre) / 2;
      let base = 0;
      const segments = presentes.filter(([c]) => j.parCat[c] > 0);
      segments.forEach(([c], k) => {
        const v = j.parCat[c];
        const y0 = y(base), y1 = y(base + v);
        const ecart = k > 0 ? 2 : 0;                  // 2 px de surface entre segments
        const yb = y0 - ecart;
        const h = Math.max(1, y0 - y1 - ecart);
        const r = k === segments.length - 1 ? Math.min(4, h, barre / 2) : 0; // haut arrondi
        const yt = yb - h;
        const d = `M${x},${yb} V${yt + r} Q${x},${yt} ${x + r},${yt} H${x + barre - r} Q${x + barre},${yt} ${x + barre},${yt + r} V${yb} Z`;
        const seg = svg("path", { d });
        seg.style.fill = couleurCat(c);
        racine.append(seg);
        base += v;
      });
      if (i % 2 === (NB - 1) % 2) {
        racine.append(svg("text", { class: "axe", x: G + i * pasX + pasX / 2, y: H - 6, "text-anchor": "middle" }, fmtJourCourt.format(j.date)));
      }
      // Zone de survol plus large que la barre.
      const cible = svg("rect", { class: "cible", x: G + i * pasX, y: Ht, width: pasX, height: haut, rx: 4 });
      cible.addEventListener("mousemove", (ev) => infobulle(ev, j, presentes));
      cible.addEventListener("mouseleave", cacherInfobulle);
      racine.append(cible);
    });
    $("graphe-volume").replaceChildren(racine);

    // Vue tableau des mêmes données (accessibilité).
    $("table-volume").replaceChildren(
      el("thead", null, el("tr", null, el("th", null, "Jour"), ...presentes.map(([, n]) => el("th", null, n)), el("th", null, "Total"))),
      el("tbody", null, ...jours.slice().reverse().map((j) => el("tr", null,
        el("td", null, fmtJourCourt.format(j.date)), ...presentes.map(([c]) => el("td", null, String(j.parCat[c]))),
        el("td", null, String(j.total))))));
  }
  function infobulle(ev, j, presentes) {
    const b = $("infobulle");
    b.replaceChildren(
      el("div", { class: "infobulle-titre" }, fmtJourLong.format(j.date)),
      ...presentes.map(([c, nom]) => {
        const p = el("span", { class: "puce" }); p.style.background = couleurCat(c);
        return el("div", { class: "infobulle-ligne" }, p, nom, el("span", { class: "val" }, String(j.parCat[c])));
      }),
      el("div", { class: "infobulle-ligne" }, el("span", null, "Total"), el("span", { class: "val" }, String(j.total))));
    b.hidden = false;
    const w = b.offsetWidth, h = b.offsetHeight;
    let x = ev.clientX + 14, yy = ev.clientY - h - 10;
    if (x + w > window.innerWidth - 8) x = ev.clientX - w - 14;
    if (yy < 8) yy = ev.clientY + 14;
    b.style.left = x + "px"; b.style.top = yy + "px";
  }
  function cacherInfobulle() { $("infobulle").hidden = true; }

  // ---------- barres par source ----------
  function afficherSources() {
    const compte = {};
    for (const it of etat.items) if (it._t >= depuis(7)) compte[it.source] = (compte[it.source] || 0) + 1;
    const lignes = Object.entries(compte).sort((a, b) => b[1] - a[1]).slice(0, 10);
    const max = Math.max(1, ...lignes.map(([, v]) => v));
    if (!lignes.length) { $("barres-sources").replaceChildren(el("p", { class: "vide" }, "Aucune news sur 7 jours.")); return; }
    $("barres-sources").replaceChildren(...lignes.map(([src, v]) => {
      const rempli = el("div", { class: "barre-h-rempli" });
      rempli.style.width = (v / max * 100) + "%";
      return el("div", { class: "barre-h", title: nomSource(src) + " : " + v },
        el("span", { class: "barre-h-nom" }, nomSource(src)),
        el("div", { class: "barre-h-piste" }, rempli),
        el("span", { class: "barre-h-val" }, String(v)));
    }));
  }

  // ---------- listes courtes ----------
  function ligneCourte(it) {
    return el("li", null, scoreChip(it.score),
      el("div", null, lienExterne(it.url, it.titre, "titre"),
        el("div", { class: "meta" }, nomSource(it.source) + " · " + date(it.date_publication))));
  }
  function afficherBandeaux() {
    let top = etat.items.filter((i) => i._t >= depuis(3));
    if (top.length < 3) top = etat.items.filter((i) => i._t >= depuis(7));
    top = top.slice().sort((a, b) => b.score - a.score).slice(0, 6);
    $("top").replaceChildren(...(top.length ? top.map(ligneCourte) : [el("li", { class: "vide" }, "Rien de récent.")]));
    const regl = etat.items.filter((i) => i.categorie === "reglementaire" && i._t >= depuis(30))
      .sort((a, b) => b._t - a._t).slice(0, 6);
    $("surveiller").replaceChildren(...(regl.length ? regl.map(ligneCourte)
      : [el("li", { class: "vide" }, "Aucun changement réglementaire détecté sur 30 jours.")]));
  }

  // ---------- fil de veille (tableau) ----------
  function filtrer() {
    const q = sansAccents($("q").value.trim());
    const termes = q ? q.split(/\s+/) : [];
    const src = $("f-source").value, four = $("f-fournisseur").value, cat = $("f-categorie").value;
    const periode = $("f-periode").value;
    const min = periode ? depuis(Number(periode)) : 0;
    const nonLus = $("f-nonlus").checked;
    const res = etat.items.filter((it) =>
      (!src || it.source === src) && (!four || it.fournisseur === four) && (!cat || it.categorie === cat) &&
      (!min || it._t >= min) && (!nonLus || !etat.lus.has(it.id)) && termes.every((t) => it._texte.includes(t)));
    res.sort($("tri").value === "date" ? (a, b) => b._t - a._t : (a, b) => b.score - a.score || b._t - a._t);
    return res;
  }
  function lignes(it) {
    const lu = etat.lus.has(it.id);
    const ouvert = etat.ouverts.has(it.id);
    const caseLu = el("input", { type: "checkbox", class: "case-lu", "aria-label": "Marquer comme lu" });
    caseLu.checked = lu;
    const titre = lienExterne(it.url, it.titre);
    const tr = el("tr", { class: "ligne" + (lu ? " lu" : "") + (ouvert ? " ouvert" : ""), "aria-expanded": String(ouvert) },
      el("td", { class: "col-score" }, scoreChip(it.score)),
      el("td", { class: "col-date" }, date(it.date_publication)),
      el("td", { class: "titre-cell" }, el("span", { class: "chevron", "aria-hidden": "true" }, "▸"), titre,
        it.kev ? el("span", { class: "etiq kev" }, "KEV") : null,
        it.cvss !== null && it.cvss !== undefined ? el("span", { class: "etiq" }, "CVSS " + it.cvss) : null,
        it.fournisseur ? el("span", { class: "etiq" }, it.fournisseur) : null),
      el("td", { class: "col-source" }, nomSource(it.source)),
      el("td", { class: "col-cat" }, categorie(it.categorie)),
      el("td", { class: "col-lu" }, caseLu));
    tr.addEventListener("click", (ev) => {
      if (ev.target.closest("a, input")) return;
      if (etat.ouverts.has(it.id)) etat.ouverts.delete(it.id); else etat.ouverts.add(it.id);
      afficherListe(false);
    });
    caseLu.addEventListener("change", () => {
      if (caseLu.checked) etat.lus.add(it.id); else etat.lus.delete(it.id);
      sauverLus();
      afficherListe(false);
    });
    if (!ouvert) return [tr];
    const detail = el("tr", { class: "detail" }, el("td", { colspan: "6" },
      it.resume_source ? el("p", { class: "detail-extrait" }, it.resume_source) : null,
      el("p", { class: "detail-titre" }, "Pourquoi ce score ?"),
      el("ul", { class: "detail-regles" }, ...(it.regles || []).map((r) => el("li", null, r)))));
    return [tr, detail];
  }
  function afficherListe(reinitialiser) {
    if (reinitialiser) etat.limite = PAGE;
    const res = filtrer();
    const visibles = res.slice(0, etat.limite);
    $("liste").replaceChildren(...visibles.flatMap(lignes));
    $("compteur").textContent = res.length + " news" + (res.length > visibles.length ? " · " + visibles.length + " affichées" : "")
      + " · cliquer une ligne pour l'extrait et le détail du score";
    $("plus").hidden = res.length <= visibles.length;
  }
  function remplirSelect(id, valeurs, libelle) {
    const s = $(id);
    for (const v of valeurs) s.append(el("option", { value: v }, libelle ? libelle(v) : v));
  }

  // ---------- santé ----------
  function statut(s) {
    if (s.statut === "ok") return el("span", { class: "statut ok" }, "✓ OK");
    const libelle = { interdit: "Interdit (robots.txt)", instable: "Page instable" }[s.statut] || "Erreur";
    return el("span", { class: "statut " + (s.alerte ? "ko" : "isole") }, (s.alerte ? "✕ " : "! ") + libelle
      + (s.alerte ? "" : " (isolée)"));
  }
  function afficherSante() {
    const sante = etat.sante;
    const enAlerte = sante.filter((s) => s.alerte);
    const isoles = sante.filter((s) => s.statut !== "ok" && !s.alerte);
    const succes = sante.map((s) => s.dernier_succes).filter(Boolean).sort().pop();
    $("kpis-sante").replaceChildren(
      kpi("Sources OK", sante.filter((s) => s.statut === "ok").length + " / " + sante.length, null),
      kpi("En alerte", String(enAlerte.length), "échec 2 jours de suite, interdite ou muette"),
      kpi("Échecs isolés", String(isoles.length), "un seul jour : sans alerte"),
      kpi("Dernière collecte", succes ? date(succes, true) : "—", null, true),
      kpi("News en base", String(etat.items.length), null));
    $("sante").replaceChildren(...sante.map((s) => el("tr", { class: s.alerte ? "en-alerte" : null },
      el("td", null, lienExterne(s.url, s.nom)),
      el("td", null, statut(s), s.muette ? el("div", { class: "discret" }, "Rien depuis " + s.alerte_silence_jours + " j") : null),
      el("td", null, s.dernier_succes ? date(s.dernier_succes, true) : "jamais"),
      el("td", null, s.derniere_publication ? date(s.derniere_publication) : "—"),
      el("td", null, String(s.items_total ?? 0)),
      el("td", { class: "discret" }, s.erreur || ""))));
    if (enAlerte.length) {
      $("badge-sante").textContent = String(enAlerte.length);
      $("badge-sante").hidden = false;
      $("alerte-texte").textContent = "⚠ " + enAlerte.length + " source(s) en alerte : " + enAlerte.map((s) => s.nom).join(", ") + ".";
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
      etat.sante = Array.isArray(sante) ? sante : [];
      $("genere").textContent = "Mis à jour le " + date(meta.genere_le, true);
      etat.items = items.map((it) => Object.assign(it, {
        _t: new Date(it.date_publication).getTime() || 0,
        _texte: sansAccents([it.titre, it.resume_source, it.fournisseur, (it.cves || []).join(" ")].join(" ")),
      }));
      remplirSelect("f-source", Object.keys(etat.sources), nomSource);
      remplirSelect("f-fournisseur", [...new Set(etat.items.map((i) => i.fournisseur).filter(Boolean))].sort());
      remplirSelect("f-categorie", CATEGORIES.map(([c]) => c), (c) => NOM_CAT[c]);
      afficherKpis();
      afficherVolume();
      afficherSources();
      afficherBandeaux();
      afficherListe(true);
      afficherSante();
    } catch (e) {
      $("erreur").textContent = "Impossible de charger les données : " + e.message;
      $("erreur").hidden = false;
    }
    let minuterie;
    $("q").addEventListener("input", () => { clearTimeout(minuterie); minuterie = setTimeout(() => afficherListe(true), 150); });
    $("filtres").addEventListener("change", () => afficherListe(true));
    $("filtres").addEventListener("submit", (e) => e.preventDefault());
    $("plus").addEventListener("click", () => { etat.limite += PAGE; afficherListe(false); });
    window.addEventListener("scroll", cacherInfobulle, { passive: true });
  }

  init();
})();
