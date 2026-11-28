(function () {
  const letters = ["A", "B", "C", "D"];
  const ALL_MODALS = ["aiConfigModal", "pasteWizardModal", "lessonModal", "contentModal", "editQuestionModal", "deckModal", "sheetPreviewModal", "confirmModal"];
  const TEACHER_LOCKED_SELECTS = ["aiSubject", "tFilterSubject", "exSubject", "nqSubject", "bankFilterSubject", "ncSubject", "eqSubject"];
  const TEACHER_GRADE_SELECTS = ["aiGrade", "tFilterGrade", "exGrade", "nqGrade", "bankFilterGrade", "clGrade", "ncGrade", "eqGrade", "pwGrade"];

  const SUBJECT_THEMES = {
    ALL: { key: "all", label: "Multidisciplinar", logo: "ED", hues: ["99,102,241", "14,165,233", "16,185,129"], glyphs: ["★", "◆", "●", "▲", "✦"], wireframe: "constellation" },
    "Matemática": { key: "math", label: "Matemática (3D Geométrico)", logo: "π", hues: ["59,130,246", "6,182,212", "99,102,241"], glyphs: ["π", "∑", "÷", "×", "%", "½", "√", "Δ", "∞", "="], wireframe: "cube" },
    "Língua Portuguesa": { key: "port", label: "Língua Portuguesa (3D Literário)", logo: "Aa", hues: ["168,85,247", "236,72,153", "192,132,252"], glyphs: ["A", "Ã", "§", "«»", "?!", "¶", "É", "—", "Ç"], wireframe: "pages" },
    "Ciências": { key: "sci", label: "Ciências (3D Atômico & Bio)", logo: "H₂O", hues: ["16,185,129", "6,182,212", "52,211,153"], glyphs: ["H₂O", "O₂", "⚛", "°C", "CO₂", "☀", "pH", "DNA"], wireframe: "atom" },
    "História": { key: "hist", label: "História (3D Clássico & Memória)", logo: "XXI", hues: ["245,158,11", "234,88,12", "251,191,36"], glyphs: ["I", "V", "X", "XV", "XXI", "⚖", "★", "◈"], wireframe: "rings" },
    "Geografia": { key: "geo", label: "Geografia (3D Globo & Mapas)", logo: "N/S", hues: ["14,165,233", "20,184,166", "56,189,248"], glyphs: ["N", "S", "L", "O", "29°S", "50°W", "⊕", "◈"], wireframe: "globe" },
  };

  let portalMode = "gate"; // "gate" | "teacher" | "student"
  let authToken = "";
  let activeTeacher = null;
  let activeStudentId = 1;
  let activeSchoolName = "Minha escola";
  let activeThemeCfg = SUBJECT_THEMES.ALL;
  let activeContentScene = null;
  let availableScenesCache = [];
  let aiLatestResult = null;
  let aiConfigCache = null;
  let pendingContentScene3d = null;

  let classroomsCache = [];
  let studentsCache = [];
  let teachersCache = [];
  let contentsCache = [];
  let examsCache = [];
  let allQuestionsCache = [];
  let latestAnalytics = null;

  // Estado Corretor Ultra-Rápido
  let graderSubmissionState = null;
  let graderSelectedStudentId = null;
  let graderAnswers = {};
  let graderObjQuestions = [];

  // Outros estados
  let currentQuizQuestions = [];
  let quizStartMs = 0;
  let quizTimerHandle = null;
  let currentPreviewExam = null;
  let previewAsKey = false;
  let previewBubbleSheet = true;
  let examBuildMode = "auto";
  let activeLesson = null;
  let pendingConfirm = null;
  let previewedGenerated = [];
  let currentSheetHtml = "";
  let deckQueue = [], deckTotal = 0, deckMastered = 0, deckFlipped = false;
  let fcRowCounter = 0;

  function esc(s) {
    return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function formatDuration(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  }

  function showToast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => el.classList.remove("show"), 2800);
  }

  async function api(path, opts = {}) {
    const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
    const res = await fetch(path, { ...opts, headers, credentials: "same-origin" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Erro na requisição");
    return data;
  }

  function getLockedSubject() {
    return (activeTeacher && activeTeacher.subject && activeTeacher.subject !== "ALL") ? activeTeacher.subject : null;
  }

  function getAllowedGrades() {
    if (!activeTeacher || activeTeacher.role === "COORD") return null;
    const gs = activeTeacher.assigned_grades || ["ALL"];
    if (gs.includes("ALL")) return null;
    return gs;
  }

  function formatGradesLabel(grades) {
    if (!grades || !grades.length || grades.includes("ALL")) return "Todos os Anos";
    return grades.join(", ");
  }

  function applyGradeLocks() {
    const allowed = getAllowedGrades();
    TEACHER_GRADE_SELECTS.forEach((id) => {
      const sel = document.getElementById(id);
      if (!sel) return;
      Array.from(sel.options).forEach((opt) => {
        if (!allowed) {
          opt.hidden = false;
          opt.disabled = false;
        } else {
          const ok = allowed.includes(opt.value) || (allowed.length > 1 && opt.value === "ALL");
          opt.hidden = !ok;
          opt.disabled = !ok;
        }
      });
      if (allowed && allowed.length === 1) {
        sel.value = allowed[0];
        sel.disabled = true;
      } else if (allowed && allowed.length > 1) {
        sel.disabled = false;
        if (!allowed.includes(sel.value) && sel.value !== "ALL") sel.value = allowed[0];
      } else {
        sel.disabled = false;
      }
    });
  }

  function getActiveStudent() {
    return studentsCache.find((s) => s.id === activeStudentId) || studentsCache[0] || { id: 1, display_name: "Estudante", classroom_name: "5º Ano" };
  }

  const DYNAMIC_CSS_VARS = ["--primary", "--primary-2", "--primary-soft", "--header-grad", "--orb-1", "--orb-2", "--orb-3", "--floor-rgb", "--body-dark-bg", "--body-light-bg"];

  function applyContent3DScene(sceneObj, showBanner = true) {
    if (!sceneObj || !sceneObj.preset) {
      clearContent3DScene();
      return;
    }
    activeContentScene = sceneObj;
    const st = document.body.style;
    if (sceneObj.primary) st.setProperty("--primary", sceneObj.primary);
    if (sceneObj.primary_2) st.setProperty("--primary-2", sceneObj.primary_2);
    if (sceneObj.floor_rgb) {
      st.setProperty("--floor-rgb", sceneObj.floor_rgb);
      st.setProperty("--primary-soft", `rgba(${sceneObj.floor_rgb}, 0.17)`);
    }
    if (sceneObj.header_grad) st.setProperty("--header-grad", sceneObj.header_grad);
    if (sceneObj.dark_bg) st.setProperty("--body-dark-bg", sceneObj.dark_bg);
    if (sceneObj.light_bg) st.setProperty("--body-light-bg", sceneObj.light_bg);
    if (sceneObj.orb_1) st.setProperty("--orb-1", sceneObj.orb_1);
    if (sceneObj.orb_2) st.setProperty("--orb-2", sceneObj.orb_2);
    if (sceneObj.orb_3) st.setProperty("--orb-3", sceneObj.orb_3);

    document.body.dataset.contentScene = sceneObj.preset;
    document.getElementById("brandLogo").textContent = sceneObj.logo || activeThemeCfg.logo;

    const banner = document.getElementById("activeSceneBanner");
    if (banner && showBanner) {
      banner.style.display = "flex";
      document.getElementById("activeSceneTitle").textContent = sceneObj.title || sceneObj.preset;
      document.getElementById("activeSceneSub").textContent = sceneObj.subtitle || "";
      const picker = document.getElementById("sceneQuickPicker");
      if (picker && Array.from(picker.options).some((o) => o.value === sceneObj.preset)) {
        picker.value = sceneObj.preset;
      }
    }
    const tBadge = document.getElementById("tEnvBadge");
    const sBadge = document.getElementById("sEnvBadge");
    if (tBadge) tBadge.textContent = `Cena 3D: ${sceneObj.title}`;
    if (sBadge) sBadge.textContent = `Cena 3D: ${sceneObj.title}`;
  }

  function clearContent3DScene() {
    activeContentScene = null;
    DYNAMIC_CSS_VARS.forEach((v) => document.body.style.removeProperty(v));
    delete document.body.dataset.contentScene;
    const banner = document.getElementById("activeSceneBanner");
    if (banner) banner.style.display = "none";
    document.getElementById("brandLogo").textContent = activeThemeCfg.logo;
    const tBadge = document.getElementById("tEnvBadge");
    const sBadge = document.getElementById("sEnvBadge");
    if (tBadge) tBadge.textContent = `Ambiente 3D: ${activeThemeCfg.label}`;
    if (sBadge) sBadge.textContent = `Ambiente 3D: ${activeThemeCfg.label}`;
  }

  function setSubjectTheme(subjectName, keepContentScene = false) {
    const effective = (portalMode === "teacher" && getLockedSubject()) || (SUBJECT_THEMES[subjectName] ? subjectName : "ALL");
    activeThemeCfg = SUBJECT_THEMES[effective] || SUBJECT_THEMES.ALL;
    document.body.dataset.subjectTheme = activeThemeCfg.key;
    if (!keepContentScene) clearContent3DScene();
  }

  // ====== MOTOR 3D TILT ======
  function attach3DTilt(el) {
    if (!el || el.dataset.tiltReady) return;
    el.dataset.tiltReady = "1";
    const maxDeg = el.classList.contains("lesson-card") || el.classList.contains("gate-card") ? 6 : 5;
    el.addEventListener("mousemove", (e) => {
      const r = el.getBoundingClientRect();
      const px = (e.clientX - r.left) / Math.max(1, r.width);
      const py = (e.clientY - r.top) / Math.max(1, r.height);
      el.style.setProperty("--rx", `${((0.5 - py) * maxDeg * 2).toFixed(2)}deg`);
      el.style.setProperty("--ry", `${((px - 0.5) * maxDeg * 2).toFixed(2)}deg`);
      el.style.setProperty("--ty", "-4px");
      el.style.setProperty("--gx", `${(px * 100).toFixed(1)}%`);
      el.style.setProperty("--gy", `${(py * 100).toFixed(1)}%`);
    });
    el.addEventListener("mouseleave", () => {
      el.style.setProperty("--rx", "0deg"); el.style.setProperty("--ry", "0deg"); el.style.setProperty("--ty", "0px");
    });
  }

  // ====== CANVAS 3D TEMÁTICO ======
  function init3DCanvas() {
    const canvas = document.getElementById("bg3dCanvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let width = 0, height = 0, mouseX = 0, mouseY = 0, angle = 0;

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth; height = window.innerHeight;
      canvas.width = Math.floor(width * dpr); canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    resize();
    window.addEventListener("resize", resize);
    window.addEventListener("mousemove", (e) => { mouseX = (e.clientX / Math.max(1, width) - 0.5) * 2; mouseY = (e.clientY / Math.max(1, height) - 0.5) * 2; }, { passive: true });

    const nodes = Array.from({ length: 42 }, (_, i) => ({
      x: (Math.random() - 0.5) * 1120, y: (Math.random() - 0.5) * 740, z: Math.random() * 520 + 90,
      vx: (Math.random() - 0.5) * 0.3, vy: (Math.random() - 0.5) * 0.24, vz: (Math.random() - 0.5) * 0.36,
      phase: Math.random() * Math.PI * 2, speed: 0.45 + Math.random() * 1.1, idx: i,
    }));

    function drawPaleolithicScene(cx, cy, isDark) {
      const flick = 0.88 + Math.sin(angle * 7.5) * 0.12 + Math.sin(angle * 13.2) * 0.06;
      // 1. Luz de fogueira pulsante na base da caverna
      const fireGrad = ctx.createRadialGradient(cx, height * 0.94, 18, cx, height * 0.84, Math.max(width * 0.44, 340));
      fireGrad.addColorStop(0, `rgba(251, 146, 60, ${(isDark ? 0.34 : 0.22) * flick})`);
      fireGrad.addColorStop(0.42, `rgba(220, 38, 38, ${(isDark ? 0.16 : 0.1) * flick})`);
      fireGrad.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = fireGrad;
      ctx.fillRect(0, 0, width, height);

      // 2. Silhueta de arco/estalactites da caverna no topo (com paralaxe 3D)
      ctx.save();
      ctx.fillStyle = isDark ? "rgba(18, 8, 4, 0.46)" : "rgba(120, 53, 15, 0.08)";
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(width, 0);
      ctx.lineTo(width, 95 + mouseY * 10);
      for (let sx = width; sx >= 0; sx -= width / 12) {
        const stal = 24 + Math.abs(Math.sin(sx * 0.015 + 1.2)) * 56;
        ctx.lineTo(sx + mouseX * 14, stal + mouseY * 8);
      }
      ctx.closePath();
      ctx.fill();
      ctx.restore();

      // 3. Arte rupestre luminosa nas paredes da caverna (cervo estilizado + sol espiral + lança)
      ctx.save();
      ctx.strokeStyle = `rgba(251, 191, 36, ${(isDark ? 0.26 : 0.22) * flick})`;
      ctx.lineWidth = 2.2;
      ctx.lineCap = "round";
      // Sol espiral rupestre à esquerda
      const lx = width * 0.14 - mouseX * 18, ly = height * 0.36 - mouseY * 12;
      ctx.beginPath();
      for (let t = 0; t < Math.PI * 5; t += 0.22) {
        const r = t * 2.4;
        const px = lx + Math.cos(t + angle * 0.25) * r, py = ly + Math.sin(t + angle * 0.25) * r;
        if (t === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.stroke();
      // Silhueta rupestre estilizada de bisão/cervo à direita
      const rx = width * 0.85 - mouseX * 18, ry = height * 0.38 - mouseY * 12;
      ctx.beginPath();
      ctx.moveTo(rx - 44, ry + 12); ctx.quadraticCurveTo(rx - 18, ry - 26, rx + 26, ry - 8);
      ctx.lineTo(rx + 46, ry - 22); ctx.moveTo(rx + 26, ry - 8); ctx.lineTo(rx + 36, ry + 26);
      ctx.moveTo(rx - 28, ry + 6); ctx.lineTo(rx - 36, ry + 34);
      ctx.moveTo(rx - 12, ry + 8); ctx.lineTo(rx - 10, ry + 34);
      ctx.moveTo(rx + 14, ry + 4); ctx.lineTo(rx + 16, ry + 32);
      ctx.stroke();
      ctx.restore();

      // 4. Ponta de Pedra Lascada (Sílex) 3D girando no centro em perspectiva
      ctx.save();
      ctx.translate(cx, cy);
      const verts = [
        [0, -155, 0],   // ponta superior da lança
        [-64, 10, 0],   // lateral esquerda
        [0, 15, 42],    // face frontal lascada
        [64, 10, 0],    // lateral direita
        [0, 15, -42],   // face traseira lascada
        [0, 115, 0],    // base da pedra lascada
      ];
      const ca = Math.cos(angle * 0.9), sa = Math.sin(angle * 0.9);
      const cb = Math.cos(0.32 + Math.sin(angle * 0.5) * 0.18), sb = Math.sin(0.32 + Math.sin(angle * 0.5) * 0.18);
      const pts = verts.map(([x, y, z]) => {
        const x1 = x * ca - z * sa, z1 = x * sa + z * ca;
        const y2 = y * cb - z1 * sb, z2 = y * sb + z1 * cb;
        const sc = 560 / (660 + z2);
        return [x1 * sc, y2 * sc];
      });
      const faces = [[0,1,2],[0,2,3],[0,3,4],[0,4,1],[5,1,2],[5,2,3],[5,3,4],[5,4,1]];
      faces.forEach(([a, b, c], fi) => {
        ctx.fillStyle = `rgba(234, 88, 12, ${(isDark ? 0.06 : 0.05) + (fi % 2) * 0.03})`;
        ctx.strokeStyle = `rgba(251, 146, 60, ${(isDark ? 0.34 : 0.24) * flick})`;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(pts[a][0], pts[a][1]); ctx.lineTo(pts[b][0], pts[b][1]); ctx.lineTo(pts[c][0], pts[c][1]);
        ctx.closePath(); ctx.fill(); ctx.stroke();
      });
      ctx.restore();
    }

    function drawCenterArtifact(cx, cy, isDark) {
      const preset = activeContentScene ? activeContentScene.preset : activeThemeCfg.wireframe;
      const hues = (activeContentScene && activeContentScene.hues) ? activeContentScene.hues : activeThemeCfg.hues;
      const hue = hues[0], hue2 = hues[1], hue3 = hues[2] || hues[0];
      const a = isDark ? 0.28 : 0.19;

      if (preset === "paleolithic") {
        drawPaleolithicScene(cx, cy, isDark);
        return;
      }

      ctx.save(); ctx.translate(cx, cy);
      if (preset === "ancient_egypt") {
        // Pirâmide 3D em rotação
        const s = 128, h = 150;
        const verts = [[0, -h * 0.72, 0], [-s, h * 0.45, -s], [s, h * 0.45, -s], [s, h * 0.45, s], [-s, h * 0.45, s]];
        const ca = Math.cos(angle * 0.7), sa = Math.sin(angle * 0.7), cb = Math.cos(0.32), sb = Math.sin(0.32);
        const pts = verts.map(([x, y, z]) => {
          const x1 = x * ca - z * sa, z1 = x * sa + z * ca, y2 = y * cb - z1 * sb, z2 = y * sb + z1 * cb, sc = 560 / (680 + z2);
          return [x1 * sc, y2 * sc];
        });
        [[0,1,2],[0,2,3],[0,3,4],[0,4,1]].forEach(([u,v,w]) => {
          ctx.fillStyle = `rgba(${hue},${isDark ? 0.08 : 0.06})`;
          ctx.strokeStyle = `rgba(${hue},${a * 1.2})`; ctx.lineWidth = 1.7;
          ctx.beginPath(); ctx.moveTo(pts[u][0], pts[u][1]); ctx.lineTo(pts[v][0], pts[v][1]); ctx.lineTo(pts[w][0], pts[w][1]);
          ctx.closePath(); ctx.fill(); ctx.stroke();
        });
      } else if (preset === "solar_system") {
        // Sol brilhante + 4 órbitas 3D inclinadas + planetas + anel de Saturno
        const sunG = ctx.createRadialGradient(0, 0, 4, 0, 0, 48);
        sunG.addColorStop(0, `rgba(${hue3}, 0.85)`); sunG.addColorStop(0.5, `rgba(${hue3}, 0.25)`); sunG.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = sunG; ctx.beginPath(); ctx.arc(0, 0, 48, 0, Math.PI * 2); ctx.fill();
        const orbits = [
          { rx: 95, ry: 34, sp: 1.9, r: 5, col: hue2, ring: false },
          { rx: 145, ry: 52, sp: 1.3, r: 7, col: "56,189,248", ring: false },
          { rx: 200, ry: 72, sp: 0.9, r: 6, col: "249,115,22", ring: false },
          { rx: 265, ry: 95, sp: 0.58, r: 10, col: hue3, ring: true },
        ];
        ctx.rotate(-0.16);
        orbits.forEach((o, oi) => {
          ctx.strokeStyle = `rgba(${hue},${a * 0.85})`; ctx.lineWidth = 1.2;
          ctx.beginPath(); ctx.ellipse(0, 0, o.rx, o.ry, 0, 0, Math.PI * 2); ctx.stroke();
          const ang = angle * o.sp + oi * 1.7;
          const px = Math.cos(ang) * o.rx, py = Math.sin(ang) * o.ry;
          ctx.fillStyle = `rgba(${o.col}, 0.85)`;
          ctx.beginPath(); ctx.arc(px, py, o.r, 0, Math.PI * 2); ctx.fill();
          if (o.ring) {
            ctx.strokeStyle = `rgba(${hue3}, 0.65)`; ctx.lineWidth = 2;
            ctx.beginPath(); ctx.ellipse(px, py, o.r * 2.1, o.r * 0.65, 0.35, 0, Math.PI * 2); ctx.stroke();
          }
        });
      } else if (preset === "dna_cells" || preset === "atom") {
        // Dupla Hélice DNA 3D em rotação contínua
        const steps = 18;
        ctx.rotate(-0.35);
        for (let i = -steps / 2; i <= steps / 2; i++) {
          const y = i * 18;
          const ph = angle * 1.4 + i * 0.45;
          const x1 = Math.sin(ph) * 78, z1 = Math.cos(ph);
          const x2 = Math.sin(ph + Math.PI) * 78, z2 = Math.cos(ph + Math.PI);
          ctx.strokeStyle = `rgba(${hue3},${a * 0.95})`; ctx.lineWidth = 1.6;
          ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(x2, y); ctx.stroke();
          ctx.fillStyle = `rgba(${hue},${0.35 + (z1 + 1) * 0.3})`;
          ctx.beginPath(); ctx.arc(x1, y, 4.2 + z1 * 1.8, 0, Math.PI * 2); ctx.fill();
          ctx.fillStyle = `rgba(${hue2},${0.35 + (z2 + 1) * 0.3})`;
          ctx.beginPath(); ctx.arc(x2, y, 4.2 + z2 * 1.8, 0, Math.PI * 2); ctx.fill();
        }
      } else if (preset === "water_cycle") {
        // Molécula H2O 3D + ondas de condensação
        const ox = Math.sin(angle * 0.7) * 18, oy = Math.cos(angle * 0.6) * 12;
        const h1x = ox - 76 * Math.cos(angle * 0.5), h1y = oy + 52;
        const h2x = ox + 76 * Math.cos(angle * 0.5), h2y = oy + 52;
        for (let r = 1; r <= 3; r++) {
          const rr = ((angle * 35 + r * 65) % 195) + 45;
          ctx.strokeStyle = `rgba(${hue},${Math.max(0, (1 - rr / 240) * a)})`;
          ctx.lineWidth = 1.4; ctx.beginPath(); ctx.ellipse(0, 68, rr, rr * 0.28, 0, 0, Math.PI * 2); ctx.stroke();
        }
        ctx.strokeStyle = `rgba(${hue2},${a * 1.5})`; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(ox, oy); ctx.lineTo(h1x, h1y); ctx.moveTo(ox, oy); ctx.lineTo(h2x, h2y); ctx.stroke();
        ctx.fillStyle = `rgba(${hue}, 0.55)`; ctx.beginPath(); ctx.arc(ox, oy, 26, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = `rgba(${hue3}, 0.6)`; ctx.beginPath(); ctx.arc(h1x, h1y, 16, 0, Math.PI * 2); ctx.fill();
        ctx.beginPath(); ctx.arc(h2x, h2y, 16, 0, Math.PI * 2); ctx.fill();
      } else if (preset === "ecosystem_forest") {
        // Anéis botânicos orgânicos + folhas 3D girando
        for (let k = 0; k < 5; k++) {
          ctx.save(); ctx.rotate(angle * 0.32 + (k * Math.PI * 2) / 5);
          ctx.strokeStyle = `rgba(${k % 2 ? hue2 : hue},${a * 1.1})`; ctx.lineWidth = 1.6;
          ctx.beginPath(); ctx.moveTo(0, 0); ctx.quadraticCurveTo(75, -52, 150, 0); ctx.quadraticCurveTo(75, 52, 0, 0); ctx.stroke();
          ctx.restore();
        }
      } else if (preset === "industrial_tech") {
        // 2 Engrenagens mecânicas 3D sincronizadas
        const drawGear = (gx, gy, R, teeth, rot, col) => {
          ctx.save(); ctx.translate(gx, gy); ctx.rotate(rot);
          ctx.strokeStyle = `rgba(${col},${a * 1.25})`; ctx.lineWidth = 1.8;
          ctx.beginPath();
          for (let i = 0; i < teeth * 2; i++) {
            const rr = i % 2 === 0 ? R : R - 14;
            const ang = (i * Math.PI) / teeth;
            const x = Math.cos(ang) * rr, y = Math.sin(ang) * rr;
            if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
          }
          ctx.closePath(); ctx.stroke();
          ctx.beginPath(); ctx.arc(0, 0, R * 0.42, 0, Math.PI * 2); ctx.stroke();
          ctx.restore();
        };
        drawGear(-72, -16, 86, 12, angle * 0.65, hue);
        drawGear(76, 36, 62, 9, -angle * 0.87 + 0.3, hue2);
      } else if (preset === "medieval_navigation" || preset === "rings") {
        // Astrolábio 3D e Rosa dos Ventos
        for (let k = 0; k < 3; k++) {
          ctx.save(); ctx.rotate(angle * (k % 2 ? -0.35 : 0.42) + k * 0.7);
          ctx.strokeStyle = `rgba(${k % 2 ? hue2 : hue},${a * 1.1})`; ctx.lineWidth = 1.7;
          ctx.setLineDash(k === 1 ? [10, 7] : []);
          ctx.beginPath(); ctx.ellipse(0, 0, 95 + k * 42, 65 + k * 24, 0.25, 0, Math.PI * 2); ctx.stroke();
          ctx.restore();
        }
        ctx.strokeStyle = `rgba(${hue3},${a * 1.3})`; ctx.lineWidth = 1.4;
        ctx.beginPath(); ctx.moveTo(0, -145); ctx.lineTo(0, 145); ctx.moveTo(-145, 0); ctx.lineTo(145, 0); ctx.stroke();
      } else if (preset === "geometry_3d" || preset === "cube") {
        // Cubo 3D + Octaedro concêntrico
        const s = 120;
        const verts = [[-s,-s,-s],[s,-s,-s],[s,s,-s],[-s,s,-s],[-s,-s,s],[s,-s,s],[s,s,s],[-s,s,s]];
        const ca = Math.cos(angle), sa = Math.sin(angle), cb = Math.cos(angle * 0.7), sb = Math.sin(angle * 0.7);
        const pts = verts.map(([x,y,z]) => {
          const x1 = x * ca - z * sa, z1 = x * sa + z * ca, y2 = y * cb - z1 * sb, z2 = y * sb + z1 * cb, sc = 560 / (680 + z2);
          return [x1 * sc, y2 * sc];
        });
        ctx.strokeStyle = `rgba(${hue},${a * 1.1})`; ctx.lineWidth = 1.6;
        [[0,1],[1,2],[2,3],[3,0],[4,5],[5,6],[6,7],[7,4],[0,4],[1,5],[2,6],[3,7]].forEach(([u,v]) => { ctx.beginPath(); ctx.moveTo(pts[u][0], pts[u][1]); ctx.lineTo(pts[v][0], pts[v][1]); ctx.stroke(); });
      } else if (preset === "earth_geography" || preset === "globe") {
        const R = 152; ctx.strokeStyle = `rgba(${hue},${a * 1.1})`; ctx.lineWidth = 1.35;
        ctx.beginPath(); ctx.arc(0, 0, R, 0, Math.PI * 2); ctx.stroke();
        for (let m = 0; m < 5; m++) { ctx.beginPath(); ctx.ellipse(0, 0, Math.abs(Math.cos(angle * 0.6 + (m * Math.PI) / 5)) * R, R, 0, 0, Math.PI * 2); ctx.stroke(); }
        for (let p = -2; p <= 2; p++) { const y = p * 44, w = Math.sqrt(Math.max(0, R * R - y * y)); ctx.beginPath(); ctx.ellipse(0, y, w, w * 0.22, 0, 0, Math.PI * 2); ctx.stroke(); }
      } else if (preset === "literature_cosmos" || preset === "pages") {
        for (let k = 0; k < 5; k++) { ctx.save(); ctx.rotate(Math.sin(angle * 0.65 + k * 0.55) * 0.28); ctx.strokeStyle = `rgba(${k % 2 ? hue2 : hue},${a * 1.1})`; ctx.lineWidth = 1.5; ctx.strokeRect(-92 - k * 12, -122 - k * 8, 184 + k * 24, 244 + k * 16); ctx.restore(); }
      }
      ctx.restore();
    }

    function draw() {
      ctx.clearRect(0, 0, width, height);
      const isDark = document.body.classList.contains("dark-theme");
      const cx = width * 0.5 + mouseX * 28, cy = height * 0.46 + mouseY * 20;
      if (!reduced) angle += 0.0052;
      drawCenterArtifact(cx, cy, isDark);

      const hues = (activeContentScene && activeContentScene.hues) ? activeContentScene.hues : activeThemeCfg.hues;
      const glyphs = (activeContentScene && activeContentScene.glyphs) ? activeContentScene.glyphs : activeThemeCfg.glyphs;
      const pStyle = activeContentScene ? activeContentScene.particle_style : "constellation";

      const projected = nodes.map((n) => {
        if (!reduced) {
          if (pStyle === "embers") {
            n.y -= 1.05 * n.speed;
            n.x += Math.sin(angle * 3 + n.phase) * 0.65;
            if (n.y < -420) { n.y = 420; n.x = (Math.random() - 0.5) * 1000; }
          } else if (pStyle === "droplets") {
            n.y += 1.45 * n.speed;
            n.x -= 0.35;
            if (n.y > 420) { n.y = -420; n.x = (Math.random() - 0.5) * 1080; }
          } else {
            n.x += n.vx; n.y += n.vy; n.z += n.vz;
            if (n.x < -580 || n.x > 580) n.vx *= -1;
            if (n.y < -390 || n.y > 390) n.vy *= -1;
            if (n.z < 80 || n.z > 620) n.vz *= -1;
          }
        }
        const sc = 520 / (520 + n.z);
        return {
          sx: cx + n.x * sc, sy: cy + n.y * sc, sc,
          alpha: Math.min(0.88, Math.max(0.16, sc * (isDark ? 0.9 : 0.66))),
          hue: hues[n.idx % hues.length],
          glyph: glyphs[n.idx % glyphs.length],
          showGlyph: n.idx % 3 === 0 && (Boolean(activeContentScene) || activeThemeCfg.key !== "all"),
        };
      });

      if (pStyle !== "embers" && pStyle !== "droplets") {
        for (let i = 0; i < projected.length; i++) {
          for (let j = i + 1; j < projected.length; j++) {
            const dist = Math.hypot(projected[i].sx - projected[j].sx, projected[i].sy - projected[j].sy);
            if (dist < 140) {
              ctx.strokeStyle = `rgba(${projected[i].hue},${((1 - dist / 140) * (isDark ? 0.2 : 0.14)).toFixed(3)})`;
              ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(projected[i].sx, projected[i].sy); ctx.lineTo(projected[j].sx, projected[j].sy); ctx.stroke();
            }
          }
        }
      }

      for (const p of projected) {
        if (pStyle === "embers" && !p.showGlyph) {
          // Brasa luminosa com halo quente subindo
          const r = Math.max(2, 4.8 * p.sc);
          ctx.fillStyle = `rgba(${p.hue},${p.alpha.toFixed(3)})`;
          ctx.beginPath(); ctx.arc(p.sx, p.sy, r, 0, Math.PI * 2); ctx.fill();
          ctx.fillStyle = `rgba(254, 240, 138, ${(p.alpha * 0.7).toFixed(3)})`;
          ctx.beginPath(); ctx.arc(p.sx, p.sy, r * 0.45, 0, Math.PI * 2); ctx.fill();
        } else if (pStyle === "droplets" && !p.showGlyph) {
          ctx.strokeStyle = `rgba(${p.hue},${(p.alpha * 0.75).toFixed(3)})`;
          ctx.lineWidth = Math.max(1.2, 2.2 * p.sc);
          ctx.beginPath(); ctx.moveTo(p.sx, p.sy); ctx.lineTo(p.sx - 3, p.sy + 14 * p.sc); ctx.stroke();
        } else if (p.showGlyph) {
          ctx.font = `800 ${Math.round(13 + p.sc * 16)}px -apple-system, BlinkMacSystemFont, sans-serif`;
          ctx.fillStyle = `rgba(${p.hue},${(p.alpha * 0.76).toFixed(3)})`;
          ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(p.glyph, p.sx, p.sy);
        } else {
          ctx.fillStyle = `rgba(${p.hue},${p.alpha.toFixed(3)})`;
          ctx.beginPath(); ctx.arc(p.sx, p.sy, Math.max(1.5, 4 * p.sc), 0, Math.PI * 2); ctx.fill();
        }
      }
      if (!reduced) requestAnimationFrame(draw);
    }
    requestAnimationFrame(draw);
  }

  function askConfirm(text, onYes, title = "Confirmar Ação") {
    document.getElementById("confirmTitle").textContent = title;
    document.getElementById("confirmText").textContent = text;
    pendingConfirm = onYes;
    document.getElementById("confirmModal").classList.add("open");
  }
  document.getElementById("btnConfirmCancel").addEventListener("click", () => { pendingConfirm = null; document.getElementById("confirmModal").classList.remove("open"); });
  document.getElementById("btnConfirmYes").addEventListener("click", async () => {
    const fn = pendingConfirm; pendingConfirm = null; document.getElementById("confirmModal").classList.remove("open");
    if (fn) await fn();
  });

  // ====== PORTAL GATE & SEPARAÇÃO DE MUNDOS ======
  function switchView(viewId) {
    const target = document.getElementById(viewId);
    if (!target) return;
    if (portalMode === "student" && target.dataset.roleOnly === "teacher") viewId = "viewStudentLessons";
    if (portalMode === "teacher" && target.dataset.roleOnly === "student") viewId = "viewTeacherAI";

    document.querySelectorAll("[data-view]").forEach((b) => b.classList.toggle("active", b.dataset.view === viewId));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === viewId));
    if (viewId === "viewGrader") loadGraderQueue().catch(() => {});
    if (viewId === "viewTeacherAnalytics") loadTeacherAnalytics().catch(() => {});
    if (viewId === "viewStudentProgress") loadStudentProgress().catch(() => {});
  }
  document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));

  function showPortalGate() {
    portalMode = "gate";
    document.body.classList.add("portal-gate");
    document.body.classList.remove("role-teacher", "role-student", "coord-mode");
    setSubjectTheme("ALL");
  }

  async function enterTeacherPortal(teacherObj) {
    // A sessão é mantida em cookie HttpOnly; JavaScript não lê nem armazena o token.
    authToken = "";
    activeTeacher = teacherObj;
    portalMode = "teacher";
    try { localStorage.removeItem("educa_v6_token"); localStorage.removeItem("educa_v6_portal"); localStorage.removeItem("educa_v6_student"); } catch (e) {}

    const locked = getLockedSubject();
    const allowedGrades = getAllowedGrades();
    const gradesTxt = formatGradesLabel(allowedGrades);
    const isCoord = activeTeacher.role === "COORD";
    document.body.classList.remove("portal-gate", "role-student");
    document.body.classList.add("role-teacher");
    document.body.classList.toggle("coord-mode", isCoord);

    document.getElementById("headerTitle").innerHTML = `EDUCA Professor <span style="font-size:0.74rem; opacity:0.9; font-weight:700;">v8.2.0</span>`;
    document.getElementById("headerSubtitle").textContent = locked
      ? `Disciplina: ${locked} • Ano(s): ${gradesTxt} • Turmas filtradas automaticamente`
      : "Portal da Coordenação • Estúdio IA, todas as disciplinas, turmas e chaves";
    document.getElementById("sessionLabel").textContent = locked
      ? `${activeTeacher.name} • ${locked} • ${gradesTxt} 🔒`
      : `${activeTeacher.name} • Todas`;

    TEACHER_LOCKED_SELECTS.forEach((id) => {
      const sel = document.getElementById(id);
      if (!sel) return;
      if (locked) { sel.value = locked; sel.disabled = true; }
      else { sel.disabled = false; }
    });
    applyGradeLocks();
    document.getElementById("genScopeBadge").textContent = locked ? `Exclusivo: ${locked} (${gradesTxt})` : "Motor Paramétrico BNCC";
    setSubjectTheme(locked || "ALL");
    renderAiPromptChips();

    currentPreviewExam = null;
    aiLatestResult = null;
    document.getElementById("aiResultsWrap").style.display = "none";
    document.getElementById("examPreviewPanel").style.display = "none";
    switchView("viewTeacherAI");
    await refreshTeacherPortal();
  }

  async function enterStudentPortal(studentId) {
    await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" }).catch(() => {});
    authToken = "";
    activeTeacher = null;
    activeStudentId = parseInt(studentId, 10) || 1;
    portalMode = "student";
    try { localStorage.removeItem("educa_v6_token"); localStorage.setItem("educa_v6_portal", "student"); localStorage.setItem("educa_v6_student", String(activeStudentId)); } catch (e) {}

    document.body.classList.remove("portal-gate", "role-teacher", "coord-mode");
    document.body.classList.add("role-student");

    const st = getActiveStudent();
    document.getElementById("headerTitle").innerHTML = `EDUCA Estudante <span style="font-size:0.74rem; opacity:0.9; font-weight:700;">3D</span>`;
    document.getElementById("headerSubtitle").textContent = `Aulas interativas, Baralho 3D de Flashcards e Simulados • ${st.classroom_name || "Ensino Fundamental"}`;
    document.getElementById("sessionLabel").textContent = `${st.display_name} • ${st.classroom_name || "Portal de estudos"}`;
    setSubjectTheme("ALL");

    switchView("viewStudentLessons");
    await refreshStudentPortal();
  }

  document.getElementById("btnSwitchPortal").addEventListener("click", async () => {
    await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" }).catch(() => {});
    authToken = "";
    activeTeacher = null;
    try { localStorage.removeItem("educa_v6_token"); localStorage.removeItem("educa_v6_portal"); } catch (e) {}
    await loadGateData();
    showPortalGate();
  });

  async function loadGateData() {
    // Nenhuma lista de professores, chaves ou estudantes é carregada antes do login.
    teachersCache = [];
    studentsCache = [];
    classroomsCache = [];
  }

  async function loginTeacherByKey(key) {
    const err = document.getElementById("gateTeacherErr");
    err.style.display = "none";
    try {
      const res = await fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ access_key: key }) });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Chave inválida");
      document.getElementById("gateTeacherKey").value = "";
      await enterTeacherPortal(data.teacher);
      showToast(`Portal do Professor: ${data.teacher.name}`);
    } catch (e) {
      err.textContent = e.message;
      err.style.display = "block";
    }
  }

  document.getElementById("gateTeacherForm").addEventListener("submit", (e) => {
    e.preventDefault();
    loginTeacherByKey(document.getElementById("gateTeacherKey").value.trim());
  });
  // O portal de estudantes está desativado no piloto escolar v8.2.0.

  // =========================================================================
  // PORTAL DO PROFESSOR — ESTÚDIO EDUCA IA v7.0 + CENAS 3D DINÂMICAS
  // =========================================================================
  const AI_PROMPT_SUGGESTIONS = [
    { subject: "História", label: "🔥 Período Paleolítico (Pedra Lascada)", prompt: "Crie uma aula e 5 questões sobre o Período Paleolítico (Idade da Pedra Lascada, nomadismo, fogo e arte rupestre) para o 6º Ano", grade: "6º Ano" },
    { subject: "História", label: "△ Egito Antigo e Pirâmides", prompt: "Crie uma aula e 4 questões sobre o Egito Antigo, Rio Nilo, faraós e pirâmides para o 6º Ano", grade: "6º Ano" },
    { subject: "História", label: "⚙ Revolução Industrial", prompt: "Crie uma aula e 4 questões sobre a Revolução Industrial, máquina a vapor e trabalho fabril para o 8º Ano", grade: "8º Ano" },
    { subject: "Ciências", label: "🪐 Sistema Solar e Órbitas", prompt: "Crie uma aula e 5 questões sobre o Sistema Solar, planetas, rotação e translação da Terra para o 5º Ano", grade: "5º Ano" },
    { subject: "Ciências", label: "🧬 Células e DNA", prompt: "Crie uma aula e 4 questões sobre células, DNA e organização do corpo humano para o 6º Ano", grade: "6º Ano" },
    { subject: "Ciências", label: "💧 Ciclo da Água", prompt: "Crie uma aula e 4 questões sobre o Ciclo da Água (evaporação, condensação, precipitação) para o 5º Ano", grade: "5º Ano" },
    { subject: "Matemática", label: "π Frações e Geometria 3D", prompt: "Crie uma aula e 5 questões sobre frações equivalentes, área e perímetro de figuras planas para o 5º Ano", grade: "5º Ano" },
    { subject: "Geografia", label: "🌍 Biomas e Regiões do Brasil", prompt: "Crie uma aula e 4 questões sobre os Biomas do Brasil (Amazônia, Pampa e Mata Atlântica) e Regiões do IBGE para o 5º Ano", grade: "5º Ano" },
    { subject: "Língua Portuguesa", label: "Aa Pontuação e Gêneros Textuais", prompt: "Crie uma aula e 4 questões sobre gêneros textuais (notícia, tirinha) e pontuação expressiva para o 5º Ano", grade: "5º Ano" },
  ];

  function renderAiPromptChips() {
    const wrap = document.getElementById("aiPromptChips");
    if (!wrap) return;
    const locked = getLockedSubject();
    const allowedGrades = getAllowedGrades();
    const defaultGrade = (allowedGrades && allowedGrades.length) ? allowedGrades[0] : null;
    const list = locked ? AI_PROMPT_SUGGESTIONS.filter((s) => s.subject === locked) : AI_PROMPT_SUGGESTIONS.slice(0, 6);
    wrap.innerHTML = "";
    list.forEach((item) => {
      const useGrade = defaultGrade || item.grade;
      const b = document.createElement("button");
      b.type = "button";
      b.className = "key-chip";
      b.innerHTML = `${esc(item.label)}<code>${esc(item.subject)} • ${esc(useGrade)}</code>`;
      b.addEventListener("click", () => {
        document.getElementById("aiPromptInput").value = defaultGrade ? item.prompt.replace(/\b\d+[º°]\s*Ano\b/i, useGrade) : item.prompt;
        if (!locked) document.getElementById("aiSubject").value = item.subject;
        document.getElementById("aiGrade").value = useGrade;
        runAiGeneration();
      });
      wrap.appendChild(b);
    });
  }

  async function loadAiConfig() {
    try {
      const cfg = await api("/api/ai/config");
      aiConfigCache = cfg;
      availableScenesCache = cfg.available_scenes || [];
      const picker = document.getElementById("sceneQuickPicker");
      if (picker && availableScenesCache.length) {
        picker.innerHTML = availableScenesCache.map((sc) => `<option value="${esc(sc.preset)}">${esc(sc.logo || "✦")} ${esc(sc.title)}</option>`).join("");
      }
      const pill = document.getElementById("aiEngineStatusPill");
      if (pill) {
        if (cfg.provider === "gemini" && cfg.has_api_key) pill.textContent = `Motor: Gemini (${cfg.model || "2.5-flash"}) + Search`;
        else if (cfg.provider === "openai_compat" && (cfg.has_api_key || cfg.base_url)) pill.textContent = `Motor: ${cfg.model || "LLM Externo"} + Web`;
        else pill.textContent = cfg.web_search_enabled ? "Motor: EDUCA IA + Busca Web Real" : "Motor: EDUCA IA (Offline BNCC)";
      }
      document.getElementById("cfgAiProvider").value = cfg.provider || "auto";
      document.getElementById("cfgAiModel").value = cfg.model || "gemini-2.5-flash";
      document.getElementById("cfgAiBaseUrl").value = cfg.base_url || "";
      document.getElementById("cfgAiWebSearch").checked = Boolean(cfg.web_search_enabled);
      document.getElementById("cfgAiKeyStatus").textContent = cfg.has_api_key
        ? `Chave detectada no ambiente (${cfg.key_source || "origem externa"}); valor oculto.`
        : "Nenhuma chave externa detectada (Modo Integrado + Busca Web)";
    } catch (e) {}
  }

  document.getElementById("btnOpenAiConfig").addEventListener("click", async () => {
    await loadAiConfig();
    document.getElementById("aiConfigModal").classList.add("open");
  });
  ["btnCloseAiConfig", "btnCancelAiConfig"].forEach((id) => document.getElementById(id).addEventListener("click", () => document.getElementById("aiConfigModal").classList.remove("open")));
  document.getElementById("aiConfigForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      provider: document.getElementById("cfgAiProvider").value,
      model: document.getElementById("cfgAiModel").value.trim(),
      base_url: document.getElementById("cfgAiBaseUrl").value.trim(),
      web_search_enabled: document.getElementById("cfgAiWebSearch").checked,
    };
    try {
      await api("/api/ai/config", { method: "PUT", body: JSON.stringify(payload) });
      document.getElementById("aiConfigModal").classList.remove("open");
      await loadAiConfig();
      showToast("Configuração do Motor IA salva!");
    } catch (err) { showToast(err.message); }
  });

  document.getElementById("sceneQuickPicker").addEventListener("change", (e) => {
    const found = availableScenesCache.find((s) => s.preset === e.target.value);
    if (found) {
      applyContent3DScene(found, true);
      if (aiLatestResult) {
        aiLatestResult.scene_3d = found;
        if (aiLatestResult.lesson) aiLatestResult.lesson.scene_3d = found;
      }
      showToast(`Cena 3D alterada: ${found.title}`);
    }
  });
  document.getElementById("btnResetSceneTheme").addEventListener("click", () => {
    clearContent3DScene();
    showToast("Ambiente 3D restaurado para o tema da disciplina.");
  });
  document.getElementById("btnAiGoManual").addEventListener("click", () => switchView("viewBank"));

  function renderAiGeneratedQuestions() {
    const wrap = document.getElementById("aiQuestionsList");
    wrap.innerHTML = "";
    const qs = (aiLatestResult && aiLatestResult.questions) || [];
    const updCount = () => {
      const sel = qs.filter((q) => q._selected !== false).length;
      document.getElementById("aiSelectedCountLabel").textContent = `${sel}/${qs.length}`;
    };
    qs.forEach((q, idx) => {
      if (q._selected === undefined) q._selected = true;
      const card = document.createElement("div");
      card.className = `ai-q-card${q._selected ? "" : " unchecked"}`;
      const optsHtml = q.qtype === "MULTIPLA" && (q.options || []).length
        ? `<div style="margin:6px 0 6px 26px; font-size:0.84rem; color:var(--text-muted);">${q.options.map((o, j) => `<div${j === q.correct_index ? ' style="color:var(--success); font-weight:700;"' : ""}><strong>${letters[j]})</strong> ${esc(o)}${j === q.correct_index ? " ✓" : ""}</div>`).join("")}</div>`
        : "";
      card.innerHTML = `
        <div class="panel-header" style="margin-bottom:6px;">
          <label class="check-inline">
            <input type="checkbox" id="ai_sel_${idx}" name="ai_sel_${idx}" ${q._selected ? "checked" : ""}>
            <span class="badge b-indigo">${esc(q.subject)} • ${esc(q.grade)}</span>
            <span class="badge b-amber">${esc(q.bncc_code)}</span>
            <span class="badge b-green">${esc(q.level)} • ${q.qtype === "DISSERTATIVA" ? "Dissertativa" : "Objetiva"}</span>
          </label>
          <div class="btn-row">
            <button type="button" class="btn btn-secondary btn-sm btn-ai-eq">Editar</button>
            <button type="button" class="btn btn-danger-outline btn-sm btn-ai-rm">Remover</button>
          </div>
        </div>
        <div style="font-weight:700; margin-left:26px;">${idx + 1}. ${esc(q.stem)}</div>
        ${optsHtml}
        <div style="font-size:0.81rem; margin-left:26px; margin-top:4px; color:var(--success);">
          <strong>Gabarito:</strong> ${esc(q.answer_text)}${q.explanation ? ` <span style="color:var(--text-muted);">— ${esc(q.explanation)}</span>` : ""}
        </div>
      `;
      card.querySelector('input[type="checkbox"]').addEventListener("change", (ev) => {
        q._selected = ev.target.checked;
        card.classList.toggle("unchecked", !q._selected);
        updCount();
      });
      card.querySelector(".btn-ai-eq").addEventListener("click", () => openEditQuestion(q, idx));
      card.querySelector(".btn-ai-rm").addEventListener("click", () => {
        aiLatestResult.questions.splice(idx, 1);
        renderAiGeneratedQuestions();
      });
      wrap.appendChild(card);
    });
    updCount();
  }

  function renderAiResults(res) {
    aiLatestResult = res;
    if (res.scene_3d) applyContent3DScene(res.scene_3d, true);

    document.getElementById("aiResultsWrap").style.display = "flex";
    document.getElementById("aiResultTitle").textContent = `${res.topic || "Conteúdo Gerado"} (${res.subject} • ${res.grade})`;
    document.getElementById("aiEngineUsedBadge").textContent = res.engine_used || "EDUCA IA";

    const srcSec = document.getElementById("aiSourcesSection");
    const srcList = document.getElementById("aiSourcesList");
    if (res.sources && res.sources.length) {
      srcSec.style.display = "block";
      srcList.innerHTML = res.sources.map((s) => `<a class="ai-source-chip" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer" title="${esc(s.snippet)}">🌐 ${esc(s.title)}</a>`).join("");
    } else {
      srcSec.style.display = "none";
      srcList.innerHTML = "";
    }

    const lsBox = document.getElementById("aiLessonPreviewBox");
    if (res.lesson) {
      lsBox.style.display = "block";
      document.getElementById("aiLessonMetaBadge").textContent = `${res.lesson.subject} • ${res.lesson.grade} • ${res.lesson.bncc_code}`;
      document.getElementById("aiLessonTitleText").textContent = res.lesson.title;
      document.getElementById("aiLessonSummaryText").textContent = res.lesson.summary;
      document.getElementById("aiLessonBodyPreview").textContent = res.lesson.body;
    } else {
      lsBox.style.display = "none";
    }
    renderAiGeneratedQuestions();
  }

  async function runAiGeneration() {
    const prompt = document.getElementById("aiPromptInput").value.trim();
    if (!prompt) { showToast("Digite o tema ou pedido para a IA."); return; }
    const status = document.getElementById("aiStatusBar");
    const btn = document.getElementById("btnAiGenerate");
    status.classList.add("show");
    btn.disabled = true;
    try {
      const payload = {
        prompt,
        subject: getLockedSubject() || document.getElementById("aiSubject").value,
        grade: document.getElementById("aiGrade").value,
        question_count: parseInt(document.getElementById("aiCount").value, 10) || 5,
        qtype_mode: document.getElementById("aiQType").value,
        difficulty: document.getElementById("aiDifficulty").value,
        web_search: document.getElementById("aiWebSearchCheck").checked,
        include_lesson: document.getElementById("aiIncludeLessonCheck").checked,
      };
      const res = await api("/api/ai/generate", { method: "POST", body: JSON.stringify(payload) });
      renderAiResults(res);
      showToast(`✨ IA gerou ${(res.questions || []).length} questão(ões) + Cena 3D: ${res.scene_3d ? res.scene_3d.title : ""}!`);
    } catch (err) {
      showToast(err.message);
    } finally {
      status.classList.remove("show");
      btn.disabled = false;
    }
  }

  document.getElementById("aiGenerateForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runAiGeneration();
  });

  async function saveAiBundle({ includeLesson = false, includeQuestions = true, createExam = false }) {
    if (!aiLatestResult) return;
    const selectedQs = includeQuestions ? (aiLatestResult.questions || []).filter((q) => q._selected !== false) : [];
    if (includeQuestions && !selectedQs.length && !includeLesson) {
      showToast("Selecione pelo menos 1 questão.");
      return;
    }
    try {
      const res = await api("/api/ai/save-bundle", {
        method: "POST",
        body: JSON.stringify({
          lesson: includeLesson ? aiLatestResult.lesson : null,
          questions: selectedQs,
          create_exam: createExam,
          exam_title: `Avaliação – ${aiLatestResult.topic || aiLatestResult.subject} (${aiLatestResult.grade})`,
        }),
      });
      const keepScene = activeContentScene;
      await refreshTeacherPortal();
      if (keepScene) applyContent3DScene(keepScene, true);
      if (res.created_exam) {
        switchView("viewExams");
        showExamPreview(res.created_exam);
        showToast(`🚀 Salvo! ${res.saved_questions.length} questões + Prova A4 pronta para imprimir!`);
      } else if (res.saved_lesson && res.saved_questions.length) {
        showToast(`✓ Aula 3D + ${res.saved_questions.length} questões salvas no SQLite!`);
      } else if (res.saved_lesson) {
        showToast("✓ Aula publicada com Cena 3D animada!");
      } else {
        showToast(`✓ ${res.saved_questions.length} questão(ões) salvas no banco!`);
      }
    } catch (err) { showToast(err.message); }
  }

  document.getElementById("btnAiSaveQuestionsOnly").addEventListener("click", () => saveAiBundle({ includeLesson: false, includeQuestions: true, createExam: false }));
  document.getElementById("btnAiSaveAndExam").addEventListener("click", () => saveAiBundle({ includeLesson: false, includeQuestions: true, createExam: true }));
  document.getElementById("btnAiPublishAll").addEventListener("click", () => saveAiBundle({ includeLesson: Boolean(aiLatestResult && aiLatestResult.lesson), includeQuestions: true, createExam: true }));
  document.getElementById("btnAiPublishLessonOnly").addEventListener("click", () => saveAiBundle({ includeLesson: true, includeQuestions: false, createExam: false }));
  document.getElementById("btnAiEditLessonInModal").addEventListener("click", () => {
    if (!aiLatestResult || !aiLatestResult.lesson) return;
    openContentEditor(aiLatestResult.lesson, true);
  });

  // =========================================================================
  // PORTAL DO PROFESSOR — CRIAÇÃO ULTRA-PRÁTICA DE AULAS + FLASHCARDS VISUAIS
  // =========================================================================
  function addFcEditorRow(qVal = "", aVal = "") {
    fcRowCounter += 1;
    const idx = fcRowCounter;
    const row = document.createElement("div");
    row.className = "fc-editor-row";
    row.innerHTML = `
      <input type="text" id="fc_q_${idx}" name="fc_q_${idx}" class="fc-q-in" placeholder="Pergunta do flashcard..." value="${esc(qVal)}">
      <input type="text" id="fc_a_${idx}" name="fc_a_${idx}" class="fc-a-in" placeholder="Resposta curta..." value="${esc(aVal)}">
      <button type="button" class="btn btn-danger-outline btn-sm">×</button>
    `;
    row.querySelector("button").addEventListener("click", () => row.remove());
    document.getElementById("fcEditorList").appendChild(row);
  }
  document.getElementById("btnAddFcRow").addEventListener("click", () => addFcEditorRow());

  function openContentEditor(item = null, isNewDraft = false) {
    const locked = getLockedSubject();
    document.getElementById("contentModalTitle").textContent = (item && !isNewDraft) ? "Editar Aula" : (isNewDraft ? "Revisar Rascunho Automático (pronto p/ salvar!)" : "Nova Aula");
    document.getElementById("btnSaveContentModal").textContent = (item && !isNewDraft) ? "Salvar Alterações" : "Publicar Aula";
    document.getElementById("ncId").value = (item && !isNewDraft && item.id) ? String(item.id) : "";
    document.getElementById("ncSubject").value = locked || (item ? item.subject : "Matemática");
    document.getElementById("ncSubject").disabled = Boolean(locked);
    document.getElementById("ncGrade").value = item ? (item.grade || "5º Ano") : "5º Ano";
    applyGradeLocks();
    document.getElementById("ncBncc").value = item ? (item.bncc_code || "") : "";
    document.getElementById("ncTitle").value = item ? (item.title || "") : "";
    document.getElementById("ncSummary").value = item ? (item.summary || "") : "";
    document.getElementById("ncBody").value = item ? (item.body || "") : "";
    document.getElementById("ncExample").value = item ? (item.worked_example || "") : "";
    pendingContentScene3d = (item && item.scene_3d) ? item.scene_3d : null;

    const fcList = document.getElementById("fcEditorList");
    fcList.innerHTML = "";
    const fcs = (item && item.flashcards && item.flashcards.length) ? item.flashcards : [{ q: "", a: "" }];
    fcs.forEach((f) => addFcEditorRow(f.q, f.a));
    document.getElementById("contentModal").classList.add("open");
  }

  async function loadLessonPresets() {
    const subj = getLockedSubject() || document.getElementById("tFilterSubject").value;
    const data = await api(`/api/generator/lesson-presets?subject=${encodeURIComponent(subj)}`);
    const wrap = document.getElementById("lessonPresetChips");
    wrap.innerHTML = "";
    data.items.forEach((p) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "key-chip";
      b.innerHTML = `⚡ ${esc(p.title)}<code>${esc(p.subject)} • ${esc(p.bncc_code)}</code>`;
      b.addEventListener("click", async () => {
        const draft = await api("/api/generator/lesson-draft", { method: "POST", body: JSON.stringify({ preset_id: p.preset_id, subject: p.subject }) });
        openContentEditor(draft, true);
        showToast("Rascunho preenchido! Basta revisar e clicar em Publicar Aula.");
      });
      wrap.appendChild(b);
    });
  }

  document.getElementById("btnQuickDraft").addEventListener("click", async () => {
    const topic = document.getElementById("quickTopicInput").value.trim();
    const subj = getLockedSubject() || (document.getElementById("tFilterSubject").value === "ALL" ? "Matemática" : document.getElementById("tFilterSubject").value);
    const draft = await api("/api/generator/lesson-draft", { method: "POST", body: JSON.stringify({ subject: subj, topic }) });
    document.getElementById("quickTopicInput").value = "";
    openContentEditor(draft, true);
    showToast("Rascunho montado automaticamente!");
  });

  document.getElementById("btnOpenPasteWizard").addEventListener("click", () => {
    document.getElementById("pasteWizardForm").reset();
    document.getElementById("pasteWizardModal").classList.add("open");
  });
  ["btnClosePasteWizard", "btnCancelPasteWizard"].forEach((id) => document.getElementById(id).addEventListener("click", () => document.getElementById("pasteWizardModal").classList.remove("open")));

  document.getElementById("pasteWizardForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const subj = getLockedSubject() || (document.getElementById("tFilterSubject").value === "ALL" ? "Matemática" : document.getElementById("tFilterSubject").value);
    const draft = await api("/api/generator/lesson-draft", {
      method: "POST",
      body: JSON.stringify({
        subject: subj,
        grade: document.getElementById("pwGrade").value,
        topic: document.getElementById("pwTitle").value.trim(),
        raw_text: document.getElementById("pwRawText").value.trim(),
      }),
    });
    document.getElementById("pasteWizardModal").classList.remove("open");
    openContentEditor(draft, true);
    showToast("Texto estruturado em aula + flashcards! Revise e salve.");
  });

  document.getElementById("btnNewContentManual").addEventListener("click", () => openContentEditor(null, false));
  ["btnCloseContentModal", "btnCancelContentModal"].forEach((id) => document.getElementById(id).addEventListener("click", () => document.getElementById("contentModal").classList.remove("open")));

  document.getElementById("contentForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const editId = document.getElementById("ncId").value.trim();
    const flashcards = Array.from(document.querySelectorAll("#fcEditorList .fc-editor-row")).map((row) => {
      const q = row.querySelector(".fc-q-in").value.trim();
      const a = row.querySelector(".fc-a-in").value.trim();
      return q && a ? { q, a } : null;
    }).filter(Boolean);

    const payload = {
      subject: getLockedSubject() || document.getElementById("ncSubject").value,
      grade: document.getElementById("ncGrade").value,
      bncc_code: document.getElementById("ncBncc").value.trim() || "GERAL",
      title: document.getElementById("ncTitle").value.trim(),
      summary: document.getElementById("ncSummary").value.trim(),
      body: document.getElementById("ncBody").value.trim(),
      worked_example: document.getElementById("ncExample").value.trim(),
      flashcards,
      scene_3d: pendingContentScene3d,
    };
    try {
      if (editId) { await api(`/api/contents/${editId}`, { method: "PUT", body: JSON.stringify(payload) }); showToast("Aula atualizada!"); }
      else { await api("/api/contents", { method: "POST", body: JSON.stringify(payload) }); showToast("Nova aula publicada no SQLite!"); }
      document.getElementById("contentModal").classList.remove("open");
      await refreshTeacherPortal();
    } catch (err) { showToast(err.message); }
  });

  async function loadTeacherLessons() {
    const q = encodeURIComponent(document.getElementById("tFilterSearch").value.trim());
    const subj = getLockedSubject() || document.getElementById("tFilterSubject").value;
    const grade = encodeURIComponent(document.getElementById("tFilterGrade").value);
    if (!activeContentScene) setSubjectTheme(subj);

    const data = await api(`/api/contents?q=${q}&subject=${encodeURIComponent(subj)}&grade=${grade}`);
    contentsCache = data.items;
    document.getElementById("tLessonsCountLabel").textContent = String(contentsCache.length);
    const grid = document.getElementById("teacherContentsGrid");
    grid.innerHTML = "";
    if (!contentsCache.length) { grid.innerHTML = '<p style="color:var(--text-muted);">Nenhuma aula encontrada.</p>'; return; }

    contentsCache.forEach((c) => {
      const card = document.createElement("div");
      card.className = "lesson-card tilt-3d";
      card.innerHTML = `
        <div>
          <div class="btn-row" style="margin-bottom:6px; transform:translateZ(12px);">
            <span class="badge b-indigo">${esc(c.subject)} • ${esc(c.grade)}</span>
            <span class="badge b-amber">${esc(c.bncc_code)}</span>
          </div>
          <h3>${esc(c.title)}</h3>
          <p>${esc(c.summary)}</p>
        </div>
        <div class="btn-row" style="justify-content:space-between; transform:translateZ(14px);">
          <span style="font-size:0.75rem; color:var(--text-muted);">${(c.flashcards || []).length} flashcard(s)</span>
          <div class="btn-row">
            <button type="button" class="btn btn-warn btn-sm btn-plan">Plano A4</button>
            <button type="button" class="btn btn-secondary btn-sm btn-edit">Editar</button>
            <button type="button" class="btn btn-primary btn-sm btn-open">Abrir</button>
          </div>
        </div>
      `;
      card.querySelector(".btn-plan").addEventListener("click", () => openLessonPlanA4(c.id));
      card.querySelector(".btn-edit").addEventListener("click", () => openContentEditor(c, false));
      card.querySelector(".btn-open").addEventListener("click", () => openLesson(c));
      attach3DTilt(card);
      grid.appendChild(card);
    });
  }

  ["tFilterSearch", "tFilterSubject", "tFilterGrade"].forEach((id) => {
    document.getElementById(id).addEventListener("input", loadTeacherLessons);
    document.getElementById(id).addEventListener("change", () => { loadTeacherLessons(); loadLessonPresets(); });
  });

  // =========================================================================
  // PORTAL DO PROFESSOR — ABA 3: CORRETOR ULTRA-RÁPIDO DE TURMA (TECLADO+FILA)
  // =========================================================================
  function updateGraderLiveUI() {
    const qInput = document.getElementById("graderQuickInput");
    let rightCount = 0;
    const total = graderObjQuestions.length;

    document.querySelectorAll("#graderBubblesGrid .grader-item").forEach((item) => {
      const qid = item.dataset.qid;
      const correctIdx = parseInt(item.dataset.correct, 10);
      const sel = graderAnswers[qid];
      const hasSel = sel !== undefined && sel !== null;
      const isOk = hasSel && sel === correctIdx;
      if (isOk) rightCount += 1;

      item.classList.toggle("is-right", hasSel && isOk);
      item.classList.toggle("is-wrong", hasSel && !isOk);
      item.querySelectorAll(".grader-bubble").forEach((b) => {
        const idx = parseInt(b.dataset.idx, 10);
        const isSel = hasSel && idx === sel;
        b.classList.toggle("selected", isSel);
        b.classList.toggle("ok", isSel && isOk);
        b.classList.toggle("err", isSel && !isOk);
      });
      const hint = item.querySelector(".grader-hint");
      if (hint) {
        hint.textContent = hasSel ? (isOk ? "✓ Certo" : `✗ Gab: ${letters[correctIdx]}`) : `Gab: ${letters[correctIdx]}`;
      }
    });

    const pct = total ? Math.round((rightCount / total) * 100) : 0;
    const liveBadge = document.getElementById("graderLiveScore");
    liveBadge.textContent = `${rightCount}/${total} (${pct}%)`;
    liveBadge.className = `badge ${pct >= 70 ? "b-green" : pct >= 50 ? "b-amber" : "b-red"}`;

    // Sincronizar texto no input rápido sem interferir se ele já está focado com o mesmo conteúdo
    const strVal = graderObjQuestions.map((q) => {
      const s = graderAnswers[String(q.id)];
      return (s !== undefined && s !== null) ? letters[s] : "";
    }).join("");
    if (document.activeElement !== qInput) qInput.value = strVal;
  }

  function renderGraderBubblesForActiveExam() {
    const eid = parseInt(document.getElementById("graderExamSelect").value || "0", 10);
    const exam = examsCache.find((x) => x.id === eid);
    const grid = document.getElementById("graderBubblesGrid");
    grid.innerHTML = "";
    graderAnswers = {};
    graderObjQuestions = exam ? (exam.questions || []).filter((q) => q.qtype === "MULTIPLA") : [];

    if (!graderObjQuestions.length) {
      grid.innerHTML = '<p style="color:var(--text-muted); margin:0;">Esta prova não possui questões objetivas.</p>';
      updateGraderLiveUI();
      return;
    }

    graderObjQuestions.forEach((q, idx) => {
      const item = document.createElement("div");
      item.className = "grader-item";
      item.dataset.qid = String(q.id);
      item.dataset.correct = String(q.correct_index ?? 0);
      item.innerHTML = `
        <div>
          <strong>Q${String(idx + 1).padStart(2, "0")}</strong>
          <span class="badge b-amber">${esc(q.bncc_code)}</span>
          <div class="grader-hint" style="font-size:0.72rem; color:var(--text-muted); margin-top:2px;">Gab: ${letters[q.correct_index ?? 0]}</div>
        </div>
        <div class="grader-bubbles"></div>
      `;
      const bWrap = item.querySelector(".grader-bubbles");
      letters.forEach((lt, lIdx) => {
        const b = document.createElement("button");
        b.type = "button"; b.className = "grader-bubble"; b.textContent = lt; b.dataset.idx = String(lIdx);
        b.addEventListener("click", () => {
          graderAnswers[String(q.id)] = lIdx;
          updateGraderLiveUI();
        });
        bWrap.appendChild(b);
      });
      grid.appendChild(item);
    });
    document.getElementById("graderQuickInput").value = "";
    document.getElementById("graderQuickInput").maxLength = graderObjQuestions.length;
    document.getElementById("graderQuickInput").placeholder = `Digite ${graderObjQuestions.length} letras (ex.: ${graderObjQuestions.map((q) => letters[q.correct_index ?? 0]).join("")})`;
    updateGraderLiveUI();
  }

  async function loadGraderQueue(keepSelection = false) {
    const eid = parseInt(document.getElementById("graderExamSelect").value || "0", 10);
    const clId = document.getElementById("graderClassroomSelect").value;
    if (!eid) return;

    const url = `/api/exams/${eid}/submissions${clId && clId !== "ALL" ? `?classroom_id=${clId}` : ""}`;
    const st = await api(url);
    graderSubmissionState = st;

    document.getElementById("graderProgressSummary").textContent = `${st.graded_count}/${st.total_students} corrigido(s)`;
    document.getElementById("graderClassAvgBadge").textContent = `${st.avg_score_pct}%`;
    document.getElementById("graderClassAvgBar").style.width = `${st.avg_score_pct}%`;

    // Seleciona automaticamente o primeiro pendente da turma!
    if (!keepSelection || !st.students.some((s) => s.id === graderSelectedStudentId)) {
      const nextPending = st.students.find((s) => !s.graded) || st.students[0];
      graderSelectedStudentId = nextPending ? nextPending.id : null;
    }

    const qStrip = document.getElementById("graderQueue");
    qStrip.innerHTML = "";
    st.students.forEach((s) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `queue-chip${s.id === graderSelectedStudentId ? " active" : ""}${s.graded ? " done" : ""}`;
      chip.innerHTML = s.graded
        ? `<span>✓ ${esc(s.display_name)}</span><span class="badge ${s.score_pct >= 70 ? "b-green" : "b-amber"}">${s.score_pct}%</span>`
        : `<span>⏳ ${esc(s.display_name)}</span><span style="font-size:0.72rem; color:var(--text-muted);">(${esc(s.id)})</span>`;
      chip.addEventListener("click", () => {
        graderSelectedStudentId = s.id;
        renderGraderActiveStudentHeader();
        renderGraderBubblesForActiveExam();
        document.getElementById("graderQuickInput").focus();
        loadGraderQueue(true);
      });
      qStrip.appendChild(chip);
    });

    renderGraderActiveStudentHeader();
    renderGraderHardestInsights(st.hardest_questions || []);
  }

  function renderGraderActiveStudentHeader() {
    const stObj = (graderSubmissionState && graderSubmissionState.students || []).find((s) => s.id === graderSelectedStudentId);
    document.getElementById("graderActiveStudentName").textContent = stObj
      ? `${stObj.display_name} (${stObj.classroom_name})`
      : "Nenhum estudante na turma";
  }

  function renderGraderHardestInsights(hardest) {
    const wrap = document.getElementById("graderHardestList");
    if (!hardest.length) {
      wrap.innerHTML = '<p style="color:var(--text-muted); margin:0;">Corrija a primeira prova acima para ver instantaneamente quais habilidades BNCC a turma mais errou.</p>';
      return;
    }
    wrap.innerHTML = "";
    hardest.forEach((h) => {
      const div = document.createElement("div");
      div.className = "stat-row";
      div.innerHTML = `
        <div class="stat-top">
          <div>
            <span class="badge b-amber">${esc(h.bncc_code)}</span>
            <strong style="margin-left:6px;">${h.error_pct}% de erro (${h.wrong}/${h.total} alunos)</strong>
          </div>
          <button type="button" class="btn btn-primary btn-sm">Gerar Ficha de Reforço A4</button>
        </div>
        <div style="font-size:0.83rem; color:var(--text-muted);">${esc(h.stem)}</div>
      `;
      div.querySelector("button").addEventListener("click", () => openBnccReinforcementSheet(h.bncc_code));
      wrap.appendChild(div);
    });
  }

  document.getElementById("graderExamSelect").addEventListener("change", () => {
    renderGraderBubblesForActiveExam();
    loadGraderQueue(false);
  });
  document.getElementById("graderClassroomSelect").addEventListener("change", () => loadGraderQueue(false));

  document.getElementById("graderQuickInput").addEventListener("input", (e) => {
    const clean = e.target.value.toUpperCase().replace(/[^ABCD]/g, "").slice(0, graderObjQuestions.length);
    e.target.value = clean;
    graderAnswers = {};
    for (let i = 0; i < clean.length; i++) {
      const q = graderObjQuestions[i];
      if (q) graderAnswers[String(q.id)] = letters.indexOf(clean[i]);
    }
    updateGraderLiveUI();
  });

  document.getElementById("graderQuickInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      submitCurrentGraderStudent();
    }
  });

  document.getElementById("btnGraderFillAllRight").addEventListener("click", () => {
    graderAnswers = {};
    graderObjQuestions.forEach((q) => { graderAnswers[String(q.id)] = q.correct_index ?? 0; });
    document.getElementById("graderQuickInput").value = graderObjQuestions.map((q) => letters[q.correct_index ?? 0]).join("");
    updateGraderLiveUI();
  });

  document.getElementById("btnGraderClear").addEventListener("click", () => {
    graderAnswers = {};
    document.getElementById("graderQuickInput").value = "";
    updateGraderLiveUI();
    document.getElementById("graderQuickInput").focus();
  });

  async function submitCurrentGraderStudent() {
    const eid = parseInt(document.getElementById("graderExamSelect").value || "0", 10);
    if (!eid || !graderSelectedStudentId) return;
    if (!Object.keys(graderAnswers).length) {
      showToast("Digite as letras (ex.: BACD) ou clique nas bolinhas antes de salvar.");
      return;
    }
    try {
      const res = await api(`/api/exams/${eid}/grade-sheet`, {
        method: "POST",
        body: JSON.stringify({ student_id: graderSelectedStudentId, answers: graderAnswers }),
      });
      const prevSt = (graderSubmissionState && graderSubmissionState.students || []).find((s) => s.id === graderSelectedStudentId);
      showToast(`✓ ${prevSt ? prevSt.display_name : "Aluno"}: ${res.correct_answers}/${res.total_questions} (${res.score_pct}%) salvo!`);
      await loadTeacherDashboard();
      await loadGraderQueue(false); // Avança automaticamente para o próximo pendente!
      renderGraderBubblesForActiveExam();
      document.getElementById("graderQuickInput").focus();
    } catch (err) {
      showToast(err.message);
    }
  }
  document.getElementById("btnSubmitAndNext").addEventListener("click", submitCurrentGraderStudent);

  // =========================================================================
  // PORTAL DO PROFESSOR — PROVAS A4, BANCO, TURMAS & CHAVES
  // =========================================================================
  async function loadTeacherDashboard() {
    const [d, ana] = await Promise.all([api("/api/dashboard"), api("/api/analytics")]);
    document.getElementById("tKpiContents").textContent = String(d.contents_count);
    const scopeGrades = formatGradesLabel(getAllowedGrades());
    document.getElementById("tKpiScopeSub").textContent = getLockedSubject() ? `${getLockedSubject()} • ${scopeGrades}` : "Todas as disciplinas e anos";
    document.getElementById("tKpiQuestions").textContent = String(d.questions_count);
    document.getElementById("tKpiExams").textContent = String(d.exams_count);
    document.getElementById("tKpiAvg").textContent = `${ana.overall_accuracy_pct}%`;
    document.getElementById("tKpiAttemptsSub").textContent = `${ana.total_attempts} avaliação(ões) lançadas`;
  }

  async function loadClassroomsTeacher() {
    const [cRes, sRes] = await Promise.all([api("/api/classrooms"), api("/api/students")]);
    classroomsCache = cRes.items;
    studentsCache = sRes.items;
    const allowedGrades = getAllowedGrades();
    const scopeLbl = allowedGrades ? `Todas as Minhas Turmas (${allowedGrades.join(", ")})` : "Todas as Turmas";
    document.getElementById("stClassroom").innerHTML = classroomsCache.map((c) => `<option value="${c.id}">${esc(c.name)} (${esc(c.shift)})</option>`).join("");
    const opts = `<option value="ALL">${esc(scopeLbl)}</option>` + classroomsCache.map((c) => `<option value="${c.id}">${esc(c.name)} (${esc(c.shift)})</option>`).join("");
    document.getElementById("graderClassroomSelect").innerHTML = opts;
    document.getElementById("tAnalyticsScope").innerHTML = opts;
    const cBadge = document.getElementById("teacherClassroomsBadge");
    if (cBadge) {
      const names = classroomsCache.map((c) => c.name).join(", ");
      cBadge.textContent = allowedGrades
        ? `Turmas do ${allowedGrades.join(", ")}: ${names || "Nenhuma"}`
        : `${classroomsCache.length} turma(s) na escola`;
    }
  }

  function setExamBuildMode(mode) {
    examBuildMode = mode;
    document.getElementById("btnExamModeAuto").classList.toggle("active", mode === "auto");
    document.getElementById("btnExamModeManual").classList.toggle("active", mode === "manual");
    document.getElementById("examAutoFields").style.display = mode === "auto" ? "grid" : "none";
    document.getElementById("examManualFields").style.display = mode === "manual" ? "block" : "none";
  }
  document.getElementById("btnExamModeAuto").addEventListener("click", () => setExamBuildMode("auto"));
  document.getElementById("btnExamModeManual").addEventListener("click", () => setExamBuildMode("manual"));

  function renderManualPicker() {
    const wrap = document.getElementById("manualQuestionPicker");
    wrap.innerHTML = "";
    const upd = () => { document.getElementById("manualSelectedCount").textContent = `${wrap.querySelectorAll('input[type="checkbox"]:checked').length} selecionada(s)`; };
    allQuestionsCache.forEach((q) => {
      const lbl = document.createElement("label");
      lbl.className = "pick-row";
      const cb = document.createElement("input");
      cb.type = "checkbox"; cb.id = `pick_q_${q.id}`; cb.name = `pick_q_${q.id}`; cb.value = String(q.id);
      cb.addEventListener("change", upd);
      const info = document.createElement("div");
      info.innerHTML = `<div><strong>[${esc(q.subject)} • ${esc(q.grade)} • ${esc(q.bncc_code)}]</strong></div><div style="color:var(--text-muted);">${esc(q.stem)}</div>`;
      lbl.append(cb, info); wrap.appendChild(lbl);
    });
    upd();
  }

  function buildBubbleSheetHtml(exam, isTeacherKey) {
    const objQs = (exam.questions || []).map((q, idx) => ({ q, num: idx + 1 })).filter((x) => x.q.qtype === "MULTIPLA");
    if (!objQs.length) return "";
    const cells = objQs.map(({ q, num }) => `<div class="bubble-cell"><strong>${String(num).padStart(2, "0")}.</strong> ${letters.map((lt, i) => `<span class="bubble-circle${isTeacherKey && q.correct_index === i ? " filled" : ""}">${lt}</span>`).join("")}</div>`).join("");
    return `<div class="bubble-box"><div style="font-size:0.8rem; font-weight:800; text-transform:uppercase;">Cartão-Resposta ${isTeacherKey ? "(Gabarito Oficial)" : "(Pinte completamente a alternativa correta)"}</div><div class="bubble-grid">${cells}</div></div>`;
  }

  function buildExamSheetHtml(exam, isTeacherKey, includeBubbles) {
    const bubbleHtml = includeBubbles ? buildBubbleSheetHtml(exam, isTeacherKey) : "";
    const itemsHtml = (exam.questions || []).map((q, idx) => {
      const opts = q.qtype === "MULTIPLA" && q.options && q.options.length ? `<div style="margin:6px 0 0 12px;">${q.options.map((o, i) => `<div style="margin-bottom:3px;">( &nbsp; ) <strong>${letters[i]})</strong> ${esc(o)}</div>`).join("")}</div>` : `<div class="a4-line"></div><div class="a4-line"></div><div class="a4-line"></div>`;
      const key = isTeacherKey ? `<div style="margin-top:6px; padding:6px 10px; background:#f0fdf4; border-left:3px solid #15803d; font-size:0.83rem;"><strong>Gabarito:</strong> ${esc(q.answer_text)} • <strong>BNCC:</strong> ${esc(q.bncc_code)}${q.explanation ? ` — ${esc(q.explanation)}` : ""}</div>` : "";
      return `<div class="a4-item"><strong>${idx + 1}. ${esc(q.stem)}</strong>${opts}${key}</div>`;
    }).join("");
    return `<div class="a4-sheet"><div class="a4-head"><h3>${esc(exam.school_name)} — ${esc(exam.title)}${isTeacherKey ? " (GABARITO)" : ""}</h3><div class="a4-head-grid"><div><strong>Estudante:</strong> _________________________________</div><div><strong>Série/Turma:</strong> ${esc(exam.grade)}</div><div><strong>Professor(a):</strong> ${esc(exam.teacher_name || "_______________________")}</div><div><strong>Disciplina:</strong> ${esc(exam.subject)} &nbsp;|&nbsp; <strong>Nota:</strong> ____</div></div></div>${exam.instructions ? `<p style="font-size:0.85rem; font-style:italic; margin:0 0 12px;"><strong>Instruções:</strong> ${esc(exam.instructions)}</p>` : ""}${bubbleHtml}${itemsHtml}</div>`;
  }

  function renderExamPreviewCanvas() {
    if (!currentPreviewExam) return;
    document.getElementById("examPreviewCanvas").innerHTML = buildExamSheetHtml(currentPreviewExam, previewAsKey, previewBubbleSheet);
    document.getElementById("btnTogglePreviewKey").textContent = previewAsKey ? "Ver Prova do Aluno" : "Ver Gabarito na Prévia";
    document.getElementById("btnToggleBubblePreview").textContent = previewBubbleSheet ? "Cartão-Resposta: ON" : "Cartão-Resposta: OFF";
  }
  function showExamPreview(exam) {
    currentPreviewExam = exam; previewAsKey = false; previewBubbleSheet = document.getElementById("exIncludeBubbleSheet").checked;
    document.getElementById("examPreviewPanel").style.display = "block";
    document.getElementById("examPreviewTitle").textContent = `Pré-visualização A4: ${exam.title} (${(exam.questions || []).length} questões)`;
    renderExamPreviewCanvas();
  }

  async function loadExams() {
    const data = await api("/api/exams");
    examsCache = data.items;
    const gSel = document.getElementById("graderExamSelect");
    const prev = gSel.value;
    gSel.innerHTML = examsCache.map((ex) => `<option value="${ex.id}">${esc(ex.title)} (${(ex.questions || []).length} q.)</option>`).join("");
    if (prev && examsCache.some((x) => String(x.id) === prev)) gSel.value = prev;
    renderGraderBubblesForActiveExam();

    const list = document.getElementById("savedExamsList");
    list.innerHTML = "";
    if (!examsCache.length) { list.innerHTML = '<p style="color:var(--text-muted); margin:0;">Nenhuma prova salva ainda.</p>'; document.getElementById("examPreviewPanel").style.display = "none"; return; }
    examsCache.forEach((ex) => {
      const row = document.createElement("div");
      row.style.cssText = "display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; padding:12px 14px; border:1px solid var(--border); border-radius:12px; margin-bottom:8px; background:var(--surface-solid);";
      row.innerHTML = `<div><strong>${esc(ex.title)}</strong><div style="font-size:0.8rem; color:var(--text-muted);">${esc(ex.school_name)} • ${esc(ex.subject)} • ${esc(ex.grade)} • ${(ex.questions || []).length} questão(ões)</div></div><div class="btn-row"></div>`;
      const actions = row.querySelector(".btn-row");
      const bOpen = document.createElement("button"); bOpen.type = "button"; bOpen.className = "btn btn-primary btn-sm"; bOpen.textContent = "Visualizar / Imprimir"; bOpen.addEventListener("click", () => showExamPreview(ex));
      const bGrade = document.createElement("button"); bGrade.type = "button"; bGrade.className = "btn btn-success btn-sm"; bGrade.textContent = "Corrigir Turma"; bGrade.addEventListener("click", () => { gSel.value = String(ex.id); renderGraderBubblesForActiveExam(); switchView("viewGrader"); });
      const bShuf = document.createElement("button"); bShuf.type = "button"; bShuf.className = "btn btn-secondary btn-sm"; bShuf.textContent = "Versão B"; bShuf.addEventListener("click", async () => { const c = await api(`/api/exams/${ex.id}/shuffle-copy`, { method: "POST", body: JSON.stringify({}) }); await refreshTeacherPortal(); showExamPreview(c); showToast("Versão B criada!"); });
      const bDel = document.createElement("button"); bDel.type = "button"; bDel.className = "btn btn-danger-outline btn-sm"; bDel.textContent = "Excluir"; bDel.addEventListener("click", () => askConfirm(`Excluir "${ex.title}"?`, async () => { await api(`/api/exams/${ex.id}`, { method: "DELETE" }); currentPreviewExam = null; await refreshTeacherPortal(); showToast("Prova removida."); }));
      actions.append(bOpen, bGrade, bShuf, bDel);
      list.appendChild(row);
    });
    if (!currentPreviewExam || !examsCache.some((x) => x.id === currentPreviewExam.id)) showExamPreview(examsCache[0]);
  }

  document.getElementById("examCreateForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const payload = { title: document.getElementById("exTitle").value.trim(), school_name: document.getElementById("exSchool").value.trim(), teacher_name: document.getElementById("exTeacher").value.trim(), instructions: document.getElementById("exInstructions").value.trim(), shuffle: true };
      if (examBuildMode === "manual") {
        const ids = Array.from(document.querySelectorAll('#manualQuestionPicker input[type="checkbox"]:checked')).map((el) => parseInt(el.value, 10));
        if (!ids.length) { showToast("Selecione pelo menos 1 questão."); return; }
        payload.question_ids = ids; payload.subject = getLockedSubject() || "Personalizada"; payload.grade = "Turma";
      } else {
        payload.subject = getLockedSubject() || document.getElementById("exSubject").value; payload.grade = document.getElementById("exGrade").value; payload.level = document.getElementById("exLevel").value; payload.qtype = document.getElementById("exQType").value; payload.count = parseInt(document.getElementById("exCount").value, 10) || 4;
      }
      const created = await api("/api/exams", { method: "POST", body: JSON.stringify(payload) });
      await refreshTeacherPortal();
      showExamPreview(created);
      showToast("Prova A4 gerada e salva!");
    } catch (err) { showToast(err.message); }
  });
  document.getElementById("btnTogglePreviewKey").addEventListener("click", () => { previewAsKey = !previewAsKey; renderExamPreviewCanvas(); });
  document.getElementById("btnToggleBubblePreview").addEventListener("click", () => { previewBubbleSheet = !previewBubbleSheet; renderExamPreviewCanvas(); });
  document.getElementById("btnPrintExamStudent").addEventListener("click", () => { if (!currentPreviewExam) return; document.getElementById("printArea").innerHTML = buildExamSheetHtml(currentPreviewExam, false, previewBubbleSheet); window.print(); });
  document.getElementById("btnPrintExamKey").addEventListener("click", () => { if (!currentPreviewExam) return; document.getElementById("printArea").innerHTML = buildExamSheetHtml(currentPreviewExam, true, previewBubbleSheet); window.print(); });

  // Banco & Gerador Offline
  async function loadGeneratorTemplates() {
    const data = await api("/api/generator/templates");
    const locked = getLockedSubject();
    document.getElementById("genTemplate").innerHTML = (locked ? `<option value="ALL">Todos os modelos de ${esc(locked)}</option>` : `<option value="ALL">Misto (Todas as Disciplinas)</option>`) + data.items.map((t) => `<option value="${esc(t.id)}">${esc(t.label)}</option>`).join("");
  }
  document.getElementById("btnGenPreview").addEventListener("click", async () => {
    const res = await api("/api/generator/questions", { method: "POST", body: JSON.stringify({ template_id: document.getElementById("genTemplate").value, count: parseInt(document.getElementById("genCount").value, 10) || 3, save: false }) });
    previewedGenerated = res.items;
    document.getElementById("genPreviewWrap").style.display = "block";
    document.getElementById("genPreviewList").innerHTML = previewedGenerated.map((q, i) => `<div class="quiz-q-box" style="margin-bottom:8px;"><div class="btn-row" style="margin-bottom:4px;"><span class="badge b-indigo">${esc(q.subject)}</span><span class="badge b-amber">${esc(q.bncc_code)}</span></div><div style="font-weight:700;">${i + 1}. ${esc(q.stem)}</div><div style="font-size:0.82rem; color:var(--text-muted);">${q.options.map((o, idx) => `<strong>${letters[idx]})</strong> ${esc(o)}`).join(" | ")}</div><div style="font-size:0.8rem; color:var(--success); margin-top:4px;"><strong>Gabarito:</strong> ${esc(q.answer_text)} — ${esc(q.explanation)}</div></div>`).join("");
  });
  document.getElementById("btnSavePreviewedGen").addEventListener("click", async () => {
    for (const q of previewedGenerated) await api("/api/questions", { method: "POST", body: JSON.stringify(q) });
    const n = previewedGenerated.length; previewedGenerated = []; document.getElementById("genPreviewWrap").style.display = "none";
    await refreshTeacherPortal(); showToast(`${n} questões salvas!`);
  });
  document.getElementById("btnGenSaveNow").addEventListener("click", async () => {
    const res = await api("/api/generator/questions", { method: "POST", body: JSON.stringify({ template_id: document.getElementById("genTemplate").value, count: parseInt(document.getElementById("genCount").value, 10) || 3, save: true }) });
    document.getElementById("genPreviewWrap").style.display = "none";
    await refreshTeacherPortal(); showToast(`${res.items.length} questões inéditas salvas!`);
  });

  document.getElementById("nqType").addEventListener("change", (e) => { document.getElementById("nqOptsWrap").style.display = e.target.value === "MULTIPLA" ? "grid" : "none"; });
  document.getElementById("eqType").addEventListener("change", (e) => { document.getElementById("eqOptsWrap").style.display = e.target.value === "MULTIPLA" ? "grid" : "none"; });

  function openEditQuestion(q, draftIdx = null) {
    const locked = getLockedSubject();
    document.getElementById("eqId").value = draftIdx !== null ? "" : String(q.id || "");
    document.getElementById("eqDraftIndex").value = draftIdx !== null ? String(draftIdx) : "";
    document.getElementById("eqSubject").value = locked || q.subject;
    document.getElementById("eqSubject").disabled = Boolean(locked);
    document.getElementById("eqGrade").value = q.grade; document.getElementById("eqBncc").value = q.bncc_code;
    applyGradeLocks();
    document.getElementById("eqLevel").value = q.level; document.getElementById("eqType").value = q.qtype;
    document.getElementById("eqStem").value = q.stem;
    document.getElementById("eqA").value = (q.options && q.options[0]) || ""; document.getElementById("eqB").value = (q.options && q.options[1]) || "";
    document.getElementById("eqC").value = (q.options && q.options[2]) || ""; document.getElementById("eqD").value = (q.options && q.options[3]) || "";
    document.getElementById("eqCorrectIdx").value = q.correct_index !== null && q.correct_index !== undefined ? String(q.correct_index) : "0";
    document.getElementById("eqOptsWrap").style.display = q.qtype === "MULTIPLA" ? "grid" : "none";
    document.getElementById("eqAnswer").value = q.answer_text; document.getElementById("eqExplanation").value = q.explanation || "";
    document.getElementById("editQuestionModal").classList.add("open");
  }
  document.getElementById("btnCloseEditQuestion").addEventListener("click", () => document.getElementById("editQuestionModal").classList.remove("open"));
  document.getElementById("editQuestionForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const draftIdxStr = document.getElementById("eqDraftIndex").value;
    const qid = document.getElementById("eqId").value; const qtype = document.getElementById("eqType").value;
    const options = qtype === "MULTIPLA" ? [document.getElementById("eqA").value, document.getElementById("eqB").value, document.getElementById("eqC").value, document.getElementById("eqD").value].map((s) => s.trim()).filter(Boolean) : [];
    const payload = { subject: getLockedSubject() || document.getElementById("eqSubject").value, grade: document.getElementById("eqGrade").value, bncc_code: document.getElementById("eqBncc").value.trim() || "GERAL", level: document.getElementById("eqLevel").value, qtype, stem: document.getElementById("eqStem").value.trim(), options, correct_index: qtype === "MULTIPLA" ? parseInt(document.getElementById("eqCorrectIdx").value, 10) : null, answer_text: document.getElementById("eqAnswer").value.trim(), explanation: document.getElementById("eqExplanation").value.trim() };
    if (draftIdxStr !== "" && aiLatestResult && aiLatestResult.questions) {
      const idx = parseInt(draftIdxStr, 10);
      aiLatestResult.questions[idx] = { ...aiLatestResult.questions[idx], ...payload };
      document.getElementById("editQuestionModal").classList.remove("open");
      renderAiGeneratedQuestions();
      showToast("Questão gerada pela IA atualizada!");
      return;
    }
    await api(`/api/questions/${qid}`, { method: "PUT", body: JSON.stringify(payload) });
    document.getElementById("editQuestionModal").classList.remove("open");
    await refreshTeacherPortal(); showToast("Questão atualizada!");
  });

  async function loadBank() {
    allQuestionsCache = (await api("/api/questions")).items;
    renderManualPicker();
    const search = encodeURIComponent(document.getElementById("bankSearch").value.trim());
    const subj = getLockedSubject() || document.getElementById("bankFilterSubject").value;
    const grade = encodeURIComponent(document.getElementById("bankFilterGrade").value);
    const level = encodeURIComponent(document.getElementById("bankFilterLevel").value);
    const data = await api(`/api/questions?q=${search}&subject=${encodeURIComponent(subj)}&grade=${grade}&level=${level}`);
    document.getElementById("bankTotalLabel").textContent = String(data.items.length);
    const wrap = document.getElementById("bankList");
    wrap.innerHTML = "";
    data.items.forEach((q) => {
      const div = document.createElement("div");
      div.className = "quiz-q-box";
      div.innerHTML = `<div class="panel-header" style="margin-bottom:6px;"><div class="btn-row"><span class="badge b-indigo">${esc(q.subject)} • ${esc(q.grade)}</span><span class="badge b-amber">${esc(q.bncc_code)}</span><span class="badge b-green">${esc(q.level)}</span></div><div class="btn-row"><button type="button" class="btn btn-secondary btn-sm btn-eq">Editar</button><button type="button" class="btn btn-danger-outline btn-sm btn-dq">Excluir</button></div></div><div style="font-weight:700; margin-bottom:4px;">${esc(q.stem)}</div><div style="font-size:0.82rem; color:var(--text-muted);"><strong>Gabarito:</strong> ${esc(q.answer_text)}</div>`;
      div.querySelector(".btn-eq").addEventListener("click", () => openEditQuestion(q));
      div.querySelector(".btn-dq").addEventListener("click", () => askConfirm("Excluir esta questão?", async () => { await api(`/api/questions/${q.id}`, { method: "DELETE" }); await refreshTeacherPortal(); showToast("Questão removida."); }));
      wrap.appendChild(div);
    });
  }
  ["bankSearch", "bankFilterSubject", "bankFilterGrade", "bankFilterLevel"].forEach((id) => {
    document.getElementById(id).addEventListener("input", loadBank);
    document.getElementById(id).addEventListener("change", (e) => { if (id === "bankFilterSubject") setSubjectTheme(e.target.value); loadBank(); });
  });

  document.getElementById("newQuestionForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const qtype = document.getElementById("nqType").value;
    const options = qtype === "MULTIPLA" ? [document.getElementById("nqA").value, document.getElementById("nqB").value, document.getElementById("nqC").value, document.getElementById("nqD").value].map((s) => s.trim()).filter(Boolean) : [];
    await api("/api/questions", { method: "POST", body: JSON.stringify({ subject: getLockedSubject() || document.getElementById("nqSubject").value, grade: document.getElementById("nqGrade").value, bncc_code: document.getElementById("nqBncc").value.trim() || "GERAL", level: document.getElementById("nqLevel").value, qtype, stem: document.getElementById("nqStem").value.trim(), options, correct_index: qtype === "MULTIPLA" ? parseInt(document.getElementById("nqCorrectIdx").value, 10) : null, answer_text: document.getElementById("nqAnswer").value.trim(), explanation: document.getElementById("nqExplanation").value.trim() }) });
    e.target.reset(); if (getLockedSubject()) document.getElementById("nqSubject").value = getLockedSubject();
    applyGradeLocks();
    document.getElementById("nqOptsWrap").style.display = "grid";
    await refreshTeacherPortal(); showToast("Questão cadastrada!");
  });

  // Turmas, Radar BNCC, Chaves Docentes & Documentos A4
  function barTone(pct) { return pct >= 70 ? "good" : pct >= 50 ? "mid" : "low"; }
  function openSheetPreview(title, html) { currentSheetHtml = html; document.getElementById("sheetPreviewTitle").textContent = title; document.getElementById("sheetPreviewCanvas").innerHTML = html; document.getElementById("sheetPreviewModal").classList.add("open"); }
  document.getElementById("btnCloseSheetPreview").addEventListener("click", () => document.getElementById("sheetPreviewModal").classList.remove("open"));
  document.getElementById("btnPrintSheetNow").addEventListener("click", () => { document.getElementById("printArea").innerHTML = currentSheetHtml; window.print(); });

  async function openLessonPlanA4(contentId) {
    const plan = await api("/api/generator/lesson-plan", { method: "POST", body: JSON.stringify({ content_id: contentId, duration_min: 50 }) });
    const seqHtml = (plan.sequence || []).map((st) => `<div style="border:1px solid #cbd5e1; border-radius:6px; padding:10px 12px; margin-bottom:10px; background:#f8fafc;"><div style="font-weight:800; font-size:0.88rem; margin-bottom:4px;">${esc(st.stage)}</div><div style="font-size:0.84rem; white-space:pre-line;">${esc(st.activity)}</div></div>`).join("");
    openSheetPreview(`Plano de Aula A4 — ${plan.title}`, `<div class="a4-sheet"><div class="a4-head"><h3>${esc(plan.school_name)} — Plano de Aula BNCC (${esc(plan.bncc_code)})</h3><div class="a4-head-grid"><div><strong>Tema:</strong> ${esc(plan.title)}</div><div><strong>Disciplina/Série:</strong> ${esc(plan.subject)} – ${esc(plan.grade)}</div><div><strong>Professor(a):</strong> ${esc(plan.teacher_name)}</div><div><strong>Duração:</strong> ${plan.duration_min} min</div></div></div><h4 style="margin:8px 0 4px;">1. Objetivo</h4><p style="font-size:0.86rem; margin:0 0 10px;">${esc(plan.objective)}</p><h4 style="margin:8px 0 6px;">2. Sequência Didática</h4>${seqHtml}<h4 style="margin:8px 0 4px;">3. Recursos</h4><ul style="font-size:0.85rem; margin:0 0 10px; padding-left:18px;">${(plan.resources || []).map((r) => `<li>${esc(r)}</li>`).join("")}</ul><h4 style="margin:8px 0 4px;">4. Inclusão / Reforço</h4><p style="font-size:0.85rem; margin:0 0 10px;">${esc(plan.inclusion_note)}</p><h4 style="margin:8px 0 4px;">5. Avaliação</h4><p style="font-size:0.85rem; margin:0;">${esc(plan.assessment)}</p></div>`);
  }

  async function openBnccReinforcementSheet(bnccCode) {
    const data = await api(`/api/reinforcement-sheet?bncc=${encodeURIComponent(bnccCode)}`);
    const lessonsHtml = (data.lessons || []).map((l) => `<div style="border:1px solid #cbd5e1; border-radius:6px; padding:12px; margin-bottom:12px; background:#f8fafc;"><div style="font-weight:800; margin-bottom:6px;">Resumo: ${esc(l.title)}</div><div style="font-size:0.86rem; white-space:pre-line; margin-bottom:8px;">${esc(l.body)}</div>${l.worked_example ? `<div style="padding:8px 10px; background:#ecfdf5; border-left:3px solid #15803d; font-size:0.84rem; white-space:pre-line;">${esc(l.worked_example)}</div>` : ""}</div>`).join("") || "<p>Revise o tema com o professor e resolva os exercícios.</p>";
    const qsHtml = (data.questions || []).map((q, i) => `<div class="a4-item"><strong>${i + 1}. ${esc(q.stem)}</strong>${q.qtype === "MULTIPLA" && q.options.length ? `<div style="margin:5px 0 0 12px;">${q.options.map((o, j) => `<div>( &nbsp; ) <strong>${letters[j]})</strong> ${esc(o)}</div>`).join("")}</div>` : `<div class="a4-line"></div><div class="a4-line"></div>`}</div>`).join("");
    openSheetPreview(`Ficha de Reforço A4 — ${bnccCode}`, `<div class="a4-sheet"><div class="a4-head"><h3>${esc(activeSchoolName)} — Ficha de Reforço (${esc(bnccCode)})</h3><div class="a4-head-grid"><div><strong>Estudante:</strong> _______________________________</div><div><strong>Turma:</strong> ____________</div><div><strong>Habilidade:</strong> ${esc(bnccCode)}</div><div><strong>Data:</strong> ____/____/______</div></div></div>${lessonsHtml}<h4 style="margin:10px 0; border-bottom:1px solid #1e293b;">Atividades de Fixação</h4>${qsHtml}</div>`);
  }

  async function loadTeacherAnalytics() {
    const clVal = document.getElementById("tAnalyticsScope").value;
    const url = `/api/analytics${clVal && clVal !== "ALL" ? `?classroom_id=${clVal}` : ""}`;
    const a = await api(url);
    latestAnalytics = a;

    document.getElementById("tAnalyticsSubjects").innerHTML = a.by_subject.length
      ? a.by_subject.map((s) => `<div class="stat-row"><div class="stat-top"><strong>${esc(s.subject)}</strong><span class="badge ${s.accuracy_pct >= 70 ? "b-green" : s.accuracy_pct >= 50 ? "b-amber" : "b-red"}">${s.correct}/${s.answered} (${s.accuracy_pct}%)</span></div><div class="progress-track"><div class="progress-fill ${barTone(s.accuracy_pct)}" style="width:${s.accuracy_pct}%;"></div></div></div>`).join("")
      : '<p style="color:var(--text-muted); margin:0;">Corrija uma prova na aba "3. Corrigir Turma" para alimentar o Radar BNCC.</p>';

    const bWrap = document.getElementById("tAnalyticsBncc");
    bWrap.innerHTML = "";
    if (!a.by_bncc.length) { bWrap.innerHTML = '<p style="color:var(--text-muted); margin:0;">Nenhuma habilidade avaliada ainda.</p>'; }
    else {
      a.by_bncc.forEach((b) => {
        const div = document.createElement("div");
        div.className = "stat-row";
        div.innerHTML = `<div class="stat-top"><div><span class="badge b-amber">${esc(b.bncc_code)}</span><strong style="margin-left:6px;">${esc(b.subject)}</strong> <span style="font-size:0.8rem; color:var(--text-muted);">${b.correct}/${b.answered}</span></div><div class="btn-row"><span class="badge ${b.accuracy_pct >= 70 ? "b-green" : b.accuracy_pct >= 50 ? "b-amber" : "b-red"}">${esc(b.status)} (${b.accuracy_pct}%)</span><button type="button" class="btn btn-primary btn-sm">Ficha de Reforço A4</button></div></div><div class="progress-track"><div class="progress-fill ${barTone(b.accuracy_pct)}" style="width:${b.accuracy_pct}%;"></div></div>`;
        div.querySelector("button").addEventListener("click", () => openBnccReinforcementSheet(b.bncc_code));
        bWrap.appendChild(div);
      });
    }

    const tbody = document.getElementById("studentsSummaryBody");
    tbody.innerHTML = "";
    (a.students_summary || []).forEach((st) => {
      const tr = document.createElement("tr");
      const ini = (st.display_name || "E").split(/\s+/).map((p) => p[0]).join("").slice(0, 2).toUpperCase();
      tr.innerHTML = `<td><span class="avatar-dot" style="background:${esc(st.avatar_color || "#4f46e5")};">${esc(ini)}</span><strong>${esc(st.display_name)}</strong> <span style="font-size:0.75rem; color:var(--text-muted);">(Registro #${st.id})</span></td><td>${esc(st.classroom_name || "—")}</td><td>${st.completed_contents}/${st.total_contents}</td><td>${st.attempts_count}</td><td><span class="badge ${st.accuracy_pct >= 70 ? "b-green" : st.accuracy_pct >= 50 ? "b-amber" : "b-indigo"}">${st.accuracy_pct}%</span></td><td><strong>${st.xp} XP</strong> • ${esc(st.level_name)}</td><td><button type="button" class="btn btn-danger-outline btn-sm">Excluir</button></td>`;
      tr.querySelector("button").addEventListener("click", () => askConfirm(`Excluir "${st.display_name}"?`, async () => { await api(`/api/students/${st.id}`, { method: "DELETE" }); await refreshTeacherPortal(); showToast("Estudante removido."); }));
      tbody.appendChild(tr);
    });
  }
  document.getElementById("tAnalyticsScope").addEventListener("change", loadTeacherAnalytics);

  document.getElementById("newClassroomForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/classrooms", { method: "POST", body: JSON.stringify({ name: document.getElementById("clName").value.trim(), grade: document.getElementById("clGrade").value, shift: document.getElementById("clShift").value }) });
    e.target.reset(); applyGradeLocks(); await refreshTeacherPortal(); showToast("Turma criada!");
  });
  document.getElementById("newStudentForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const cols = ["#4f46e5", "#0ea5e9", "#10b981", "#f59e0b", "#ec4899"];
    await api("/api/students", { method: "POST", body: JSON.stringify({ display_name: document.getElementById("stName").value.trim(), classroom_id: parseInt(document.getElementById("stClassroom").value, 10) || 1, access_code: "", avatar_color: cols[studentsCache.length % cols.length] }) });
    e.target.reset(); await refreshTeacherPortal(); showToast("Estudante cadastrado!");
  });

  async function loadTeachersAdmin() {
    if (!activeTeacher || activeTeacher.role !== "COORD") return;
    teachersCache = (await api("/api/teachers")).items;
    const tbody = document.getElementById("teachersAdminBody");
    tbody.innerHTML = "";
    teachersCache.forEach((t) => {
      const tr = document.createElement("tr");
      const gLabel = t.role === "COORD" ? "Todos os Anos" : formatGradesLabel(t.assigned_grades);
      tr.innerHTML = `<td><strong>${esc(t.name)}</strong></td><td><span class="badge ${t.subject === "ALL" ? "b-green" : "b-indigo"}">${esc(t.subject === "ALL" ? "Todas" : t.subject)}</span></td><td><span class="badge b-amber">${esc(gLabel)}</span></td><td><span class="badge b-green">Configurada · não exibida</span></td><td>${t.role === "COORD" ? "Coordenação" : "Docente"}</td><td><button type="button" class="btn btn-danger-outline btn-sm" ${t.role === "COORD" && teachersCache.filter((x) => x.role === "COORD").length <= 1 ? "disabled" : ""}>Revogar</button></td>`;
      tr.querySelector("button").addEventListener("click", () => askConfirm(`Revogar chave de "${t.name}"?`, async () => { await api(`/api/teachers/${t.id}`, { method: "DELETE" }); await loadTeachersAdmin(); showToast("Chave revogada."); }));
      tbody.appendChild(tr);
    });
  }
  document.getElementById("newTeacherForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const subjVal = document.getElementById("tSubject").value;
      const gradesVal = document.getElementById("tGrades").value;
      const assignedGrades = subjVal === "ALL" || gradesVal === "ALL" ? ["ALL"] : gradesVal.split(",").map((s) => s.trim()).filter(Boolean);
      await api("/api/teachers", { method: "POST", body: JSON.stringify({ name: document.getElementById("tName").value.trim(), subject: subjVal, assigned_grades: assignedGrades, access_key: document.getElementById("tKey").value.trim() }) });
      e.target.reset(); await loadTeachersAdmin(); showToast("Usuário criado. Entregue a chave informada ao professor; ela não será exibida novamente.");
    } catch (err) { showToast(err.message); }
  });

  document.getElementById("btnExportReportCsv").addEventListener("click", () => {
    const rows = (latestAnalytics && latestAnalytics.students_summary) || [];
    const lines = ["Estudante;Registro;Turma;Aulas;Avaliacoes;Acerto_Pct;XP;Nivel"].concat(rows.map((s) => [s.display_name, s.id, s.classroom_name, `${s.completed_contents}/${s.total_contents}`, s.attempts_count, s.accuracy_pct, s.xp, s.level_name].map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(";")));
    const blob = new Blob(["\uFEFF" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const u = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = u; a.download = `boletim_educa_${new Date().toISOString().slice(0, 10)}.csv`; a.click(); URL.revokeObjectURL(u);
    showToast("Boletim CSV exportado!");
  });
  document.getElementById("btnPreviewClassReport").addEventListener("click", () => {
    const a = latestAnalytics || { students_summary: [], by_bncc: [], overall_accuracy_pct: 0 };
    const rowsHtml = (a.students_summary || []).map((s) => `<tr><td style="padding:6px; border:1px solid #cbd5e1;">${esc(s.display_name)}</td><td style="padding:6px; border:1px solid #cbd5e1;">${esc(s.classroom_name)}</td><td style="padding:6px; border:1px solid #cbd5e1;">${s.completed_contents}/${s.total_contents}</td><td style="padding:6px; border:1px solid #cbd5e1;">${s.attempts_count}</td><td style="padding:6px; border:1px solid #cbd5e1;"><strong>${s.accuracy_pct}%</strong></td></tr>`).join("");
    openSheetPreview("Relatório Pedagógico da Turma (A4)", `<div class="a4-sheet"><div class="a4-head"><h3>${esc(activeSchoolName)} — Relatório Pedagógico (${esc(getLockedSubject() || "Todas as Disciplinas")})</h3><div class="a4-head-grid"><div><strong>Data:</strong> ${new Date().toLocaleDateString("pt-BR")}</div><div><strong>Acerto Médio:</strong> ${a.overall_accuracy_pct}%</div></div></div><table style="width:100%; border-collapse:collapse; font-size:0.84rem;"><thead><tr style="background:#f1f5f9;"><th style="padding:6px; border:1px solid #cbd5e1;">Estudante</th><th style="padding:6px; border:1px solid #cbd5e1;">Turma</th><th style="padding:6px; border:1px solid #cbd5e1;">Aulas</th><th style="padding:6px; border:1px solid #cbd5e1;">Avaliações</th><th style="padding:6px; border:1px solid #cbd5e1;">Acerto</th></tr></thead><tbody>${rowsHtml}</tbody></table></div>`);
  });

  document.getElementById("btnExportBackup").addEventListener("click", async () => {
    const data = await api("/api/backup");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const u = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = u; a.download = `educa_v6_backup_${new Date().toISOString().slice(0, 10)}.json`; a.click(); URL.revokeObjectURL(u);
    showToast("Backup exportado!");
  });
  const impFile = document.getElementById("importBackupFile");
  document.getElementById("btnImportBackup").addEventListener("click", () => impFile.click());
  impFile.addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { const parsed = JSON.parse(await f.text()); askConfirm("Restaurar backup substituirá os dados atuais. Continuar?", async () => { await api("/api/backup/restore", { method: "POST", body: JSON.stringify(parsed) }); await refreshTeacherPortal(); showToast("Backup restaurado!"); }); }
    catch (err) { showToast("JSON inválido."); } finally { impFile.value = ""; }
  });

  async function loadSchoolSettings() {
    const settings = await api("/api/settings");
    activeSchoolName = settings.school_name || "Minha escola";
    const schoolInput = document.getElementById("exSchool");
    if (schoolInput && (!schoolInput.value.trim() || schoolInput.value === "Minha escola")) {
      schoolInput.value = activeSchoolName;
    }
  }

  async function refreshTeacherPortal() {
    await loadSchoolSettings();
    await Promise.all([loadAiConfig(), loadClassroomsTeacher(), loadGeneratorTemplates(), loadLessonPresets(), loadTeachersAdmin()]);
    await Promise.all([loadTeacherDashboard(), loadTeacherLessons(), loadExams(), loadBank(), loadTeacherAnalytics()]);
    await loadGraderQueue(true);
  }

  // =========================================================================
  // PORTAL DO ESTUDANTE — AULAS, BARALHO 3D, SIMULADO & MEU PROGRESSO
  // =========================================================================
  async function loadStudentDashboardAndLessons() {
    const d = await api(`/api/dashboard?student_id=${activeStudentId}`);
    const pct = d.contents_count ? Math.round(((d.completed_contents || 0) / d.contents_count) * 100) : 0;
    document.getElementById("sKpiCompleted").textContent = `${d.completed_contents || 0}/${d.contents_count}`;
    document.getElementById("sKpiPctSub").textContent = `${pct}% da trilha completa`;
    document.getElementById("sKpiXp").textContent = `${d.xp || 0} XP`;
    document.getElementById("sKpiLevelSub").textContent = `Nível: ${d.level_name || "Explorador"}`;
    document.getElementById("sKpiAvg").textContent = `${d.avg_score_pct}%`;
    document.getElementById("sKpiAttemptsSub").textContent = `${d.attempts_count} simulado(s)`;
    document.getElementById("sTrackText").textContent = `${d.completed_contents || 0} de ${d.contents_count} aulas concluídas (${pct}%)`;
    document.getElementById("sTrackBar").style.width = `${pct}%`;
    document.getElementById("sXpBadge").textContent = `${d.xp || 0} XP • ${d.level_name || "Explorador"}`;

    const hist = document.getElementById("studentAttemptsHistory");
    hist.innerHTML = d.recent_attempts.length
      ? d.recent_attempts.map((a) => `<div style="display:flex; justify-content:space-between; align-items:center; padding:10px 12px; border:1px solid var(--border); border-radius:10px; margin-bottom:8px; background:var(--surface-solid);"><div><strong>${esc(a.subject)}</strong> • ${esc(a.grade)}</div><span class="badge ${a.score_pct >= 70 ? "b-green" : a.score_pct >= 50 ? "b-amber" : "b-red"}">${a.correct_answers}/${a.total_questions} (${a.score_pct}%)</span></div>`).join("")
      : '<p style="color:var(--text-muted); margin:0;">Nenhum simulado feito ainda. Comece acima!</p>';

    const q = encodeURIComponent(document.getElementById("sFilterSearch").value.trim());
    const subj = document.getElementById("sFilterSubject").value;
    const stFilter = document.getElementById("sFilterStatus").value;
    setSubjectTheme(subj);
    let items = (await api(`/api/contents?q=${q}&subject=${encodeURIComponent(subj)}&student_id=${activeStudentId}`)).items;
    contentsCache = items;
    if (stFilter === "COMPLETED") items = items.filter((c) => c.completed);
    if (stFilter === "PENDING") items = items.filter((c) => !c.completed);

    const grid = document.getElementById("studentContentsGrid");
    grid.innerHTML = "";
    if (!items.length) { grid.innerHTML = '<p style="color:var(--text-muted);">Nenhuma aula para este filtro.</p>'; return; }
    items.forEach((c) => {
      const card = document.createElement("div");
      card.className = `lesson-card tilt-3d${c.completed ? " completed" : ""}`;
      card.innerHTML = `
        <div>
          <div class="btn-row" style="margin-bottom:6px; transform:translateZ(12px);">
            <span class="badge b-indigo">${esc(c.subject)} • ${esc(c.grade)}</span>
            <span class="badge b-amber">${esc(c.bncc_code)}</span>
            ${c.completed ? '<span class="badge b-green">Concluída ✓</span>' : ""}
          </div>
          <h3>${esc(c.title)}</h3>
          <p>${esc(c.summary)}</p>
        </div>
        <div class="btn-row" style="justify-content:space-between; transform:translateZ(14px);">
          <span style="font-size:0.75rem; color:var(--text-muted);">${(c.flashcards || []).length} flashcard(s)</span>
          <button type="button" class="btn btn-primary btn-sm">Estudar Aula</button>
        </div>
      `;
      card.querySelector("button").addEventListener("click", () => openLesson(c));
      attach3DTilt(card);
      grid.appendChild(card);
    });
  }
  ["sFilterSearch", "sFilterSubject", "sFilterStatus"].forEach((id) => {
    document.getElementById(id).addEventListener("input", loadStudentDashboardAndLessons);
    document.getElementById(id).addEventListener("change", loadStudentDashboardAndLessons);
  });

  async function loadStudentProgress() {
    const a = await api(`/api/analytics?student_id=${activeStudentId}`);
    document.getElementById("sProgressLevelBadge").textContent = `${a.level_name} • ${a.xp} XP`;
    document.getElementById("sAnalyticsSubjects").innerHTML = a.by_subject.length
      ? a.by_subject.map((s) => `<div class="stat-row"><div class="stat-top"><strong>${esc(s.subject)}</strong><span class="badge ${s.accuracy_pct >= 70 ? "b-green" : "b-amber"}">${s.correct}/${s.answered} (${s.accuracy_pct}%)</span></div><div class="progress-track"><div class="progress-fill ${barTone(s.accuracy_pct)}" style="width:${s.accuracy_pct}%;"></div></div></div>`).join("")
      : '<p style="color:var(--text-muted); margin:0;">Faça seu primeiro simulado para ver seu progresso por matéria!</p>';

    const bWrap = document.getElementById("sAnalyticsBncc");
    bWrap.innerHTML = "";
    if (!a.by_bncc.length) { bWrap.innerHTML = '<p style="color:var(--text-muted); margin:0;">Nenhuma habilidade avaliada ainda.</p>'; }
    else {
      a.by_bncc.forEach((b) => {
        const div = document.createElement("div");
        div.className = "stat-row";
        div.innerHTML = `<div class="stat-top"><div><span class="badge b-amber">${esc(b.bncc_code)}</span><strong style="margin-left:6px;">${esc(b.subject)}</strong></div><div class="btn-row"><span class="badge ${b.accuracy_pct >= 70 ? "b-green" : "b-red"}">${esc(b.status)} (${b.accuracy_pct}%)</span><button type="button" class="btn btn-primary btn-sm">Praticar Reforço</button></div></div><div class="progress-track"><div class="progress-fill ${barTone(b.accuracy_pct)}" style="width:${b.accuracy_pct}%;"></div></div>`;
        div.querySelector("button").addEventListener("click", async () => { switchView("viewQuiz"); await startQuiz({ subject: b.subject, bncc: b.bncc_code }); });
        bWrap.appendChild(div);
      });
    }
  }

  // Leitor de Aula & Baralho 3D (compartilhados respeitando role)
  function updateLessonCompleteBtn(done) {
    const b = document.getElementById("btnToggleCompleteLesson");
    b.textContent = done ? "Aula Concluída ✓ (Desmarcar)" : "Concluir Aula (+25 XP)";
    b.className = done ? "btn btn-secondary btn-sm" : "btn btn-success btn-sm";
  }

  function openLesson(c) {
    activeLesson = c;
    if (c.scene_3d && c.scene_3d.preset) {
      applyContent3DScene(c.scene_3d, true);
    } else {
      setSubjectTheme(c.subject);
    }
    document.getElementById("lessonBadges").innerHTML = `<span class="badge b-indigo">${esc(c.subject)} • ${esc(c.grade)}</span><span class="badge b-amber">${esc(c.bncc_code)}</span>${c.scene_3d ? `<span class="badge b-green">🎬 ${esc(c.scene_3d.title)}</span>` : ""}`;
    document.getElementById("lessonTitle").textContent = c.title;
    document.getElementById("lessonBody").textContent = c.body;
    const exBox = document.getElementById("lessonExampleBox");
    if (c.worked_example) { exBox.style.display = "block"; exBox.textContent = c.worked_example; } else { exBox.style.display = "none"; }
    updateLessonCompleteBtn(Boolean(c.completed));

    const fcWrap = document.getElementById("lessonFlashcards");
    fcWrap.innerHTML = "";
    (c.flashcards || []).forEach((fc) => {
      const div = document.createElement("div"); div.className = "flashcard"; let flipped = false;
      const render = () => { div.classList.toggle("flipped", flipped); div.innerHTML = `<div class="flashcard-tag">${flipped ? "Resposta" : "Pergunta (clique p/ virar)"}</div><div style="margin-top:4px; font-weight:600;">${esc(flipped ? fc.a : fc.q)}</div>`; };
      render(); div.addEventListener("click", () => { flipped = !flipped; render(); }); fcWrap.appendChild(div);
    });
    document.getElementById("lessonModal").classList.add("open");
  }
  document.getElementById("btnCloseLesson").addEventListener("click", () => { document.getElementById("lessonModal").classList.remove("open"); setSubjectTheme(portalMode === "teacher" ? (getLockedSubject() || document.getElementById("tFilterSubject").value) : document.getElementById("sFilterSubject").value); });
  document.getElementById("btnLessonPlanA4").addEventListener("click", () => { if (!activeLesson) return; document.getElementById("lessonModal").classList.remove("open"); openLessonPlanA4(activeLesson.id); });
  document.getElementById("btnEditLesson").addEventListener("click", () => { if (!activeLesson) return; document.getElementById("lessonModal").classList.remove("open"); openContentEditor(activeLesson, false); });
  document.getElementById("btnDeleteLesson").addEventListener("click", () => { if (!activeLesson) return; const id = activeLesson.id; askConfirm(`Excluir "${activeLesson.title}"?`, async () => { await api(`/api/contents/${id}`, { method: "DELETE" }); document.getElementById("lessonModal").classList.remove("open"); await refreshTeacherPortal(); showToast("Aula excluída."); }); });
  document.getElementById("btnToggleCompleteLesson").addEventListener("click", async () => {
    if (!activeLesson) return;
    const res = await api(`/api/contents/${activeLesson.id}/complete`, { method: "POST", body: JSON.stringify({ student_id: activeStudentId, completed: !activeLesson.completed }) });
    activeLesson.completed = res.completed; updateLessonCompleteBtn(res.completed);
    await refreshStudentPortal(); showToast(res.completed ? `Aula concluída! +25 XP (${res.xp} XP)` : "Aula desmarcada.");
  });
  document.getElementById("btnPracticeFromLesson").addEventListener("click", async () => { if (!activeLesson) return; document.getElementById("lessonModal").classList.remove("open"); switchView("viewQuiz"); await startQuiz({ subject: activeLesson.subject, bncc: activeLesson.bncc_code }); });

  // Baralho 3D
  function renderDeckCard() {
    const cEl = document.getElementById("deckCard3d"), ctrl = document.getElementById("deckControls");
    document.getElementById("deckProgressFill").style.width = `${deckTotal ? Math.round((deckMastered / deckTotal) * 100) : 100}%`;
    if (!deckQueue.length) {
      document.getElementById("deckMetaBadge").textContent = "Concluído!";
      document.getElementById("deckCounter").textContent = `${deckMastered}/${deckTotal}`;
      document.getElementById("deckFrontText").textContent = `Parabéns! Você dominou todos os ${deckTotal} flashcards!`;
      cEl.classList.remove("flipped"); ctrl.style.display = "none"; return;
    }
    const curr = deckQueue[0]; setSubjectTheme(curr.subject); ctrl.style.display = "flex";
    document.getElementById("deckMetaBadge").textContent = `${curr.subject} • ${curr.bncc_code}`;
    document.getElementById("deckCounter").textContent = `Restam ${deckQueue.length} • Dominados: ${deckMastered}/${deckTotal}`;
    document.getElementById("deckFrontText").textContent = curr.q; document.getElementById("deckBackText").textContent = curr.a;
    cEl.classList.toggle("flipped", deckFlipped);
  }
  document.getElementById("btnStartDeck").addEventListener("click", () => {
    const cards = []; contentsCache.forEach((c) => (c.flashcards || []).forEach((fc) => cards.push({ subject: c.subject, bncc_code: c.bncc_code, q: fc.q, a: fc.a })));
    if (!cards.length) { showToast("Sem flashcards neste filtro."); return; }
    deckQueue = cards.sort(() => Math.random() - 0.5); deckTotal = deckQueue.length; deckMastered = 0; deckFlipped = false;
    renderDeckCard(); document.getElementById("deckModal").classList.add("open");
  });
  document.getElementById("deckCard3d").addEventListener("click", () => { if (!deckQueue.length) return; deckFlipped = !deckFlipped; document.getElementById("deckCard3d").classList.toggle("flipped", deckFlipped); });
  document.getElementById("btnDeckKnow").addEventListener("click", () => { if (!deckQueue.length) return; deckQueue.shift(); deckMastered += 1; deckFlipped = false; renderDeckCard(); });
  document.getElementById("btnDeckReview").addEventListener("click", () => { if (!deckQueue.length) return; deckQueue.push(deckQueue.shift()); deckFlipped = false; renderDeckCard(); });
  document.getElementById("btnCloseDeck").addEventListener("click", () => { document.getElementById("deckModal").classList.remove("open"); setSubjectTheme(document.getElementById("sFilterSubject").value); });

  // Simulado Estudante
  function stopQuizTimer() { if (quizTimerHandle) { clearInterval(quizTimerHandle); quizTimerHandle = null; } }
  function updateQuizProgress() {
    const total = currentQuizQuestions.length;
    const ans = currentQuizQuestions.filter((q) => document.querySelector(`input[name="quiz_q_${q.id}"]:checked`)).length;
    document.getElementById("quizProgressBadge").textContent = `${ans}/${total}`;
    document.getElementById("quizProgressBarFill").style.width = `${total ? Math.round((ans / total) * 100) : 0}%`;
  }
  async function startQuiz(override = {}) {
    stopQuizTimer();
    const subject = override.subject || document.getElementById("quizSubject").value;
    const count = parseInt(document.getElementById("quizCount").value, 10) || 5;
    setSubjectTheme(subject);
    let items = [];
    if (override.questionIds && override.questionIds.length) {
      const setIds = new Set(override.questionIds);
      items = (await api("/api/questions?qtype=MULTIPLA")).items.filter((q) => setIds.has(q.id));
    } else {
      let url = `/api/questions?qtype=MULTIPLA&subject=${encodeURIComponent(subject)}`;
      if (override.bncc) url += `&bncc=${encodeURIComponent(override.bncc)}`;
      items = (await api(url)).items;
    }
    if (!items.length) { showToast("Nenhuma questão encontrada para este filtro."); return; }
    const shuf = [...items].sort(() => Math.random() - 0.5).slice(0, count);
    currentQuizQuestions = shuf; quizStartMs = Date.now();
    document.getElementById("quizStageTitle").textContent = override.title || "Simulado em Andamento";
    document.getElementById("quizTimerBadge").textContent = "00:00";
    quizTimerHandle = setInterval(() => { document.getElementById("quizTimerBadge").textContent = formatDuration((Date.now() - quizStartMs) / 1000); }, 1000);
    document.getElementById("quizResultPanel").style.display = "none";
    document.getElementById("quizStagePanel").style.display = "block";
    const wrap = document.getElementById("quizQuestionsContainer"); wrap.innerHTML = "";
    shuf.forEach((q, i) => {
      const box = document.createElement("div"); box.className = "quiz-q-box";
      box.innerHTML = `<div class="btn-row" style="margin-bottom:6px;"><span class="badge b-indigo">${esc(q.subject)}</span><span class="badge b-amber">${esc(q.bncc_code)}</span></div><div style="font-weight:700;">${i + 1}. ${esc(q.stem)}</div>`;
      (q.options || []).forEach((opt, j) => {
        const lbl = document.createElement("label"); lbl.className = "quiz-opt";
        const r = document.createElement("input"); r.type = "radio"; r.id = `quiz_q_${q.id}_${j}`; r.name = `quiz_q_${q.id}`; r.value = String(j);
        r.addEventListener("change", updateQuizProgress);
        lbl.append(r, document.createTextNode(`${letters[j]}) ${opt}`)); box.appendChild(lbl);
      });
      wrap.appendChild(box);
    });
    updateQuizProgress();
  }
  document.getElementById("btnStartQuiz").addEventListener("click", () => startQuiz());
  document.getElementById("btnRetryQuiz").addEventListener("click", () => startQuiz());
  document.getElementById("btnCancelQuiz").addEventListener("click", () => { stopQuizTimer(); document.getElementById("quizStagePanel").style.display = "none"; });
  document.getElementById("btnStartReviewQuiz").addEventListener("click", async () => {
    const ana = await api(`/api/analytics?student_id=${activeStudentId}`);
    if (!ana.weak_question_ids.length) { showToast("Sem erros registrados ainda!"); return; }
    await startQuiz({ questionIds: ana.weak_question_ids, title: "Revisão dos Meus Erros" });
  });
  document.getElementById("btnSubmitQuiz").addEventListener("click", async () => {
    if (!currentQuizQuestions.length) return;
    stopQuizTimer();
    const dur = Math.max(1, Math.round((Date.now() - quizStartMs) / 1000));
    const answers = currentQuizQuestions.map((q) => { const c = document.querySelector(`input[name="quiz_q_${q.id}"]:checked`); return { question_id: q.id, selected_index: c ? parseInt(c.value, 10) : null }; });
    const res = await api("/api/quiz/submit", { method: "POST", body: JSON.stringify({ student_id: activeStudentId, subject: document.getElementById("quizSubject").value === "ALL" ? "Multidisciplinar" : document.getElementById("quizSubject").value, grade: "5º Ano", duration_sec: dur, answers }) });
    document.getElementById("quizStagePanel").style.display = "none";
    document.getElementById("quizResultPanel").style.display = "block";
    document.getElementById("quizTimeResult").textContent = `Tempo: ${formatDuration(res.duration_sec)}`;
    document.getElementById("quizScoreBadge").textContent = `${res.correct_answers}/${res.total_questions} (${res.score_pct}%) • +${res.correct_answers * 10} XP`;
    document.getElementById("quizResultDetails").innerHTML = res.details.map((d, i) => `<div class="quiz-q-box" style="border-left:5px solid ${d.is_correct ? "var(--success)" : "var(--danger)"};"><div style="font-weight:700;">${i + 1}. ${esc(d.stem)}</div><div style="font-size:0.86rem; margin-top:4px;"><span class="badge ${d.is_correct ? "b-green" : "b-red"}">${d.is_correct ? "Acertou!" : "Revisar"}</span> &nbsp;<strong>Gabarito:</strong> ${esc(d.answer_text)}</div>${d.explanation ? `<div style="font-size:0.84rem; color:var(--text-muted); margin-top:4px;">${esc(d.explanation)}</div>` : ""}</div>`).join("");
    await refreshStudentPortal();
    showToast(`Simulado corrigido: ${res.score_pct}%!`);
  });

  async function refreshStudentPortal() {
    await Promise.all([loadStudentDashboardAndLessons(), loadStudentProgress()]);
  }

  // Tema, Modais, Spotlight e Bootstrap
  const themeBtn = document.getElementById("btnTheme");
  function setTheme(t) { const d = t === "dark"; document.body.classList.toggle("dark-theme", d); themeBtn.textContent = d ? "Modo Claro" : "Modo Escuro"; }
  try { setTheme(localStorage.getItem("educa_app_theme") || "dark"); } catch (e) {}
  themeBtn.addEventListener("click", () => { const n = document.body.classList.contains("dark-theme") ? "light" : "dark"; setTheme(n); try { localStorage.setItem("educa_app_theme", n); } catch (e) {} });

  ALL_MODALS.forEach((id) => { const el = document.getElementById(id); el.addEventListener("click", (e) => { if (e.target === el) el.classList.remove("open"); }); });
  window.addEventListener("keydown", (e) => { if (e.key === "Escape") ALL_MODALS.forEach((id) => document.getElementById(id).classList.remove("open")); });

  let raf = null;
  window.addEventListener("mousemove", (e) => { if (raf) return; raf = requestAnimationFrame(() => { document.documentElement.style.setProperty("--mx", `${e.clientX}px`); document.documentElement.style.setProperty("--my", `${e.clientY}px`); raf = null; }); }, { passive: true });
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

  async function bootstrap() {
    init3DCanvas();
    document.querySelectorAll(".tilt-3d").forEach(attach3DTilt);
    await loadGateData();
    try {
      const me = await api("/api/auth/me");
      if (me.teacher) { await enterTeacherPortal(me.teacher); return; }
    } catch (e) {
      // Sessão ausente ou expirada: permanece na tela de login.
    }
    try { localStorage.removeItem("educa_v6_token"); localStorage.removeItem("educa_v6_portal"); localStorage.removeItem("educa_v6_student"); } catch (e) {}
    showPortalGate();
  }

  bootstrap().catch((err) => showToast(err.message));
})();
