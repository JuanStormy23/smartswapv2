(() => {
  const root = document.documentElement;
  const form = document.getElementById("swap-form");
  const qInput = document.getElementById("search-q");
  const codeInput = document.getElementById("search-code");
  const countryInput = document.getElementById("search-country");
  const clearBtn = document.getElementById("clear-btn");
  const submitBtn = document.getElementById("submit-btn");
  const loadingBox = document.getElementById("loading-box");
  const loadingCountry = document.getElementById("loading-country");
  const themeBtn = document.getElementById("theme-toggle");
  const shareBtn = document.getElementById("share-btn");
  const snackbar = document.getElementById("snackbar");
  const badge = document.getElementById("filters-badge");
  const swatches = document.querySelectorAll(".swatch[data-palette]");

  const VALID_PALETTES = new Set(["sage", "berry", "citrus", "ocean"]);
  let snackTimer = null;

  const showSnackbar = (text) => {
    if (!snackbar) return;
    snackbar.textContent = text;
    snackbar.hidden = false;
    if (snackTimer) clearTimeout(snackTimer);
    snackTimer = setTimeout(() => {
      snackbar.hidden = true;
    }, 2600);
  };

  // 1. Material 3 Ink Ripple on interactive surfaces
  document.addEventListener("pointerdown", (e) => {
    const target = e.target.closest(".ripple-target");
    if (!target || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const rect = target.getBoundingClientRect();
    const size = Math.max(rect.width, rect.height);
    const ripple = document.createElement("span");
    ripple.className = "m3-ripple";
    ripple.style.width = `${size}px`;
    ripple.style.height = `${size}px`;
    ripple.style.left = `${e.clientX - rect.left - size / 2}px`;
    ripple.style.top = `${e.clientY - rect.top - size / 2}px`;
    target.appendChild(ripple);
    ripple.addEventListener("animationend", () => ripple.remove(), { once: true });
    setTimeout(() => ripple.remove(), 650);
  });

  // 2. Material You Dynamic Palette + Light/Dark Mode
  const applyPalette = (palette) => {
    const chosen = VALID_PALETTES.has(palette) ? palette : "sage";
    if (chosen === "sage") {
      delete root.dataset.palette;
    } else {
      root.dataset.palette = chosen;
    }
    swatches.forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.palette === chosen);
    });
  };

  const savedPalette = localStorage.getItem("smartswap-palette");
  if (savedPalette) applyPalette(savedPalette);

  swatches.forEach((btn) => {
    btn.addEventListener("click", () => {
      const palette = btn.dataset.palette || "sage";
      applyPalette(palette);
      localStorage.setItem("smartswap-palette", palette);
    });
  });

  const savedTheme = localStorage.getItem("smartswap-theme");
  if (savedTheme === "dark" || savedTheme === "light") {
    root.dataset.theme = savedTheme;
  }
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const prefersLight = window.matchMedia("(prefers-color-scheme: light)").matches;
      const current = root.dataset.theme || (prefersLight ? "light" : "dark");
      const next = current === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      localStorage.setItem("smartswap-theme", next);
      themeBtn.classList.toggle("is-rotated");
    });
  }

  // 3. Searchable Country Verifier Dialog
  const countryTrigger = document.getElementById("country-trigger");
  const countryModal = document.getElementById("country-modal");
  const countryClose = document.getElementById("country-close");
  const countrySearch = document.getElementById("country-search");
  const countryEmpty = document.getElementById("country-empty");
  const countryOptions = document.querySelectorAll(".m3-country-option");
  const countryFlag = document.getElementById("country-flag");
  const countryLabel = document.getElementById("country-label");
  const countryModeTag = document.getElementById("country-mode-tag");

  const plain = (s) =>
    (s || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();

  const syncSuggestionLinks = (slug) => {
    document.querySelectorAll(".example-pill[data-sample]").forEach((a) => {
      const sample = a.dataset.sample || "";
      a.href = `/?q=${encodeURIComponent(sample)}&country=${encodeURIComponent(slug)}`;
    });
  };

  const openCountryDialog = () => {
    if (!countryModal) return;
    countryModal.hidden = false;
    if (countrySearch) {
      countrySearch.value = "";
      countryOptions.forEach((opt) => (opt.hidden = false));
      if (countryEmpty) countryEmpty.hidden = true;
      setTimeout(() => countrySearch.focus(), 40);
    }
  };

  const closeCountryDialog = () => {
    if (countryModal) countryModal.hidden = true;
    if (countryTrigger) countryTrigger.focus();
  };

  if (countryTrigger) {
    countryTrigger.addEventListener("click", openCountryDialog);
  }
  if (countryClose) {
    countryClose.addEventListener("click", closeCountryDialog);
  }
  if (countryModal) {
    countryModal.addEventListener("click", (e) => {
      if (e.target === countryModal) closeCountryDialog();
    });
  }

  if (countrySearch) {
    countrySearch.addEventListener("input", () => {
      const term = plain(countrySearch.value);
      let visible = 0;
      countryOptions.forEach((opt) => {
        const hay = plain(opt.dataset.search || opt.dataset.name || "");
        const match = !term || hay.includes(term);
        opt.hidden = !match;
        if (match) visible += 1;
      });
      if (countryEmpty) countryEmpty.hidden = visible > 0;
    });
  }

  countryOptions.forEach((opt) => {
    opt.addEventListener("click", () => {
      const slug = opt.dataset.slug || "colombia";
      const name = opt.dataset.name || "Colombia";
      const flag = opt.dataset.flag || "🇨🇴";

      if (countryInput) countryInput.value = slug;
      if (countryFlag) countryFlag.textContent = flag;
      if (countryLabel) countryLabel.textContent = name;
      if (loadingCountry) loadingCountry.textContent = name;
      if (countryModeTag) countryModeTag.textContent = slug === "all" ? "Global" : "Solo este país";

      countryOptions.forEach((btn) => {
        const selected = btn === opt;
        btn.classList.toggle("is-selected", selected);
        btn.setAttribute("aria-selected", selected ? "true" : "false");
        const chk = btn.querySelector(".country-opt-check");
        if (chk) chk.textContent = selected ? "✓" : "";
      });

      syncSuggestionLinks(slug);
      closeCountryDialog();

      const hasQuery = ((qInput ? qInput.value : "").trim().length >= 2) || ((codeInput ? codeInput.value : "").trim().length >= 8);
      if (hasQuery && form) {
        setLoading(true);
        form.submit();
      } else {
        showSnackbar(slug === "all" ? "Búsqueda global activada" : `País seleccionado: ${name}`);
      }
    });
  });

  // 4. Search input state + clear button + reset hidden barcode on edit
  const syncClear = () => {
    if (clearBtn && qInput) {
      clearBtn.hidden = qInput.value.trim().length === 0;
    }
  };
  if (qInput) {
    syncClear();
    qInput.addEventListener("input", () => {
      if (codeInput) codeInput.value = "";
      syncClear();
    });
  }
  if (clearBtn && qInput) {
    clearBtn.addEventListener("click", () => {
      qInput.value = "";
      if (codeInput) codeInput.value = "";
      syncClear();
      qInput.focus();
    });
  }

  // 5. Loading feedback (M3 wavy indicator) on submit & quick links
  const setLoading = (active) => {
    if (loadingBox) loadingBox.hidden = !active;
    if (submitBtn) {
      submitBtn.disabled = active;
      const label = submitBtn.querySelector("span");
      if (label) label.textContent = active ? "Buscando…" : "Buscar";
    }
  };

  window.addEventListener("pageshow", () => setLoading(false));

  if (form) {
    form.addEventListener("submit", (e) => {
      const qVal = (qInput ? qInput.value : "").trim();
      const cVal = (codeInput ? codeInput.value : "").trim();
      if (qVal.length < 2 && cVal.length < 8) {
        e.preventDefault();
        if (qInput) {
          qInput.setCustomValidity("Ingresa al menos 2 caracteres o un código de barras.");
          qInput.reportValidity();
          setTimeout(() => qInput.setCustomValidity(""), 2000);
        }
        return;
      }
      setLoading(true);
    });
  }

  document.querySelectorAll(".example-pill, .match-pill").forEach((link) => {
    link.addEventListener("click", () => setLoading(true));
  });

  // 6. Filter count badge
  const updateBadge = () => {
    if (!form || !badge) return;
    const checks = form.querySelectorAll('input[name="avoid"]:checked').length;
    const diet = form.querySelector('select[name="diet"]')?.value ? 1 : 0;
    const serving = form.querySelector('input[name="serving"]')?.value.trim() ? 1 : 0;
    const total = checks + diet + serving;
    badge.textContent = total > 0 ? `${total} activo${total === 1 ? "" : "s"}` : "Opcional";
  };
  if (form) {
    form.addEventListener("change", updateBadge);
  }

  // 7. Share result with M3 Snackbar feedback
  if (shareBtn) {
    shareBtn.addEventListener("click", async () => {
      const url = window.location.href;
      const title = document.title || "SmartSwap";
      if (navigator.share) {
        try {
          await navigator.share({ title, url });
          return;
        } catch {
          // Fallback to clipboard
        }
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        try {
          await navigator.clipboard.writeText(url);
          showSnackbar("Enlace copiado al portapapeles");
        } catch {
          showSnackbar("No se pudo copiar el enlace");
        }
      }
    });
  }

  // 8. Camera barcode scanner (shown only when browser supports BarcodeDetector + camera)
  const scanBtn = document.getElementById("scan-btn");
  const modal = document.getElementById("scanner-modal");
  const closeBtn = document.getElementById("scanner-close");
  const video = document.getElementById("scanner-video");
  const statusEl = document.getElementById("scanner-status");
  let stream = null;
  let rafId = null;

  const stopScanner = () => {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
    if (video) video.srcObject = null;
    if (modal) modal.hidden = true;
    if (scanBtn) scanBtn.focus();
  };

  if (scanBtn && "BarcodeDetector" in window && navigator.mediaDevices?.getUserMedia) {
    scanBtn.hidden = false;
    scanBtn.addEventListener("click", async () => {
      if (!modal || !video) return;
      modal.hidden = false;
      if (closeBtn) closeBtn.focus();
      if (statusEl) statusEl.textContent = "Iniciando cámara…";
      try {
        const detector = new window.BarcodeDetector({
          formats: ["ean_13", "ean_8", "upc_a", "upc_e"]
        });
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" } },
          audio: false
        });
        video.srcObject = stream;
        await video.play();
        if (statusEl) statusEl.textContent = "Apunta la cámara al código de barras del producto.";

        const tick = async () => {
          if (!stream || modal.hidden) return;
          try {
            const codes = await detector.detect(video);
            if (codes && codes.length > 0 && codes[0].rawValue) {
              const barcode = codes[0].rawValue.trim();
              stopScanner();
              if (qInput) qInput.value = barcode;
              if (codeInput) codeInput.value = barcode;
              syncClear();
              setLoading(true);
              if (form) form.submit();
              return;
            }
          } catch {
            // Keep scanning
          }
          rafId = requestAnimationFrame(tick);
        };
        rafId = requestAnimationFrame(tick);
      } catch {
        if (statusEl) statusEl.textContent = "No se pudo acceder a la cámara. Escribe el código manualmente.";
      }
    });
  }

  if (closeBtn) closeBtn.addEventListener("click", stopScanner);
  if (modal) {
    modal.addEventListener("click", (e) => {
      if (e.target === modal) stopScanner();
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (modal && !modal.hidden) stopScanner();
      if (countryModal && !countryModal.hidden) closeCountryDialog();
      return;
    }
    if (e.key !== "Tab") return;
    const open = [countryModal, modal].find((m) => m && !m.hidden);
    if (!open) return;
    const focusable = [...open.querySelectorAll("button:not([disabled]), [href], input:not([disabled])")]
      .filter((el) => el.offsetParent !== null);
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  });

  // 9. PWA Service Worker
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  }
})();
