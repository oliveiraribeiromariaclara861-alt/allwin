/* ALL WIN STUDIO: interface do iPhone. Sem dependências, sem build. */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const STAGES = ["Lendo os arquivos", "Estudando a referência", "Ouvindo sua fala",
    "Desenhando a edição", "Montando os cortes", "Cor, legenda e som"];

  const state = {
    token: localStorage.getItem("aw_token") || "",
    uploads: { original: null, reference: null },
    jobId: localStorage.getItem("aw_job") || "",
    poll: null,
  };

  // ---------- rede ----------
  async function api(path, opts = {}) {
    const headers = Object.assign({}, opts.headers || {});
    if (state.token) headers.Authorization = "Bearer " + state.token;
    if (opts.json !== undefined) {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.json);
    }
    const res = await fetch(path, { ...opts, headers });
    if (res.status === 401 && path !== "/api/login") {
      logout();
      throw new Error("Sessão expirada. Entre de novo.");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || "Algo não saiu como esperado.");
    return data;
  }
  const withToken = (url) => url + (url.includes("?") ? "&" : "?") + "t=" + encodeURIComponent(state.token);

  // ---------- telas ----------
  function show(id) {
    $$(".screen").forEach((s) => s.classList.toggle("hidden", s.id !== id));
    $("#historyBtn").classList.toggle("hidden", id === "login" || id === "history");
    window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
  }
  function logout() {
    state.token = "";
    localStorage.removeItem("aw_token");
    show("login");
  }

  // ---------- entrada ----------
  $("#loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("#loginError").textContent = "";
    try {
      const { token } = await api("/api/login", { method: "POST", json: { code: $("#code").value } });
      state.token = token;
      localStorage.setItem("aw_token", token);
      boot();
    } catch (err) {
      $("#loginError").textContent = err.message;
    }
  });

  // ---------- envio ----------
  const fmtSize = (b) => (b > 1e9 ? (b / 1e9).toFixed(1) + " GB" : Math.max(1, Math.round(b / 1e6)) + " MB");
  const fmtTime = (s) => {
    s = Math.round(s || 0);
    return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  };

  $$(".drop").forEach((card) => {
    const kind = card.dataset.kind;
    const input = $("input[type=file]", card);
    input.addEventListener("change", () => input.files[0] && sendFile(card, kind, input.files[0]));
    $(".change", card).addEventListener("click", () => input.click());
  });

  async function sendFile(card, kind, file) {
    state.uploads[kind] = null;
    refreshStart();
    const token = Symbol(kind);
    card._token = token;
    $(".pick", card).classList.add("hidden");
    $(".file", card).classList.remove("hidden");
    card.classList.remove("done");
    const video = $("video", card);
    if (video.src) URL.revokeObjectURL(video.src);
    video.src = URL.createObjectURL(file);
    $(".file-name", card).textContent = file.name || "vídeo";
    const meta = $(".file-meta", card);
    const bar = $(".bar i", card);
    bar.style.width = "0%";
    meta.textContent = "Preparando envio…";
    try {
      const up = await api("/api/uploads", { method: "POST", json: { filename: file.name || "video.mov", size: file.size } });
      const total = Math.ceil(file.size / up.chunk_size);
      for (let i = 0; i < total; i++) {
        if (card._token !== token) return; // trocaram o arquivo no meio do caminho
        const blob = file.slice(i * up.chunk_size, Math.min(file.size, (i + 1) * up.chunk_size));
        await putChunk(up.upload_id, i, blob);
        const pct = Math.round(((i + 1) / total) * 100);
        bar.style.width = pct + "%";
        meta.textContent = `Enviando ${pct}% de ${fmtSize(file.size)}`;
      }
      meta.textContent = "Conferindo o vídeo…";
      const info = await api(`/api/uploads/${up.upload_id}/complete`, { method: "POST" });
      if (card._token !== token) return;
      state.uploads[kind] = up.upload_id;
      card.classList.add("done");
      meta.textContent = `${fmtTime(info.duration)} · ${info.width}×${info.height} · enviado`;
    } catch (err) {
      if (card._token !== token) return;
      meta.textContent = err.message + " Toque em Trocar para tentar de novo.";
      bar.style.width = "0%";
    }
    refreshStart();
  }

  async function putChunk(id, index, blob) {
    let wait = 1000;
    for (let attempt = 0; attempt < 5; attempt++) {
      try {
        const res = await fetch(`/api/uploads/${id}/${index}`, {
          method: "PUT", body: blob,
          headers: { Authorization: "Bearer " + state.token, "Content-Type": "application/octet-stream" },
        });
        if (res.ok) return;
        if (res.status === 401) { logout(); throw new Error("Sessão expirada."); }
        if (res.status < 500) throw new Error((await res.json().catch(() => ({}))).detail || "Falha no envio.");
      } catch (err) {
        if (attempt === 4 || /Sessão/.test(err.message)) throw err;
      }
      await new Promise((r) => setTimeout(r, wait));
      wait *= 2;
    }
    throw new Error("A conexão oscilou demais.");
  }

  function refreshStart() {
    const ready = state.uploads.original && state.uploads.reference;
    $("#startBtn").disabled = !ready;
    $("#startHint").textContent = ready
      ? "Tudo certo. Pode iniciar."
      : "Envie os dois vídeos para liberar a edição. Mantenha a tela aberta durante o envio.";
  }

  // ---------- instruções ----------
  $$(".chip").forEach((chip) => chip.addEventListener("click", () => {
    const ta = $("#instructions");
    const txt = chip.textContent;
    const parts = ta.value.split(",").map((s) => s.trim()).filter(Boolean);
    const i = parts.indexOf(txt);
    if (i >= 0) parts.splice(i, 1); else parts.push(txt);
    ta.value = parts.join(", ");
    chip.classList.toggle("on", i < 0);
  }));

  // ---------- edição ----------
  $("#startBtn").addEventListener("click", async () => {
    const btn = $("#startBtn");
    btn.disabled = true;
    btn.textContent = "Enviando para o estúdio…";
    try {
      const job = await api("/api/jobs", {
        method: "POST",
        json: { original: state.uploads.original, reference: state.uploads.reference, instructions: $("#instructions").value },
      });
      openJob(job.id);
    } catch (err) {
      $("#startHint").textContent = err.message;
      btn.disabled = false;
    } finally {
      btn.textContent = "Iniciar edição";
    }
  });

  $("#newBtn").addEventListener("click", () => {
    stopPoll();
    state.jobId = "";
    localStorage.removeItem("aw_job");
    show("studio");
  });

  function openJob(id) {
    state.jobId = id;
    localStorage.setItem("aw_job", id);
    show("job");
    ["#resultCard", "#errorCard", "#insightCard"].forEach((s) => $(s).classList.add("hidden"));
    $("#progressCard").classList.remove("hidden");
    $("#resultVideo").removeAttribute("src");
    $("#stages").innerHTML = STAGES.map((s) => `<li>${s}</li>`).join("");
    stopPoll();
    tick();
  }
  function stopPoll() { clearTimeout(state.poll); state.poll = null; }

  async function tick() {
    let job;
    try {
      job = await api("/api/jobs/" + state.jobId);
    } catch (err) {
      $("#jobStage").textContent = err.message;
      state.poll = setTimeout(tick, 5000);
      return;
    }
    renderJob(job);
    if (job.status === "queued" || job.status === "running") state.poll = setTimeout(tick, 2000);
  }

  function renderJob(job) {
    const pct = Math.round((job.progress || 0) * 100);
    $("#jobBar").style.width = pct + "%";
    let stage = job.stage || "Na fila";
    if (job.status === "queued" && job.queue_ahead) stage = `Na fila, ${job.queue_ahead} antes de você`;
    $("#jobStage").textContent = job.status === "running" ? `${stage} · ${pct}%` : stage;
    const idx = STAGES.indexOf(job.stage);
    $$("#stages li").forEach((li, i) => {
      li.classList.toggle("ok", job.status === "done" || (idx >= 0 && i < idx));
      li.classList.toggle("now", job.status === "running" && i === idx);
    });
    renderInsight(job);

    if (job.status === "done") {
      $("#jobTitle").textContent = "Edição concluída";
      $("#progressCard").classList.add("hidden");
      showResult(job);
    } else if (job.status === "error") {
      $("#progressCard").classList.add("hidden");
      $("#errorCard").classList.remove("hidden");
      $("#errorText").textContent = job.message || "Erro desconhecido.";
    } else {
      $("#jobTitle").textContent = "Editando com carinho";
    }
  }

  function renderInsight(job) {
    const ref = job.reference, plan = job.plan;
    if (!ref && !job.transcript) return;
    $("#insightCard").classList.remove("hidden");
    if (plan) $("#styleSummary").textContent = plan.summary;
    if (ref) {
      const facts = [
        [ref.cuts_per_minute, "cortes por minuto"],
        [(ref.median_shot || 0).toFixed(1) + "s", "por plano"],
      ];
      if (plan) {
        facts.push([plan.aspect, "formato"]);
        facts.push([plan.captions.enabled ? "Sim" : "Não", "legendas"]);
        const fx = plan.sound || {};
        const fxNames = [fx.cut_whoosh && "vush", fx.pop_on_text && "pop", fx.typing && "teclado"].filter(Boolean);
        facts.push([fxNames.length ? fxNames.join(", ") : "Nenhum", "efeitos sonoros"]);
      }
      $("#styleFacts").innerHTML = facts.map(([v, l]) => `<li><b>${v}</b>${l}</li>`).join("");
    }
    if (job.transcript) {
      $(".transcript-title").classList.remove("hidden");
      $("#transcript").classList.remove("hidden");
      $("#transcript").textContent = "“" + job.transcript + "”";
    }
    $("#notes").innerHTML = ((plan && plan.notes) || []).map((n) => `<li>${escapeHtml(n)}</li>`).join("");
  }

  function showResult(job) {
    const r = job.result || {};
    const card = $("#resultCard");
    card.classList.remove("hidden");
    const v = $("#resultVideo");
    const src = withToken(`/api/jobs/${job.id}/video`);
    if (!v.src.includes(src)) {
      v.poster = withToken(`/api/jobs/${job.id}/poster.jpg`);
      v.src = src;
    }
    $("#resultMeta").textContent =
      `${fmtTime(r.original_duration)} de gravação viraram ${fmtTime(r.duration)} · ${r.shots} planos · pronto em ${fmtTime(r.seconds)}`;
    $("#downloadLink").href = withToken(`/api/jobs/${job.id}/video?download=1`);
    $("#downloadLink").setAttribute("download", r.filename || "allwin.mp4");
    $("#srtLink").classList.toggle("hidden", !r.has_srt);
    $("#srtLink").href = withToken(`/api/jobs/${job.id}/legendas.srt`);
    $("#saveBtn").onclick = () => saveToPhone(job.id, r.filename || "allwin.mp4");
  }

  // No iPhone, a folha de compartilhamento oferece "Salvar vídeo" direto no app Fotos.
  async function saveToPhone(id, filename) {
    const btn = $("#saveBtn");
    const original = btn.textContent;
    btn.textContent = "Preparando…";
    btn.disabled = true;
    try {
      const res = await fetch(`/api/jobs/${id}/video`, { headers: { Authorization: "Bearer " + state.token } });
      const blob = await res.blob();
      const file = new File([blob], filename, { type: "video/mp4" });
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file], title: "ALL WIN STUDIO" });
      } else {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = filename;
        a.click();
      }
    } catch (err) {
      if (err.name !== "AbortError") alert("Não consegui preparar o arquivo: " + err.message);
    } finally {
      btn.textContent = original;
      btn.disabled = false;
    }
  }

  $("#retryBtn").addEventListener("click", () => {
    state.jobId = "";
    localStorage.removeItem("aw_job");
    show("studio");
    refreshStart();
  });

  // ---------- histórico ----------
  $("#historyBtn").addEventListener("click", async () => {
    stopPoll();
    show("history");
    const list = $("#historyList");
    list.innerHTML = `<li class="empty">Carregando…</li>`;
    try {
      const items = await api("/api/jobs");
      if (!items.length) { list.innerHTML = `<li class="empty">Nenhuma edição ainda.</li>`; return; }
      list.innerHTML = items.map((j) => {
        const date = new Date(j.created * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
        const label = { done: "Pronto", error: "Parou no meio", queued: "Na fila", running: j.stage }[j.status];
        const thumb = j.status === "done"
          ? `<img src="${withToken(`/api/jobs/${j.id}/poster.jpg`)}" alt="">` : `<div class="ph"></div>`;
        const title = escapeHtml(j.instructions || (j.transcript || "").slice(0, 60) || "Edição " + j.id);
        return `<li data-id="${j.id}">${thumb}<div class="h-main"><div class="h-title">${title}</div><div class="h-sub">${date} · ${label}</div></div><span class="link">Abrir</span></li>`;
      }).join("");
      $$("li[data-id]", list).forEach((li) => li.addEventListener("click", () => openJob(li.dataset.id)));
    } catch (err) {
      list.innerHTML = `<li class="empty">${escapeHtml(err.message)}</li>`;
    }
  });
  $("#closeHistory").addEventListener("click", () => (state.jobId ? openJob(state.jobId) : show("studio")));

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  // ---------- início ----------
  async function boot() {
    try {
      await api("/api/jobs");
    } catch (err) {
      return show("login");
    }
    if (state.jobId) openJob(state.jobId);
    else { show("studio"); refreshStart(); }
  }
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && state.jobId && !state.poll && !$("#job").classList.contains("hidden")) tick();
  });
  boot();
})();
