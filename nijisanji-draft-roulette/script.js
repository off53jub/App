const STORAGE_KEY = "nijisanji-draft-roulette-v1";

const PALETTE = [
  "#7c4dff", "#ff6584", "#ffb648", "#2fb380", "#2f9bda",
  "#ff8a5c", "#a066ff", "#38c6c6", "#f2578a", "#6bbf59",
  "#e0a92b", "#5c7cfa",
];

let state = loadState();
let currentRotation = 0;
let spinning = false;

function loadState() {
  let saved = null;
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    saved = raw ? JSON.parse(raw) : null;
  } catch (e) {
    saved = null;
  }

  const savedByName = new Map((saved && saved.members ? saved.members : []).map((m) => [m.name, m]));
  const members = [];

  for (const d of DEFAULT_MEMBERS) {
    const existing = savedByName.get(d.name);
    members.push({
      name: d.name,
      debutYear: d.debutYear,
      excluded: existing ? !!existing.excluded : false,
    });
    savedByName.delete(d.name);
  }
  // custom members that were saved but aren't part of the default seed list
  for (const [name, m] of savedByName) {
    members.push({ name, debutYear: m.debutYear || "custom", excluded: !!m.excluded });
  }

  const validNames = new Set(members.map((m) => m.name));
  const history = Array.isArray(saved && saved.history)
    ? saved.history.filter((n) => validNames.has(n))
    : [];

  return { members, history };
}

function saveState() {
  localStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      members: state.members.map((m) => ({ name: m.name, debutYear: m.debutYear, excluded: m.excluded })),
      history: state.history,
    })
  );
}

function isDrawn(name) {
  return state.history.includes(name);
}

function getPool() {
  return state.members.filter((m) => !m.excluded && !isDrawn(m.name));
}

// ---------- rendering ----------

function renderAll() {
  renderCounts();
  renderMemberGroups();
  renderPoolStatus();
  renderHistory();
  drawWheel(getPool().map((m) => m.name));
  document.getElementById("spin-btn").disabled = spinning || getPool().length === 0;
}

function renderCounts() {
  const total = state.members.length;
  const excluded = state.members.filter((m) => m.excluded).length;
  const drawn = state.history.length;
  const pool = total - excluded - drawn;
  document.getElementById("counts").innerHTML =
    `全 <b>${total}</b> 人 / 参加中 <b>${pool}</b> 人 ` +
    `<span style="color:#a0a0a0">（除外 ${excluded} ・ 抽選済み ${drawn}）</span>`;
}

function renderPoolStatus() {
  const pool = getPool();
  document.getElementById("pool-status").innerHTML =
    `現在のルーレット対象: <b>${pool.length}</b> 人`;
}

