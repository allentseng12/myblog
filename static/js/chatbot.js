/* 聊天機器人前端：只負責介面。不知道 profile.txt，也不判斷答案內容。 */
(function () {
  "use strict";

  const root = document.getElementById("mbc-root");
  if (!root) return;

  const endpoint = root.dataset.endpoint;
  const page = root.dataset.page || "home";

  const launcher = root.querySelector(".mbc-launcher");
  const panel = root.querySelector(".mbc-panel");
  const closeBtn = root.querySelector(".mbc-close");
  const log = root.querySelector(".mbc-log");
  const suggestions = root.querySelector(".mbc-suggestions");
  const form = root.querySelector(".mbc-form");
  const input = root.querySelector(".mbc-input");
  const sendBtn = root.querySelector(".mbc-send");

  const STORAGE_KEY = "mbc-history-v1";
  const MAX_STORED = 20; // 換頁後還原的訊息數
  const MAX_SENT = 6;    // 每次送給後端的歷史訊息數（後端也會再限制一次）

  const WELCOME = {
    home: "你好！我可以介紹這個網站和作者，也可以聊聊做過的專案。",
    about: "你好！想多了解作者的背景、技能或經歷，都可以問我。",
    contact: "你好！想聯絡作者的話可以問我，也可以直接用本頁的表單留言。",
  };

  const STARTERS = {
    home: ["這個網站在做什麼？", "你做過哪些專案？"],
    about: ["你會哪些技能？", "你的背景是什麼？"],
    contact: ["怎麼聯絡你？"],
  };

  let messages = loadMessages();
  let pending = false;

  // ---- 暫存（sessionStorage）：讓使用者在 home / about / contact 之間切換時對話不中斷 ----

  function loadMessages() {
    try {
      const parsed = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || "[]");
      if (!Array.isArray(parsed)) return [];
      return parsed
        .filter((m) => m && (m.role === "user" || m.role === "assistant") && typeof m.content === "string")
        .slice(-MAX_STORED);
    } catch (e) {
      return [];
    }
  }

  function saveMessages() {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(messages.slice(-MAX_STORED)));
    } catch (e) {
      /* 無痕模式或儲存空間已滿時略過即可 */
    }
  }

  // ---- 畫面 ----

  function addBubble(role, text, extraClass) {
    const el = document.createElement("div");
    el.className = "mbc-msg mbc-msg-" + role + (extraClass ? " " + extraClass : "");
    el.textContent = text; // 一律用 textContent，避免 XSS
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
    return el;
  }

  function addTyping() {
    const el = document.createElement("div");
    el.className = "mbc-msg mbc-msg-assistant mbc-typing";
    el.setAttribute("aria-label", "正在輸入");
    for (let i = 0; i < 3; i++) el.appendChild(document.createElement("span"));
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
    return el;
  }

  function renderSuggestions() {
    suggestions.textContent = "";
    if (messages.length) return;
    (STARTERS[page] || []).forEach((text) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "mbc-chip";
      chip.textContent = text;
      chip.addEventListener("click", () => send(text));
      suggestions.appendChild(chip);
    });
  }

  function render() {
    log.textContent = "";
    if (!messages.length) addBubble("assistant", WELCOME[page] || WELCOME.home);
    messages.forEach((m) => addBubble(m.role, m.content));
    renderSuggestions();
  }

  function setPending(value) {
    pending = value;
    input.disabled = value;
    sendBtn.disabled = value;
  }

  function errorText(data, status) {
    if (data && data.error && data.error.message) return data.error.message;
    return "暫時無法連線（" + status + "），請稍後再試。";
  }

  // ---- 開關 ----

  function openPanel() {
    panel.hidden = false;
    launcher.hidden = true;
    launcher.setAttribute("aria-expanded", "true");
    log.scrollTop = log.scrollHeight;
    input.focus();
  }

  function closePanel() {
    panel.hidden = true;
    launcher.hidden = false;
    launcher.setAttribute("aria-expanded", "false");
    launcher.focus();
  }

  // ---- 送出 ----

  async function send(rawText) {
    const text = (rawText || "").trim();
    if (!text || pending) return;

    const history = messages.slice(-MAX_SENT); // 不含這一則
    messages.push({ role: "user", content: text });
    saveMessages();
    addBubble("user", text);
    renderSuggestions();
    input.value = "";
    setPending(true);
    const typing = addTyping();

    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, page: page, history: history }),
      });
      const data = await res.json().catch(() => null);
      typing.remove();

      if (res.ok && data && data.ok && typeof data.reply === "string") {
        messages.push({ role: "assistant", content: data.reply });
        saveMessages();
        addBubble("assistant", data.reply);
      } else {
        addBubble("assistant", errorText(data, res.status), "mbc-msg-error");
      }
    } catch (e) {
      typing.remove();
      addBubble("assistant", "網路似乎有問題，請檢查連線後再試一次。", "mbc-msg-error");
    } finally {
      setPending(false);
      input.focus();
    }
  }

  launcher.addEventListener("click", openPanel);
  closeBtn.addEventListener("click", closePanel);
  panel.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closePanel();
  });
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    send(input.value);
  });

  render();
})();
