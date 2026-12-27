// =========================================================================
// LM STUDIO MULTI-AGENT - APPLICATION CONTROLLER 2.5 (VRAM API & CHATS)
// =========================================================================

document.addEventListener("DOMContentLoaded", () => {
  // -----------------------------------------------------------------------
  // 1. ÉTAT APPLICATIF
  // -----------------------------------------------------------------------
  let ecoMode = true;
  let activeFilter = "all";
  let availableModels = [];
  let loadedModels = [];
  let currentChatId = null;
  let activeAbortController = null;

  // -----------------------------------------------------------------------
  // 2. ÉLÉMENTS DU DOM
  // -----------------------------------------------------------------------
  // Header
  const themeToggleBtn = document.getElementById("themeToggleBtn");
  const iconSun = document.getElementById("iconSun");
  const iconMoon = document.getElementById("iconMoon");
  const vramBadgeHeader = document.getElementById("vramBadgeHeader");
  const vramHeaderText = document.getElementById("vramHeaderText");
  const statusBadge = document.getElementById("statusBadge");
  const statusPulse = document.getElementById("statusPulse");
  const statusLabel = document.getElementById("statusLabel");
  const btnExportChat = document.getElementById("btnExportChat");
  const sidebarToggleBtn = document.getElementById("sidebarToggleBtn");
  const saasSidebar = document.getElementById("saasSidebar");

  // Sidebar Tabs
  const tabChatsBtn = document.getElementById("tabChatsBtn");
  const tabVramBtn = document.getElementById("tabVramBtn");
  const paneChats = document.getElementById("paneChats");
  const paneVram = document.getElementById("paneVram");

  // Chat History
  const btnNewChat = document.getElementById("btnNewChat");
  const chatHistoryList = document.getElementById("chatHistoryList");
  const chatSearchInput = document.getElementById("chatSearchInput");
  const chatSearchClear = document.getElementById("chatSearchClear");

  // VRAM & Models Engine
  const vramGaugeBar = document.getElementById("vramGaugeBar");
  const vramPctDetail = document.getElementById("vramPctDetail");
  const vramUsedText = document.getElementById("vramUsedText");
  const vramTotalText = document.getElementById("vramTotalText");
  const vramActiveModelName = document.getElementById("vramActiveModelName");
  const btnUnloadVram = document.getElementById("btnUnloadVram");
  const btnLoadSelectedModel = document.getElementById("btnLoadSelectedModel");
  const autoLoadVramCheck = document.getElementById("autoLoadVramCheck");

  // GPU Telemetry Elements
  const gpuNameTitle = document.getElementById("gpuNameTitle");
  const gpuTempPill = document.getElementById("gpuTempPill");
  const gpuLoadPill = document.getElementById("gpuLoadPill");
  const gpuDriverPill = document.getElementById("gpuDriverPill");
  const btnRefreshGpu = document.getElementById("btnRefreshGpu");

  // Models Controls
  const btnModeEco = document.getElementById("btnModeEco");
  const btnModeMulti = document.getElementById("btnModeMulti");
  const ecoSelectGroup = document.getElementById("ecoSelectGroup");
  const multiSelectGroup = document.getElementById("multiSelectGroup");
  const selectGeneralModel = document.getElementById("selectGeneralModel");
  const selectPlannerModel = document.getElementById("selectPlannerModel");
  const selectSpecialistModel = document.getElementById("selectSpecialistModel");
  const selectCriticModel = document.getElementById("selectCriticModel");

  // Main Workspace
  const welcomeHero = document.getElementById("welcomeHero");
  const messagesContainer = document.getElementById("messagesContainer");
  const chatScrollArea = document.getElementById("chatScrollArea");

  // Footer & Input
  const promptInput = document.getElementById("promptInput");
  const chatForm = document.getElementById("chatForm");
  const btnSendStream = document.getElementById("btnSendStream");
  const btnStopStream = document.getElementById("btnStopStream");
  const btnClearChat = document.getElementById("btnClearChat");
  const toastContainer = document.getElementById("toastContainer");

  // -----------------------------------------------------------------------
  // 3. SYSTÈME DE TOASTS DE NOTIFICATION
  // -----------------------------------------------------------------------
  function showToast(message, type = "success") {
    const toast = document.createElement("div");
    toast.className = `toast-item ${type}`;

    let iconSvg = "";
    if (type === "success") {
      iconSvg = `<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>`;
    } else if (type === "warning") {
      iconSvg = `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>`;
    } else {
      iconSvg = `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line></svg>`;
    }

    toast.innerHTML = `${iconSvg}<span>${escapeHtml(message)}</span>`;
    toastContainer.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateY(12px) scale(0.95)";
      setTimeout(() => toast.remove(), 250);
    }, 3500);
  }

  // -----------------------------------------------------------------------
  // 4. GESTION DU THÈME CLAIR / SOMBRE
  // -----------------------------------------------------------------------
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("saas_theme", theme);

    if (theme === "light") {
      iconSun.classList.add("hidden");
      iconMoon.classList.remove("hidden");
    } else {
      iconMoon.classList.add("hidden");
      iconSun.classList.remove("hidden");
    }
  }

  themeToggleBtn.addEventListener("click", () => {
    const currentTheme = document.documentElement.getAttribute("data-theme") || "dark";
    applyTheme(currentTheme === "dark" ? "light" : "dark");
  });

  applyTheme(localStorage.getItem("saas_theme") || "dark");

  // -----------------------------------------------------------------------
  // 5. NAVIGATION DES ONGLETS DE LA SIDEBAR
  // -----------------------------------------------------------------------
  tabChatsBtn.addEventListener("click", () => {
    tabChatsBtn.classList.add("active");
    tabVramBtn.classList.remove("active");
    paneChats.classList.remove("hidden");
    paneVram.classList.add("hidden");
  });

  tabVramBtn.addEventListener("click", () => {
    tabVramBtn.classList.add("active");
    tabChatsBtn.classList.remove("active");
    paneVram.classList.remove("hidden");
    paneChats.classList.add("hidden");
    updateVramDisplay();
  });

  if (sidebarToggleBtn && saasSidebar) {
    sidebarToggleBtn.addEventListener("click", () => {
      saasSidebar.classList.toggle("open");
    });
  }

  // -----------------------------------------------------------------------
  // 6. GESTION DU MOTEUR VRAM (CHARGER / DÉCHARGER VIA L'API) & TÉLÉMÉTRIE GPU
  // -----------------------------------------------------------------------
  async function updateVramDisplay() {
    try {
      const res = await fetch("/api/vram");
      const vram = await res.json();

      const pct = vram.used_percent || 0;
      if (vramGaugeBar) vramGaugeBar.style.width = `${Math.min(pct, 100)}%`;
      if (vramPctDetail) vramPctDetail.textContent = `${pct}%`;
      if (vramUsedText) vramUsedText.textContent = `${(vram.used_mb / 1024).toFixed(2)} Go utilisé`;
      if (vramTotalText) vramTotalText.textContent = `Max ${(vram.total_mb / 1024).toFixed(1)} Go`;
      if (vramHeaderText) vramHeaderText.textContent = `${(vram.used_mb / 1024).toFixed(1)} / ${(vram.total_mb / 1024).toFixed(1)} Go VRAM`;

      // Métriques GPU Quadro P620
      if (gpuNameTitle && vram.name) gpuNameTitle.textContent = vram.name;
      if (gpuTempPill) gpuTempPill.textContent = vram.temperature !== undefined ? `${vram.temperature}°C` : "--°C";
      if (gpuLoadPill) gpuLoadPill.textContent = vram.utilization !== undefined ? `${vram.utilization}%` : "--%";
      if (gpuDriverPill) gpuDriverPill.textContent = vram.driver || "--";

      // Couleur de la jauge
      if (vramGaugeBar) {
        vramGaugeBar.className = "vram-gauge-bar " + (pct > 85 ? "crit" : pct > 65 ? "warn" : "safe");
      }
    } catch (e) {
      console.warn("Erreur mise à jour VRAM:", e);
    }
  }

  if (btnRefreshGpu) {
    btnRefreshGpu.addEventListener("click", () => {
      updateVramDisplay();
      showToast("Télémétrie GPU actualisée.", "success");
    });
  }

  // Toggle de chargement automatique du modèle sélectionné
  if (autoLoadVramCheck) {
    autoLoadVramCheck.checked = localStorage.getItem("proc_auto_load_vram") === "true";
    autoLoadVramCheck.addEventListener("change", () => {
      localStorage.setItem("proc_auto_load_vram", autoLoadVramCheck.checked);
      if (autoLoadVramCheck.checked && selectGeneralModel.value) {
        btnLoadSelectedModel.click();
      }
    });
  }

  selectGeneralModel.addEventListener("change", () => {
    if (autoLoadVramCheck && autoLoadVramCheck.checked && selectGeneralModel.value) {
      btnLoadSelectedModel.click();
    }
  });

  // Décharger tous les modèles de la VRAM
  btnUnloadVram.addEventListener("click", async () => {
    const originalText = btnUnloadVram.innerHTML;
    btnUnloadVram.disabled = true;
    btnUnloadVram.innerHTML = `<span>Déchargement...</span>`;

    try {
      const res = await fetch("/api/models/unload", { method: "POST" });
      const data = await res.json();

      if (data.success) {
        showToast("Tous les modèles ont été déchargés de la VRAM !", "success");
        vramActiveModelName.textContent = "Aucun modèle en VRAM";
        await checkHealthAndModels();
      } else {
        showToast("Échec du déchargement: " + (data.error || "erreur inconnue"), "danger");
      }
    } catch (e) {
      showToast("Erreur API déchargement: " + e.message, "danger");
    } finally {
      btnUnloadVram.disabled = false;
      btnUnloadVram.innerHTML = originalText;
    }
  });

  // Charger le modèle sélectionné en VRAM
  btnLoadSelectedModel.addEventListener("click", async () => {
    const selectedModel = selectGeneralModel.value;
    if (!selectedModel) {
      showToast("Veuillez sélectionner un modèle.", "warning");
      return;
    }

    const originalText = btnLoadSelectedModel.innerHTML;
    btnLoadSelectedModel.disabled = true;
    btnLoadSelectedModel.classList.add("loading");
    btnLoadSelectedModel.innerHTML = `<span>Chargement en VRAM...</span>`;

    try {
      const res = await fetch("/api/models/load", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model_id: selectedModel, gpu: "max" }),
      });
      const data = await res.json();

      if (data.success) {
        showToast(`Modèle '${selectedModel.split("/").pop()}' chargé en ${data.duration}s !`, "success");
        await checkHealthAndModels();
      } else {
        showToast(`Erreur chargement: ${data.error || "Échec"}`, "danger");
      }
    } catch (e) {
      showToast("Erreur API chargement: " + e.message, "danger");
    } finally {
      btnLoadSelectedModel.disabled = false;
      btnLoadSelectedModel.classList.remove("loading");
      btnLoadSelectedModel.innerHTML = originalText;
    }
  });

  // -----------------------------------------------------------------------
  // 7. HISTORIQUE DES SESSIONS DE CHAT (SQLITE) & RECHERCHE
  // -----------------------------------------------------------------------
  let cachedChats = [];

  async function loadChatList() {
    try {
      const res = await fetch("/api/chats");
      const data = await res.json();
      cachedChats = data.chats || [];
      filterAndRenderChats();
    } catch (e) {
      console.warn("Erreur chargement liste chats:", e);
    }
  }

  function filterAndRenderChats() {
    const query = (chatSearchInput ? chatSearchInput.value : "").trim().toLowerCase();
    if (chatSearchClear) {
      chatSearchClear.style.display = query ? "flex" : "none";
    }

    const filtered = query
      ? cachedChats.filter((c) => (c.title || "").toLowerCase().includes(query))
      : cachedChats;

    renderChatHistory(filtered);
  }

  if (chatSearchInput) {
    chatSearchInput.addEventListener("input", filterAndRenderChats);
  }
  if (chatSearchClear) {
    chatSearchClear.addEventListener("click", () => {
      chatSearchInput.value = "";
      filterAndRenderChats();
      chatSearchInput.focus();
    });
  }

  function renderChatHistory(chats) {
    chatHistoryList.innerHTML = "";

    if (chats.length === 0) {
      chatHistoryList.innerHTML = `<div style="font-size:0.72rem;color:var(--text-muted);text-align:center;padding:1rem;">Aucune session trouvée.</div>`;
      return;
    }

    chats.forEach((chat) => {
      const item = document.createElement("div");
      item.className = "chat-history-item" + (chat.id === currentChatId ? " active" : "");
      item.setAttribute("data-id", chat.id);

      const dateStr = formatTimestamp(chat.updated_at);
      const msgCount = chat.message_count ? `${chat.message_count} msg` : "Vide";

      item.innerHTML = `
        <div class="chat-item-main" onclick="loadChatById('${chat.id}')">
          <div class="chat-item-title">${escapeHtml(chat.title)}</div>
          <div class="chat-item-sub">
            <span>${dateStr}</span>
            <span>&bull;</span>
            <span>${msgCount}</span>
          </div>
        </div>
        <div class="chat-item-actions">
          <button class="btn-chat-action" title="Renommer" onclick="renameChat('${chat.id}', event)">
            <svg viewBox="0 0 24 24"><path d="M12 20h9"></path><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path></svg>
          </button>
          <button class="btn-chat-action delete" title="Supprimer" onclick="deleteChat('${chat.id}', event)">
            <svg viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
          </button>
        </div>
      `;

      chatHistoryList.appendChild(item);
    });
  }

  window.loadChatById = async function (chatId) {
    currentChatId = chatId;
    document.querySelectorAll(".chat-history-item").forEach((el) => {
      el.classList.toggle("active", el.getAttribute("data-id") === chatId);
    });

    try {
      const res = await fetch(`/api/chats/${chatId}`);
      if (!res.ok) throw new Error("Conversation non trouvée");
      const conv = await res.json();

      messagesContainer.innerHTML = "";
      welcomeHero.classList.add("hidden");
      resetAllSteps();

      if (!conv.messages || conv.messages.length === 0) {
        welcomeHero.classList.remove("hidden");
        return;
      }

      conv.messages.forEach((msg) => {
        if (msg.role === "user") {
          appendUserBubble(msg.content);
        } else if (msg.role === "assistant") {
          const group = createAgentGroup({
            eco_mode: conv.eco_mode,
            general_model: conv.model_name || "LM Studio Model",
          });

          // Remplir les données des étapes enregistrées
          const stages = msg.stages || {};
          
          if (stages.planner && stages.planner.output) {
            const pPanel = group.querySelector('[data-panel="planner"]');
            if (pPanel) pPanel.textContent = stages.planner.output;
            const b = group.querySelector('[data-badge="planner"]');
            if (b && stages.planner.duration) b.textContent = `${stages.planner.duration}s`;
          }

          if (stages.specialist && stages.specialist.output) {
            const sPanel = group.querySelector('[data-panel="specialist"]');
            if (sPanel) sPanel.textContent = stages.specialist.output;
            const b = group.querySelector('[data-badge="specialist"]');
            if (b && stages.specialist.duration) b.textContent = `${stages.specialist.duration}s`;
          }

          if (msg.content) {
            const cPanel = group.querySelector('[data-panel="critic"]');
            if (cPanel) {
              cPanel.innerHTML = parseMarkdownToHTML(msg.content);
              cPanel.setAttribute("data-raw", msg.content);
            }
            const b = group.querySelector('[data-badge="critic"]');
            if (b && stages.critic && stages.critic.duration) b.textContent = `${stages.critic.duration}s`;
          }

          // Métriques de la session
          if (stages.metrics) {
            const metrics = stages.metrics;
            const mDur = group.querySelector('[data-m="total-dur"]');
            const mTok = group.querySelector('[data-m="total-tokens"]');
            const mSpd = group.querySelector('[data-m="overall-speed"]');
            if (mDur && metrics.total_duration) mDur.textContent = `${metrics.total_duration}s`;
            if (mTok && metrics.total_tokens) mTok.textContent = `${metrics.total_tokens} tok`;
            if (mSpd && metrics.overall_speed) mSpd.textContent = metrics.overall_speed;
          }

          // Affiche toujours l'onglet Réponse Finale par défaut
          selectAgentTab(group, "critic");

          messagesContainer.appendChild(group);
        }
      });

      chatScrollArea.scrollTop = chatScrollArea.scrollHeight;
    } catch (e) {
      showToast("Erreur chargement session: " + e.message, "danger");
    }
  };

  btnNewChat.addEventListener("click", () => {
    currentChatId = null;
    messagesContainer.innerHTML = "";
    welcomeHero.classList.remove("hidden");
    resetAllSteps();
    document.querySelectorAll(".chat-history-item").forEach((el) => el.classList.remove("active"));
    promptInput.focus();
    showToast("Nouvelle session initialisée.", "success");
  });

  window.renameChat = async function (chatId, evt) {
    evt.stopPropagation();
    const newTitle = prompt("Nouveau titre de la conversation :");
    if (!newTitle || !newTitle.trim()) return;

    try {
      const res = await fetch(`/api/chats/${chatId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: newTitle.trim() }),
      });
      if (res.ok) {
        showToast("Titre mis à jour !", "success");
        loadChatList();
      }
    } catch (e) {
      showToast("Erreur renommage: " + e.message, "danger");
    }
  };

  window.deleteChat = async function (chatId, evt) {
    evt.stopPropagation();
    if (!confirm("Voulez-vous supprimer définitivement cette conversation ?")) return;

    try {
      const res = await fetch(`/api/chats/${chatId}`, { method: "DELETE" });
      if (res.ok) {
        showToast("Conversation supprimée.", "success");
        if (currentChatId === chatId) {
          btnNewChat.click();
        }
        loadChatList();
      }
    } catch (e) {
      showToast("Erreur suppression: " + e.message, "danger");
    }
  };

  // Exporter la conversation courante en Markdown
  btnExportChat.addEventListener("click", () => {
    if (!messagesContainer.children.length) {
      showToast("Aucun message à exporter.", "warning");
      return;
    }

    let mdContent = `# Transcription Multi-Agent LM Studio\n*Exporté le ${new Date().toLocaleString()}*\n\n---\n\n`;
    const cards = messagesContainer.querySelectorAll(".user-row, .agent-group-card");

    cards.forEach((card) => {
      const userBubble = card.querySelector(".user-bubble");
      if (userBubble) {
        mdContent += `### 👤 Utilisateur\n\n${userBubble.innerText.trim()}\n\n`;
        return;
      }

      const criticBody = card.querySelector('[data-panel="critic"]');
      const plannerBody = card.querySelector('[data-panel="planner"]');
      const specialistBody = card.querySelector('[data-panel="specialist"]');

      mdContent += `### 🤖 Réponse Multi-Agent (Synthèse)\n\n`;
      if (criticBody) {
        mdContent += (criticBody.getAttribute("data-raw") || criticBody.innerText.trim()) + "\n\n";
      }
      if (plannerBody && plannerBody.textContent.trim()) {
        mdContent += `<details><summary>Planificateur d'Action</summary>\n\n\`\`\`text\n${plannerBody.textContent.trim()}\n\`\`\`\n</details>\n\n`;
      }
      if (specialistBody && specialistBody.textContent.trim()) {
        mdContent += `<details><summary>Brouillon Spécialiste</summary>\n\n\`\`\`text\n${specialistBody.textContent.trim()}\n\`\`\`\n</details>\n\n`;
      }
      mdContent += `---\n\n`;
    });

    downloadFile(`multiagent-chat-${Date.now()}.md`, mdContent, "text/markdown");
    showToast("Conversation complète exportée en Markdown !", "success");
  });

  // -----------------------------------------------------------------------
  // 8. SOUMISSION & STREAMING DU PIPELINE
  // -----------------------------------------------------------------------
  chatForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const prompt = promptInput.value.trim();
    if (!prompt) return;

    promptInput.value = "";
    promptInput.style.height = "auto";
    welcomeHero.classList.add("hidden");

    appendUserBubble(prompt);
    resetAllSteps();

    const maxTokensVal = parseInt(document.getElementById("selectMaxTokens")?.value || "-1", 10);
    const payload = {
      prompt: prompt,
      conversation_id: currentChatId,
      eco_mode: ecoMode,
      general_model: selectGeneralModel.value,
      planner_model: selectPlannerModel.value,
      specialist_model: selectSpecialistModel.value,
      critic_model: selectCriticModel.value,
      max_tokens_override: {
        planner: 800,
        specialist: maxTokensVal,
        critic: maxTokensVal
      }
    };

    const groupElement = createAgentGroup(payload);
    messagesContainer.appendChild(groupElement);
    chatScrollArea.scrollTop = chatScrollArea.scrollHeight;

    toggleStreamingUI(true);
    activeAbortController = new AbortController();

    const stageBuffers = { planner: "", specialist: "", critic: "" };

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: activeAbortController.signal,
      });

      if (!response.ok) throw new Error(`Erreur HTTP ${response.status}`);

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n\n");
        buffer = lines.pop();

        for (const line of lines) {
          const trimmed = line.trim();
          if (trimmed.startsWith("data: ")) {
            const jsonStr = trimmed.slice(6).trim();
            if (!jsonStr) continue;
            try {
              const event = JSON.parse(jsonStr);
              processPipelineEvent(event, groupElement, stageBuffers);
            } catch (err) {
              console.error("Erreur JSON:", err);
            }
          }
        }
      }
    } catch (err) {
      if (err.name === "AbortError") {
        showToast("Génération arrêtée manuellement.", "warning");
      } else {
        showToast(`Erreur de flux: ${err.message}`, "danger");
      }
    } finally {
      toggleStreamingUI(false);
      activeAbortController = null;
      checkHealthAndModels();
      loadChatList();
    }
  });

  function processPipelineEvent(event, groupElement, stageBuffers) {
    const { event: evtType, stage } = event;

    if (evtType === "conversation_assigned") {
      currentChatId = event.conversation_id;
    } else if (evtType === "pipeline_start") {
      resetAllSteps();
    } else if (evtType === "model_switching") {
      selectAgentTab(groupElement, stage);
      const panel = groupElement.querySelector(`[data-panel="${stage}"]`);
      if (panel) {
        panel.textContent = `⚡ ${event.message}`;
        panel.classList.add("streaming");
      }
      showToast(event.message, "warning");
    } else if (evtType === "model_switched") {
      const panel = groupElement.querySelector(`[data-panel="${stage}"]`);
      if (panel) {
        panel.textContent = "";
      }
      showToast(event.message, "success");
      updateVramDisplay();
    } else if (evtType === "stage_start") {
      setPipelineStep(stage, "active");
      selectAgentTab(groupElement, stage);
      const panel = groupElement.querySelector(`[data-panel="${stage}"]`);
      if (panel) {
        panel.classList.add("streaming");
      }
    } else if (evtType === "stage_continuing") {
      showToast(event.message, "warning");
      const badge = groupElement.querySelector(`[data-badge="${stage}"]`);
      if (badge) {
        badge.textContent = `Poursuite (${event.iteration})`;
      }
    } else if (evtType === "stage_output_consolidated") {
      stageBuffers[stage] = event.output;
      const panel = groupElement.querySelector(`[data-panel="${stage}"]`);
      if (panel) {
        if (stage === "critic") {
          panel.innerHTML = parseMarkdownToHTML(event.output);
          panel.setAttribute("data-raw", event.output);
        } else {
          panel.textContent = event.output;
        }
      }
    } else if (evtType === "token") {
      stageBuffers[stage] += event.text;
      const panel = groupElement.querySelector(`[data-panel="${stage}"]`);
      if (panel) {
        if (stage === "critic") {
          panel.innerHTML = parseMarkdownToHTML(stageBuffers[stage]);
          panel.setAttribute("data-raw", stageBuffers[stage]);
        } else {
          panel.textContent = stageBuffers[stage];
        }
      }
      chatScrollArea.scrollTop = chatScrollArea.scrollHeight;
    } else if (evtType === "stage_done") {
      setPipelineStep(stage, "done", event.duration);
      const panel = groupElement.querySelector(`[data-panel="${stage}"]`);
      if (panel) {
        panel.classList.remove("streaming");
        if (stage === "critic") {
          panel.innerHTML = parseMarkdownToHTML(event.output || stageBuffers[stage]);
          panel.setAttribute("data-raw", event.output || stageBuffers[stage]);
        } else {
          panel.textContent = event.output || stageBuffers[stage];
        }
      }

      const badge = groupElement.querySelector(`[data-badge="${stage}"]`);
      if (badge && event.duration) {
        badge.textContent = `${event.duration}s`;
      }
    } else if (evtType === "stage_error") {
      setPipelineStep(stage, "error");
      showToast(event.message, "danger");
    } else if (evtType === "pipeline_complete") {
      // Revenir sur l'onglet Réponse Finale pour l'utilisateur
      selectAgentTab(groupElement, "critic");

      const statsBadge = groupElement.querySelector(".execution-time-tag");
      if (statsBadge) {
        statsBadge.textContent = `${event.total_duration}s • ${event.total_tokens || 0} tok`;
        statsBadge.classList.remove("hidden");
      }

      // Remplir le tableau de bord de métriques
      const mDur = groupElement.querySelector('[data-m="total-dur"]');
      const mTok = groupElement.querySelector('[data-m="total-tokens"]');
      const mSpd = groupElement.querySelector('[data-m="overall-speed"]');
      if (mDur) mDur.textContent = `${event.total_duration}s`;
      if (mTok) mTok.textContent = `${event.total_tokens || 0} tok`;
      if (mSpd) mSpd.textContent = event.overall_speed || "--";
    }
  }

  // -----------------------------------------------------------------------
  // 9. HELPERS MODÈLES ET PIPELINE
  // -----------------------------------------------------------------------
  async function checkHealthAndModels() {
    try {
      const [healthRes, modelsRes] = await Promise.all([
        fetch("/api/health"),
        fetch("/api/models"),
      ]);

      const health = await healthRes.json();
      const modelsData = await modelsRes.json();

      availableModels = modelsData.models || [];
      loadedModels = health.loaded_models || [];

      if (health.connected) {
        statusPulse.className = "status-pulse online";
        const vramModel = loadedModels.length > 0 ? loadedModels[0].split("/").pop() : "Prêt";
        statusLabel.textContent = `LM Studio Actif (${vramModel})`;
        vramActiveModelName.textContent = loadedModels.length > 0 ? loadedModels[0] : "Aucun modèle chargé";
      } else {
        statusPulse.className = "status-pulse offline";
        statusLabel.textContent = "LM Studio Hors Ligne (127.0.0.1:1234)";
        vramActiveModelName.textContent = "Serveur déconnecté";
      }

      renderModelDropdowns();
      updateVramDisplay();
    } catch (e) {
      console.warn("Erreur health & models:", e);
    }
  }

  function renderModelDropdowns() {
    const selects = [selectGeneralModel, selectPlannerModel, selectSpecialistModel, selectCriticModel];
    const currentSelections = selects.map((s) => s.value);

    let filtered = availableModels;
    if (activeFilter === "uncensored") filtered = availableModels.filter((m) => m.is_uncensored);
    else if (activeFilter === "under5b") filtered = availableModels.filter((m) => m.is_under_5b);
    else if (activeFilter === "codex") filtered = availableModels.filter((m) => m.is_codex);

    if (filtered.length === 0) filtered = availableModels;

    selects.forEach((select, idx) => {
      select.innerHTML = "";
      const optGroupVRAM = document.createElement("optgroup");
      optGroupVRAM.label = "🟢 Actuellement en VRAM (0s swap)";

      const optGroupList = document.createElement("optgroup");
      optGroupList.label = `Modèles Disponibles (${filtered.length})`;

      filtered.forEach((m) => {
        const option = document.createElement("option");
        option.value = m.id;

        let badges = [];
        if (m.is_uncensored) badges.push("🔓 Uncensored");
        if (m.is_codex) badges.push("💻 Codex");
        if (m.param_size) badges.push(`${m.param_size}B`);
        if (m.is_loaded) badges.push("En VRAM");

        const tagText = badges.length > 0 ? ` [${badges.join(" · ")}]` : "";
        option.textContent = `${m.display_name}${tagText}`;

        if (m.is_loaded) optGroupVRAM.appendChild(option);
        else optGroupList.appendChild(option);
      });

      if (optGroupVRAM.children.length > 0) select.appendChild(optGroupVRAM);
      if (optGroupList.children.length > 0) select.appendChild(optGroupList);

      const prev = currentSelections[idx];
      if (Array.from(select.options).some((o) => o.value === prev)) {
        select.value = prev;
      } else if (loadedModels.length > 0 && Array.from(select.options).some((o) => o.value === loadedModels[0])) {
        select.value = loadedModels[0];
      } else if (select.options.length > 0) {
        select.selectedIndex = 0;
      }
    });
  }

  // Filter Chips
  document.querySelectorAll(".chip-btn").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".chip-btn").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      activeFilter = chip.getAttribute("data-filter");
      renderModelDropdowns();
    });
  });

  // Presets
  window.selectPreset = function (key) {
    if (!availableModels.length) return;
    if (key === "uncensored") {
      const m = availableModels.find((x) => x.is_uncensored);
      if (m) { setEcoMode(true); selectGeneralModel.value = m.id; }
    } else if (key === "code") {
      const codex = availableModels.find((x) => x.is_codex)?.id;
      const gen = availableModels.find((x) => x.is_under_5b)?.id || availableModels[0]?.id;
      if (codex && gen) {
        setEcoMode(false);
        selectPlannerModel.value = gen;
        selectSpecialistModel.value = codex;
        selectCriticModel.value = gen;
      } else if (codex) {
        setEcoMode(true);
        selectGeneralModel.value = codex;
      }
    } else if (key === "analysis") {
      const r = availableModels.find((x) => x.id.includes("3.2-3b") || x.id.includes("4b"))?.id || availableModels[0]?.id;
      setEcoMode(true);
      if (r) selectGeneralModel.value = r;
    } else if (key === "fast") {
      const f = availableModels.find((x) => x.id.includes("2.5-3b"))?.id || availableModels[0]?.id;
      setEcoMode(true);
      if (f) selectGeneralModel.value = f;
    }
    showToast(`Preset '${key}' appliqué.`, "success");
  };

  btnModeEco.addEventListener("click", () => setEcoMode(true));
  btnModeMulti.addEventListener("click", () => setEcoMode(false));

  function setEcoMode(isEco) {
    ecoMode = isEco;
    if (ecoMode) {
      btnModeEco.classList.add("active");
      btnModeMulti.classList.remove("active");
      ecoSelectGroup.classList.remove("hidden");
      multiSelectGroup.classList.add("hidden");
    } else {
      btnModeMulti.classList.add("active");
      btnModeEco.classList.remove("active");
      ecoSelectGroup.classList.add("hidden");
      multiSelectGroup.classList.remove("hidden");
    }
  }

  // Stepper
  function setPipelineStep(stepName, status, duration = null) {
    const elMap = {
      planner: document.getElementById("stepPlanner"),
      specialist: document.getElementById("stepSpecialist"),
      critic: document.getElementById("stepCritic"),
    };
    const el = elMap[stepName];
    if (!el) return;

    const metaEl = el.querySelector(".step-meta");
    const avatarEl = el.querySelector(".step-avatar");
    el.classList.remove("active", "done", "error");

    if (status === "active") {
      el.classList.add("active");
      metaEl.textContent = "Génération...";
    } else if (status === "done") {
      el.classList.add("done");
      avatarEl.innerHTML = `<svg viewBox="0 0 24 24" style="width:14px;height:14px;stroke:currentColor;stroke-width:2.5;fill:none;"><polyline points="20 6 9 17 4 12"></polyline></svg>`;
      metaEl.textContent = duration ? `Terminé (${duration}s)` : "Terminé";
    } else if (status === "error") {
      el.classList.add("error");
      avatarEl.innerHTML = `<svg viewBox="0 0 24 24" style="width:14px;height:14px;stroke:currentColor;stroke-width:2.5;fill:none;"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>`;
      metaEl.textContent = "Erreur";
    } else {
      const numMap = { planner: "1", specialist: "2", critic: "3" };
      avatarEl.textContent = numMap[stepName] || "•";
      metaEl.textContent = "En attente";
    }
  }

  function resetAllSteps() {
    ["planner", "specialist", "critic"].forEach((s) => setPipelineStep(s, "idle"));
  }

  // Streaming Buttons
  btnStopStream.addEventListener("click", () => {
    if (activeAbortController) {
      activeAbortController.abort();
      activeAbortController = null;
    }
    toggleStreamingUI(false);
  });

  function toggleStreamingUI(isStreaming) {
    if (isStreaming) {
      btnSendStream.classList.add("hidden");
      btnStopStream.classList.remove("hidden");
      promptInput.disabled = true;
    } else {
      btnStopStream.classList.add("hidden");
      btnSendStream.classList.remove("hidden");
      promptInput.disabled = false;
      promptInput.focus();
    }
  }

  btnClearChat.addEventListener("click", () => {
    messagesContainer.innerHTML = "";
    welcomeHero.classList.remove("hidden");
    resetAllSteps();
  });

  // UI Construction
  function appendUserBubble(text) {
    const row = document.createElement("div");
    row.className = "user-row";
    const bubble = document.createElement("div");
    bubble.className = "user-bubble";
    bubble.textContent = text;
    row.appendChild(bubble);
    messagesContainer.appendChild(row);
  }

  function createAgentGroup(payload) {
    const group = document.createElement("div");
    group.className = "agent-group-card";
    const modelName = payload.eco_mode ? payload.general_model.split("/").pop() : "Multi-Modèles";

    group.innerHTML = `
      <div class="group-meta-header">
        <div style="display:flex;align-items:center;gap:0.55rem;">
          <span style="font-weight:700;color:var(--text-primary);">Pipeline Multi-Agent</span>
          <span class="model-pill">${escapeHtml(modelName)}</span>
          <span class="execution-time-tag hidden" style="font-size:0.7rem;color:var(--success);font-weight:600;"></span>
        </div>
        <div class="group-header-actions">
          <button class="btn-action-ghost" type="button" title="Copier la réponse finale" onclick="copyFullResponse(this)">
            <svg viewBox="0 0 24 24"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>
            <span>Copier</span>
          </button>
          <button class="btn-action-ghost" type="button" title="Exporter en Markdown" onclick="exportTurnMarkdown(this)">
            <svg viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line></svg>
            <span>Exporter .md</span>
          </button>
        </div>
      </div>

      <!-- ONGLET DU PIPELINE -->
      <div class="agent-tabs-header">
        <button class="agent-tab-btn active" data-target="critic" type="button" onclick="switchAgentTab(this, 'critic')">
          <span>✨ Réponse Finale</span>
          <span class="agent-tab-badge" data-badge="critic"></span>
        </button>
        <button class="agent-tab-btn" data-target="planner" type="button" onclick="switchAgentTab(this, 'planner')">
          <span>📋 Plan d'Action</span>
          <span class="agent-tab-badge" data-badge="planner"></span>
        </button>
        <button class="agent-tab-btn" data-target="specialist" type="button" onclick="switchAgentTab(this, 'specialist')">
          <span>⚙️ Spécialiste</span>
          <span class="agent-tab-badge" data-badge="specialist"></span>
        </button>
        <button class="agent-tab-btn" data-target="metrics" type="button" onclick="switchAgentTab(this, 'metrics')">
          <span>📊 Métriques & VRAM</span>
        </button>
      </div>

      <!-- PANELS DE CONTENU -->
      <div class="agent-tab-panel active" data-tab-name="critic">
        <div class="stage-body prose-content" data-panel="critic"></div>
      </div>

      <div class="agent-tab-panel" data-tab-name="planner">
        <div class="panel-card-box" data-panel="planner"></div>
      </div>

      <div class="agent-tab-panel" data-tab-name="specialist">
        <div class="panel-card-box" data-panel="specialist"></div>
      </div>

      <div class="agent-tab-panel" data-tab-name="metrics">
        <div class="metrics-dashboard-grid" data-panel="metrics">
          <div class="metric-card">
            <span class="metric-card-label">Durée Totale</span>
            <span class="metric-card-value" data-m="total-dur">--</span>
            <span class="metric-card-sub">Pipeline complet</span>
          </div>
          <div class="metric-card">
            <span class="metric-card-label">Tokens Générés</span>
            <span class="metric-card-value" data-m="total-tokens">--</span>
            <span class="metric-card-sub">Cumul 3 agents</span>
          </div>
          <div class="metric-card">
            <span class="metric-card-label">Vitesse Globale</span>
            <span class="metric-card-value" data-m="overall-speed">--</span>
            <span class="metric-card-sub">Vitesse d'inférence</span>
          </div>
          <div class="metric-card">
            <span class="metric-card-label">Modèle Actif</span>
            <span class="metric-card-value" data-m="active-model" style="font-size:0.75rem;">${escapeHtml(modelName)}</span>
            <span class="metric-card-sub">≤ 5B GGUF</span>
          </div>
        </div>
      </div>
    `;

    return group;
  }

  window.switchAgentTab = function (btn, tabName) {
    const group = btn.closest(".agent-group-card");
    if (!group) return;
    group.querySelectorAll(".agent-tab-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    group.querySelectorAll(".agent-tab-panel").forEach((p) => {
      p.classList.toggle("active", p.getAttribute("data-tab-name") === tabName);
    });
  };

  function selectAgentTab(group, tabName) {
    if (!group) return;
    const btn = group.querySelector(`.agent-tab-btn[data-target="${tabName}"]`);
    if (btn) {
      group.querySelectorAll(".agent-tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
    }
    group.querySelectorAll(".agent-tab-panel").forEach((p) => {
      p.classList.toggle("active", p.getAttribute("data-tab-name") === tabName);
    });
  }

  window.copyFullResponse = function (btn) {
    const group = btn.closest(".agent-group-card");
    if (!group) return;
    const body = group.querySelector('[data-panel="critic"]');
    if (!body) return;
    const raw = body.getAttribute("data-raw") || body.innerText;
    navigator.clipboard.writeText(raw).then(() => {
      const span = btn.querySelector("span");
      const oldText = span.textContent;
      span.textContent = "Copié !";
      setTimeout(() => (span.textContent = oldText), 2000);
    });
  };

  window.exportTurnMarkdown = function (btn) {
    const group = btn.closest(".agent-group-card");
    if (!group) return;
    const criticBody = group.querySelector('[data-panel="critic"]');
    const plannerBody = group.querySelector('[data-panel="planner"]');
    const specialistBody = group.querySelector('[data-panel="specialist"]');

    let md = "# Réponse Multi-Agent LM Studio\n\n";
    if (criticBody) {
      md += "## Synthèse & Réponse Finale\n\n" + (criticBody.getAttribute("data-raw") || criticBody.innerText) + "\n\n";
    }
    if (plannerBody && plannerBody.textContent.trim()) {
      md += "---\n### Plan d'Action\n\n```text\n" + plannerBody.textContent.trim() + "\n```\n\n";
    }
    if (specialistBody && specialistBody.textContent.trim()) {
      md += "---\n### Brouillon Spécialiste\n\n```text\n" + specialistBody.textContent.trim() + "\n```\n\n";
    }

    downloadFile(`reponse-multiagent-${Date.now()}.md`, md, "text/markdown");
    showToast("Réponse exportée au format Markdown !", "success");
  };

  function downloadFile(filename, content, mime = "text/plain") {
    const blob = new Blob([content], { type: mime + ";charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  window.insertPrompt = function (text) {
    promptInput.value = text;
    promptInput.focus();
    promptInput.style.height = "auto";
    promptInput.style.height = Math.min(promptInput.scrollHeight, 160) + "px";
  };

  // Colorateur syntaxique déterministe 100% hors-ligne
  function highlightCode(code, lang) {
    if (!code) return "";
    lang = (lang || "").toLowerCase().trim();
    const tokens = [];
    function saveToken(content, cls) {
      const idx = tokens.length;
      tokens.push(`<span class="${cls}">${content}</span>`);
      return `___TOK${idx}___`;
    }

    // Protection HTML
    let s = code
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");

    // 1. Commentaires
    s = s.replace(/\/\*[\s\S]*?\*\//g, (m) => saveToken(m, "token-comment"));
    s = s.replace(/\/\/.*$/gm, (m) => saveToken(m, "token-comment"));
    if (["python", "py", "bash", "sh", "yaml", "yml", "dockerfile"].includes(lang) || !lang) {
      s = s.replace(/#.*$/gm, (m) => saveToken(m, "token-comment"));
    }
    if (lang === "sql") {
      s = s.replace(/--.*$/gm, (m) => saveToken(m, "token-comment"));
    }

    // 2. Chaînes littérales
    s = s.replace(/("""[\s\S]*?"""|'''[\s\S]*?''')/g, (m) => saveToken(m, "token-string"));
    s = s.replace(/"([^"\\\n]|\\.)*"/g, (m) => saveToken(m, "token-string"));
    s = s.replace(/'([^'\\\n]|\\.)*'/g, (m) => saveToken(m, "token-string"));
    s = s.replace(/`([^`\\]|\\.)*`/g, (m) => saveToken(m, "token-string"));

    // 3. Annotations / Décorateurs (@Override, @Entity, @app.get)
    s = s.replace(/@([a-zA-Z_][a-zA-Z0-9_\.]*)/g, (m) => saveToken(m, "token-annotation"));

    // 4. Nombres
    s = s.replace(/\b(0x[0-9a-fA-F]+|\d+(\.\d+)?([eE][+-]?\d+)?)\b/g, (m) => saveToken(m, "token-number"));

    // 5. Types reconnus
    const typesRegex = /\b(String|Long|Integer|Boolean|Double|Float|Byte|Short|Char|Object|List|Map|Set|Optional|ArrayList|HashMap|HashSet|ResponseEntity|int|long|short|byte|float|double|boolean|char|void|str|dict|tuple|bytes|Any|Union|Dict|Tuple|Record|Promise)\b/g;
    s = s.replace(typesRegex, (m) => saveToken(m, "token-type"));

    // 6. Mots-clés de langages
    const kwList = [
      "public", "private", "protected", "class", "interface", "enum", "extends", "implements",
      "new", "return", "if", "else", "elif", "while", "for", "do", "switch", "case", "break",
      "continue", "default", "static", "final", "abstract", "synchronized", "volatile",
      "try", "catch", "finally", "throw", "throws", "import", "package", "super", "this",
      "def", "from", "as", "yield", "except", "raise", "with", "async", "await", "lambda",
      "pass", "global", "nonlocal", "assert", "in", "is", "not", "and", "or",
      "const", "let", "var", "function", "export", "typeof", "instanceof", "SELECT", "FROM",
      "WHERE", "INSERT", "UPDATE", "DELETE", "JOIN", "ON", "GROUP", "BY", "ORDER", "TABLE",
      "CREATE", "ALTER", "DROP", "LIMIT"
    ];
    const kwRegex = new RegExp(`\\b(${kwList.join("|")})\\b`, "g");
    s = s.replace(kwRegex, (m) => saveToken(m, "token-keyword"));

    // 7. Booléens / Null
    const boolRegex = /\b(true|false|null|undefined|True|False|None)\b/g;
    s = s.replace(boolRegex, (m) => saveToken(m, "token-boolean"));

    // 8. Fonctions
    s = s.replace(/\b([a-zA-Z_][a-zA-Z0-9_]*)(?=\s*\()/g, (m, fn) => `<span class="token-fn">${fn}</span>`);

    // Restitution des tokens protégés
    s = s.replace(/___TOK(\d+)___/g, (m, id) => tokens[parseInt(id, 10)]);
    return s;
  }

  // Parseur Markdown robuste avec coloration syntaxique native
  function parseMarkdownToHTML(raw) {
    if (!raw) return "";

    // Extraction et coloration des blocs de code
    const codeBlocks = [];
    let text = raw.replace(/```([a-zA-Z0-9_\-\.]*)\n([\s\S]*?)```/g, (match, lang, code) => {
      const idx = codeBlocks.length;
      const codeId = "code-" + Math.random().toString(36).substring(2, 9);
      const cleanLang = (lang || "").trim() || "code";
      const highlighted = highlightCode(code.trim(), cleanLang);

      codeBlocks.push(`
        <div style="position: relative;">
          <button class="copy-code-btn" type="button" onclick="copySnippetCode('${codeId}', this)">
            <svg viewBox="0 0 24 24"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>
            <span>Copier</span>
          </button>
          <pre><code id="${codeId}" class="language-${cleanLang}">${highlighted}</code></pre>
        </div>
      `);
      return `___BLOCK_${idx}___`;
    });

    let html = escapeHtml(text);
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    html = html.replace(/^### (.*$)/gim, "<h3>$1</h3>");
    html = html.replace(/^## (.*$)/gim, "<h2>$1</h2>");
    html = html.replace(/^# (.*$)/gim, "<h1>$1</h1>");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    html = html.replace(/^\- (.*$)/gim, "<li>$1</li>");
    html = html.replace(/(<li>.*<\/li>)/s, "<ul>$1</ul>");
    html = html.replace(/\n\n/g, "</p><p>");

    // Restitution des blocs de code
    html = html.replace(/___BLOCK_(\d+)___/g, (m, id) => codeBlocks[parseInt(id, 10)]);

    return `<p>${html}</p>`;
  }

  window.copySnippetCode = function (id, btn) {
    const el = document.getElementById(id);
    if (!el) return;
    navigator.clipboard.writeText(el.innerText).then(() => {
      const span = btn.querySelector("span");
      const oldText = span.textContent;
      span.textContent = "Copié !";
      setTimeout(() => (span.textContent = oldText), 2000);
    });
  };

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  function formatTimestamp(ts) {
    if (!ts) return "";
    const date = new Date(ts * 1000);
    const now = new Date();
    const diffHours = (now - date) / (1000 * 60 * 60);

    if (diffHours < 24 && date.getDate() === now.getDate()) {
      return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }
    return date.toLocaleDateString([], { day: "2-digit", month: "2-digit" });
  }

  // -----------------------------------------------------------------------
  // 10. INITIALISATION AU DÉMARRAGE
  // -----------------------------------------------------------------------
  checkHealthAndModels();
  loadChatList();
  setInterval(() => {
    checkHealthAndModels();
    updateVramDisplay();
  }, 12000);
});