function renderMemberGroups() {
  const query = document.getElementById("search-input").value.trim();
  const container = document.getElementById("member-groups");
  container.innerHTML = "";

  const groups = new Map();
  for (const m of state.members) {
    const key = m.debutYear || "custom";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(m);
  }

  const sortedKeys = Array.from(groups.keys()).sort((a, b) => {
    if (a === "custom") return 1;
    if (b === "custom") return -1;
    return a.localeCompare(b);
  });

  let anyVisible = false;

  for (const key of sortedKeys) {
    const members = groups.get(key);
    const visibleMembers = query
      ? members.filter((m) => m.name.includes(query))
      : members;
    if (visibleMembers.length === 0) continue;
    anyVisible = true;

    const details = document.createElement("details");
    details.className = "member-group";
    details.open = !!query;

    const label = key === "custom" ? "追加したメンバー" : `${key}年デビュー`;
    const summary = document.createElement("summary");
    summary.innerHTML = `<span>${label}（${visibleMembers.length}人）</span>`;

    const btnWrap = document.createElement("span");
    const selectBtn = document.createElement("button");
    selectBtn.type = "button";
    selectBtn.className = "group-toggle-btn";
    selectBtn.textContent = "全選択";
    selectBtn.addEventListener("click", (e) => {
      e.preventDefault();
      members.forEach((m) => (m.excluded = false));
      saveState();
      renderAll();
    });
    const excludeBtn = document.createElement("button");
    excludeBtn.type = "button";
    excludeBtn.className = "group-toggle-btn";
    excludeBtn.textContent = "全除外";
    excludeBtn.addEventListener("click", (e) => {
      e.preventDefault();
      members.forEach((m) => (m.excluded = true));
      saveState();
      renderAll();
    });
    btnWrap.appendChild(selectBtn);
    btnWrap.appendChild(excludeBtn);
    summary.appendChild(btnWrap);
    details.appendChild(summary);

    for (const m of visibleMembers) {
      const row = document.createElement("div");
      const drawn = isDrawn(m.name);
      row.className = "member-row" + (m.excluded ? " is-excluded" : "") + (drawn ? " is-drawn" : "");

      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.checked = !m.excluded;
      checkbox.addEventListener("change", () => {
        m.excluded = !checkbox.checked;
        saveState();
        renderAll();
      });

      const nameSpan = document.createElement("span");
      nameSpan.className = "member-name";
      nameSpan.textContent = m.name;

      row.appendChild(checkbox);
      row.appendChild(nameSpan);

      if (drawn) {
        const badge = document.createElement("span");
        badge.className = "badge";
        badge.textContent = "抽選済み";
        row.appendChild(badge);
      }

      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "remove-btn";
      removeBtn.textContent = "×";
      removeBtn.title = "一覧から削除";
      removeBtn.addEventListener("click", () => {
        if (!confirm(`「${m.name}」を一覧から削除しますか？`)) return;
        state.members = state.members.filter((x) => x !== m);
        state.history = state.history.filter((n) => n !== m.name);
        saveState();
        renderAll();
      });
      row.appendChild(removeBtn);

      details.appendChild(row);
    }

    container.appendChild(details);
  }

  if (!anyVisible) {
    const note = document.createElement("p");
    note.className = "empty-note";
    note.textContent = "該当するメンバーが見つかりません。";
    container.appendChild(note);
  }
}

function renderHistory() {
  const list = document.getElementById("history-list");
  list.innerHTML = "";
  state.history
    .map((name, idx) => ({ name, order: idx + 1 }))
    .reverse()
    .forEach(({ name, order }) => {
      const li = document.createElement("li");
      const label = document.createElement("span");
      label.textContent = `${order}人目: ${name}`;
      const undoBtn = document.createElement("button");
      undoBtn.type = "button";
      undoBtn.className = "undo-btn";
      undoBtn.textContent = "戻す";
      undoBtn.addEventListener("click", () => {
        state.history = state.history.filter((n) => n !== name);
        saveState();
        renderAll();
      });
      li.appendChild(label);
      li.appendChild(undoBtn);
      list.appendChild(li);
    });
}

// ---------- wheel ----------

function drawWheel(names) {
  const canvas = document.getElementById("wheel-canvas");
  const ctx = canvas.getContext("2d");
  const W = canvas.width;
  const H = canvas.height;
  ctx.clearRect(0, 0, W, H);
  const cx = W / 2;
  const cy = H / 2;
  const r = W / 2 - 6;

  const n = names.length;
  if (n === 0) {
    ctx.fillStyle = "#ece9f7";
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#9089ab";
    ctx.font = "bold 20px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("対象者がいません", cx, cy);
    return;
  }

  const sliceAngle = (Math.PI * 2) / n;
  const showLabels = n <= 40;
  const maxChars = n > 20 ? 8 : 12;
  const fontSize = n > 20 ? 13 : 16;

  for (let i = 0; i < n; i++) {
    const start = -Math.PI / 2 + i * sliceAngle;
    const end = start + sliceAngle;

    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.arc(cx, cy, r, start, end);
    ctx.closePath();
    ctx.fillStyle = PALETTE[i % PALETTE.length];
    ctx.fill();

    if (showLabels) {
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(start + sliceAngle / 2);
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      ctx.fillStyle = "#ffffff";
      ctx.font = `bold ${fontSize}px sans-serif`;
      let label = names[i];
      if (label.length > maxChars) label = label.slice(0, maxChars - 1) + "…";
      ctx.fillText(label, r - 10, 0);
      ctx.restore();
    }
  }

  ctx.beginPath();
  ctx.arc(cx, cy, showLabels ? 22 : 60, 0, Math.PI * 2);
  ctx.fillStyle = "#ffffff";
  ctx.fill();
  ctx.strokeStyle = "#d9d2f0";
  ctx.lineWidth = 3;
  ctx.stroke();

  if (!showLabels) {
    ctx.fillStyle = "#5c34d6";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.font = "bold 15px sans-serif";
    ctx.fillText(`${n}人`, cx, cy - 8);
    ctx.font = "11px sans-serif";
    ctx.fillStyle = "#9089ab";
    ctx.fillText("回してみよう", cx, cy + 12);
  }
}

function spin() {
  if (spinning) return;
  const pool = getPool();
  if (pool.length === 0) {
    alert("ルーレットの対象になっているメンバーがいません。除外設定を見直してください。");
    return;
  }

  spinning = true;
  document.getElementById("spin-btn").disabled = true;
  document.getElementById("result-banner").hidden = true;

  drawWheel(pool.map((m) => m.name));

  const winnerIndex = Math.floor(Math.random() * pool.length);
  const winner = pool[winnerIndex];
  const sliceAngleDeg = 360 / pool.length;
  const winnerCenterDeg = winnerIndex * sliceAngleDeg + sliceAngleDeg / 2;
  const targetMod = (360 - winnerCenterDeg + 360) % 360;
  const currentMod = ((currentRotation % 360) + 360) % 360;
  const delta = (targetMod - currentMod + 360) % 360;
  const spins = 5 + Math.floor(Math.random() * 3);
  currentRotation += spins * 360 + delta;

  const canvas = document.getElementById("wheel-canvas");
  canvas.style.transition = "transform 4.5s cubic-bezier(0.12, 0.72, 0.1, 1)";
  canvas.style.transform = `rotate(${currentRotation}deg)`;

  const onEnd = () => {
    canvas.removeEventListener("transitionend", onEnd);
    state.history.push(winner.name);
    saveState();
    spinning = false;
    renderAll();

    const banner = document.getElementById("result-banner");
    banner.textContent = `🎉 ${state.history.length}人目: ${winner.name} 🎉`;
    banner.hidden = false;
  };
  canvas.addEventListener("transitionend", onEnd);
}

function resetDraws() {
  state.history = [];
  saveState();

  currentRotation = 0;
  const canvas = document.getElementById("wheel-canvas");
  canvas.style.transition = "none";
  canvas.style.transform = "rotate(0deg)";
  // force reflow so the next spin's transition applies cleanly
  void canvas.offsetHeight;

  document.getElementById("result-banner").hidden = true;
  renderAll();
}

// ---------- events ----------

document.getElementById("spin-btn").addEventListener("click", spin);
document.getElementById("reset-btn").addEventListener("click", resetDraws);

document.getElementById("select-all-btn").addEventListener("click", () => {
  state.members.forEach((m) => (m.excluded = false));
  saveState();
  renderAll();
});

document.getElementById("select-none-btn").addEventListener("click", () => {
  state.members.forEach((m) => (m.excluded = true));
  saveState();
  renderAll();
});

document.getElementById("search-input").addEventListener("input", renderMemberGroups);

document.getElementById("add-member-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = document.getElementById("add-member-input");
  const name = input.value.trim();
  if (!name) return;
  if (state.members.some((m) => m.name === name)) {
    alert("同じ名前のメンバーが既に登録されています。");
    return;
  }
  state.members.push({ name, debutYear: "custom", excluded: false });
  saveState();
  input.value = "";
  renderAll();
});

renderAll();
