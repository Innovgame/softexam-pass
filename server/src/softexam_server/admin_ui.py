"""Zero-dependency single-page Developer Split-Screen Proofing & Canary Release Console HTML."""

from __future__ import annotations

ADMIN_CONSOLE_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>软考通关 · 左右分屏 PDF 校对与灰度发布台</title>
<style>
  :root {
    --bg: #0b0c10;
    --surface: #14161d;
    --surface-2: #1c1f29;
    --border: rgba(255, 255, 255, 0.1);
    --text: #f3f5f8;
    --muted: #98a2b3;
    --brand: #0a84ff;
    --green: #30d158;
    --amber: #ff9f0a;
    --red: #ff453a;
    --purple: #bf5af2;
    --radius: 12px;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Helvetica Neue", sans-serif;
    background: var(--bg);
    color: var(--text);
    height: 100vh;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 12px 20px;
    background: rgba(20, 22, 29, 0.92);
    border-bottom: 1px solid var(--border);
    flex-shrink: 0;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 700;
    font-size: 15px;
  }
  .brand-pill {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(10, 132, 255, 0.18);
    color: #64b5ff;
    border: 1px solid rgba(10, 132, 255, 0.35);
  }
  .tabs {
    display: flex;
    gap: 6px;
  }
  .tab-btn {
    border: 1px solid transparent;
    background: transparent;
    color: var(--muted);
    padding: 7px 14px;
    border-radius: 9px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .tab-btn.active {
    background: var(--surface-2);
    color: var(--text);
    border-color: var(--border);
  }
  .auth-box {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  input, select, textarea {
    background: var(--surface-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 7px 10px;
    font-size: 13px;
    font-family: inherit;
  }
  input:focus, select:focus, textarea:focus {
    outline: 2px solid var(--brand);
    border-color: transparent;
  }
  button {
    cursor: pointer;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text);
    border-radius: 8px;
    padding: 7px 12px;
    font-size: 13px;
    font-weight: 600;
  }
  button:hover { filter: brightness(1.12); }
  .btn-primary { background: var(--brand); border-color: var(--brand); color: #fff; }
  .btn-green { background: #1e7e38; border-color: var(--green); color: #fff; }
  .btn-amber { background: #8a5600; border-color: var(--amber); color: #fff; }
  .btn-red { background: #8f1d18; border-color: var(--red); color: #fff; }
  main {
    flex: 1;
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }
  .view {
    display: none;
    flex: 1;
    overflow: hidden;
  }
  .view.active { display: flex; flex-direction: column; }
  .toolbar {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
    padding: 10px 20px;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    flex-shrink: 0;
  }
  .kbd-hint {
    margin-left: auto;
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 12px;
    color: var(--muted);
  }
  kbd {
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 2px 6px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    color: var(--text);
    font-size: 11px;
  }
  .split {
    flex: 1;
    display: grid;
    grid-template-columns: 1fr 1fr;
    overflow: hidden;
  }
  .pane {
    overflow: auto;
    padding: 16px 20px;
    border-right: 1px solid var(--border);
  }
  .pane:last-child { border-right: none; }
  .preview-controls {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 12px;
    flex-wrap: wrap;
  }
  .preview-stage {
    background: #07080a;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    min-height: 480px;
    display: flex;
    align-items: flex-start;
    justify-content: center;
    overflow: auto;
    padding: 12px;
  }
  .preview-stage img {
    max-width: none;
    border-radius: 6px;
    box-shadow: 0 8px 30px rgba(0,0,0,0.45);
    transform-origin: top center;
  }
  .placeholder {
    padding: 36px 20px;
    text-align: center;
    color: var(--muted);
    line-height: 1.7;
    font-size: 13px;
  }
  .meta-row {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
    margin-bottom: 12px;
  }
  .field {
    display: flex;
    flex-direction: column;
    gap: 4px;
    margin-bottom: 10px;
  }
  .field label {
    font-size: 11px;
    color: var(--muted);
    font-weight: 600;
  }
  textarea.code-json {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
    line-height: 1.5;
    min-height: 220px;
    resize: vertical;
  }
  .badge {
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
  }
  .b-draft { background: rgba(255, 159, 10, 0.2); color: #ffb340; }
  .b-published { background: rgba(48, 209, 88, 0.2); color: #4ce370; }
  .b-archived { background: rgba(152, 162, 179, 0.2); color: #c0c8d6; }
  .b-canary { background: rgba(191, 90, 242, 0.2); color: #d68fff; }
  .action-bar {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--border);
  }
  .scroll-pad {
    flex: 1;
    overflow: auto;
    padding: 20px;
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 16px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
  }
  th, td {
    text-align: left;
    padding: 10px 8px;
    border-bottom: 1px solid var(--border);
    vertical-align: top;
  }
  th { color: var(--muted); font-size: 12px; font-weight: 600; }
  .toast {
    position: fixed;
    bottom: 20px;
    right: 20px;
    background: #1c1f29;
    border: 1px solid var(--brand);
    color: var(--text);
    padding: 10px 16px;
    border-radius: 10px;
    font-size: 13px;
    box-shadow: 0 10px 30px rgba(0,0,0,0.5);
    display: none;
    z-index: 999;
  }
  .toast.show { display: block; }
  .flags { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
  .flag-chip {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 6px;
    background: rgba(255, 69, 58, 0.16);
    color: #ff8a80;
    border: 1px solid rgba(255, 69, 58, 0.35);
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <span>软考通关 · 分屏校对发布台</span>
    <span class="brand-pill">1→15 黄金通关序</span>
  </div>
  <div class="tabs">
    <button class="tab-btn active" data-tab="proofing">1. 左右分屏校对</button>
    <button class="tab-btn" data-tab="feedback">2. 纠错致谢队列</button>
    <button class="tab-btn" data-tab="releases">3. 批量导入与灰度/回滚</button>
  </div>
  <div class="auth-box">
    <input id="adminKeyInput" type="password" placeholder="X-Admin-Key" style="width: 190px;" />
    <button class="btn-primary" id="saveKeyBtn">连接</button>
  </div>
</header>

<main>
  <!-- TAB 1: SPLIT-SCREEN PROOFING -->
  <section class="view active" id="view-proofing">
    <div class="toolbar">
      <select id="filterStatus">
        <option value="draft">待校对 (draft)</option>
        <option value="published">已发布 (published)</option>
        <option value="archived">已归档 (archived)</option>
        <option value="">全部状态</option>
      </select>
      <select id="filterChapter">
        <option value="">全部章节 (1-14)</option>
      </select>
      <input id="filterQuery" type="text" placeholder="搜索题干 / 考点 / UID..." style="width: 220px;" />
      <button id="reloadQueueBtn">刷新队列</button>
      <span id="queueCounter" style="font-size:12px; color:var(--muted);">0 / 0</span>
      <div class="kbd-hint">
        <span><kbd>Enter</kbd> 通过并下一题</span>
        <span><kbd>E</kbd> 聚焦编辑</span>
        <span><kbd>S</kbd> 跳过</span>
        <span><kbd>Esc</kbd> 退出编辑焦点</span>
      </div>
    </div>

    <div class="split">
      <!-- LEFT: SOURCE PDF PAGE / DIAGRAM PREVIEW -->
      <div class="pane">
        <div class="preview-controls">
          <strong style="font-size:13px;">左侧原 PDF 对照</strong>
          <select id="previewSource">
            <option value="questions">真题原页</option>
            <option value="analysis">解析原页</option>
          </select>
          <button id="prevPageBtn">上一页</button>
          <input id="previewPageInput" type="number" min="1" value="1" style="width:72px;" />
          <button id="nextPageBtn">下一页</button>
          <button id="zoomOutBtn">−</button>
          <span id="zoomLabel" style="font-size:12px;color:var(--muted);">100%</span>
          <button id="zoomInBtn">+</button>
          <span id="previewMeta" style="font-size:11px;color:var(--muted);margin-left:auto;"></span>
        </div>
        <div class="preview-stage" id="previewStage">
          <div class="placeholder">输入 Admin Key 并点击「连接」以加载待校对题目与源 PDF 预览。</div>
        </div>
      </div>

      <!-- RIGHT: STRUCTURED JSON & METADATA EDITOR -->
      <div class="pane">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
          <div>
            <code id="qUidLabel" style="font-size:12px;color:#64b5ff;">未选中题目</code>
            <span id="qStatusBadge" class="badge b-draft" style="margin-left:8px;">—</span>
          </div>
          <div style="display:flex;gap:6px;">
            <button id="prevItemBtn">← 上一题</button>
            <button id="nextItemBtn">下一题 (S) →</button>
          </div>
        </div>

        <div class="flags" id="qFlagsBox"></div>

        <div class="meta-row">
          <div class="field">
            <label>微考点 (topic_name)</label>
            <input id="edTopic" type="text" />
          </div>
          <div class="field">
            <label>重要度</label>
            <select id="edImportance">
              <option value="必背">必背</option>
              <option value="了解">了解</option>
            </select>
          </div>
          <div class="field">
            <label>考季 (exam_session)</label>
            <input id="edSession" type="text" placeholder="如 2023年下半年" />
          </div>
          <div class="field">
            <label>原卷题号 (exam_no)</label>
            <input id="edExamNo" type="number" min="1" max="100" />
          </div>
        </div>

        <div class="field">
          <label>题干 (shared_stem) — 按 E 快速聚焦</label>
          <textarea id="edStem" rows="4"></textarea>
        </div>

        <div class="field">
          <label>代码块 / 公式块 (code_block，可选)</label>
          <textarea id="edCode" rows="2" style="font-family:ui-monospace,monospace;"></textarea>
        </div>

        <div class="field">
          <label>子题 / 选项 / 答案 / 解析 JSON (sub_questions[])</label>
          <textarea id="edSubQuestions" class="code-json"></textarea>
        </div>

        <div class="action-bar">
          <button class="btn-green" id="approveBtn">✓ 通过发布并下一题 (Enter)</button>
          <button class="btn-primary" id="saveDraftBtn">保存为 draft</button>
          <button class="btn-amber" id="skipBtn">跳过下一题 (S)</button>
          <button class="btn-red" id="archiveBtn">归档 (archived)</button>
        </div>
      </div>
    </div>
  </section>

  <!-- TAB 2: FEEDBACK QUEUE -->
  <section class="view" id="view-feedback">
    <div class="toolbar">
      <select id="fbStatusFilter">
        <option value="pending">待处理 (pending)</option>
        <option value="resolved">已修正 (resolved)</option>
        <option value="">全部纠错</option>
      </select>
      <button id="reloadFeedbackBtn">刷新纠错队列</button>
      <span id="fbStatsLabel" style="font-size:12px;color:var(--muted);"></span>
    </div>
    <div class="scroll-pad">
      <div class="card">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>题目 / 章节</th>
              <th>类型与反馈内容</th>
              <th>建议答案</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody id="feedbackTbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 3: IMPORT & CANARY / PRODUCTION / ROLLBACK -->
  <section class="view" id="view-releases">
    <div class="scroll-pad">
      <div class="card">
        <h3 style="margin:0 0 10px;font-size:15px;">灰度发布与 3 秒回滚控制台</h3>
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px;">
          <span class="badge b-canary" id="activeCanaryBadge">Canary: —</span>
          <span class="badge b-published" id="activeProdBadge">Production: —</span>
          <span id="diskSnapshotsLabel" style="font-size:12px;color:var(--muted);"></span>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
          <input id="pubVersionInput" type="text" placeholder="可选版本号 (如 2026.05.2)" style="width:200px;" />
          <input id="pubNotesInput" type="text" placeholder="发布说明 (release_notes)" style="flex:1;min-width:240px;" />
          <button class="btn-amber" id="publishCanaryBtn">发布 Canary 测试灰度</button>
          <button class="btn-green" id="publishProdBtn">发布 Production 全量</button>
          <button class="btn-red" id="rollbackPrevBtn">回滚上一 Production 版</button>
        </div>
      </div>

      <div class="card">
        <h3 style="margin:0 0 10px;font-size:15px;">历史发布版本（保留最近 5 版磁盘快照）</h3>
        <table>
          <thead>
            <tr>
              <th>渠道</th>
              <th>版本号</th>
              <th>章节数</th>
              <th>发布说明</th>
              <th>状态</th>
              <th>磁盘快照</th>
              <th>时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody id="releasesTbody"></tbody>
        </table>
      </div>

      <div class="card">
        <h3 style="margin:0 0 10px;font-size:15px;">批量导入外部题库 JSON（stem_hash 精确去重 + 向量 &gt;0.93 疑似重复入 draft）</h3>
        <textarea id="importJsonInput" class="code-json" placeholder='粘贴标准题库 JSON：{"questions":[...]} 或 ETL 分章包或题目数组 [...]' style="width:100%;min-height:140px;"></textarea>
        <div style="display:flex;gap:10px;align-items:center;margin-top:10px;">
          <button class="btn-primary" id="runImportBtn">执行查重导入</button>
          <span id="importResultLabel" style="font-size:12px;color:var(--muted);"></span>
        </div>
      </div>
    </div>
  </section>
</main>

<div class="toast" id="toast"></div>

<script>
const CHAPTERS = [
  [1, "1. 计算机系统"], [2, "2. 程序设计语言"], [3, "3. 知识产权"], [4, "4. 数据库"],
  [5, "5. 面向对象"], [6, "6. UML"], [7, "7. 设计模式"], [8, "8. 操作系统"],
  [9, "9. 结构化开发"], [10, "10. 软件工程"], [11, "11. 信息安全"], [12, "12. 计算机网络"],
  [13, "13. 数据结构"], [14, "14. 算法"]
];

let adminKey = localStorage.getItem("softexam_admin_key") || "dev-admin-key-change-me";
let queueItems = [];
let queueTotal = 0;
let currentIdx = 0;
let currentZoom = 1.0;
let currentBlobUrl = null;

const $ = (id) => document.getElementById(id);

function showToast(msg, isErr = false) {
  const el = $("toast");
  el.textContent = msg;
  el.style.borderColor = isErr ? "var(--red)" : "var(--brand)";
  el.classList.add("show");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.remove("show"), 3200);
}

async function apiFetch(path, opts = {}) {
  const headers = Object.assign({ "X-Admin-Key": adminKey }, opts.headers || {});
  if (opts.body && typeof opts.body === "object" && !(opts.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.body);
  }
  const resp = await fetch(path, Object.assign({}, opts, { headers }));
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const errJson = await resp.json();
      detail = errJson.detail || JSON.stringify(errJson);
    } catch (_) {}
    throw new Error(detail);
  }
  return resp;
}

function initChapterFilter() {
  const sel = $("filterChapter");
  for (const [id, label] of CHAPTERS) {
    const opt = document.createElement("option");
    opt.value = String(id);
    opt.textContent = label;
    sel.appendChild(opt);
  }
}

async function loadQueue(jumpUid = null) {
  const params = new URLSearchParams();
  const st = $("filterStatus").value;
  const ch = $("filterChapter").value;
  const q = $("filterQuery").value.trim();
  if (st) params.set("status", st);
  if (ch) params.set("chapter_id", ch);
  if (q) params.set("q", q);
  params.set("page_size", "100");
  try {
    const resp = await apiFetch(`/api/v1/admin/questions?${params.toString()}`);
    const data = await resp.json();
    queueItems = data.items || [];
    queueTotal = data.total || 0;
    currentIdx = 0;
    if (jumpUid) {
      const found = queueItems.findIndex((x) => x.uid === jumpUid);
      if (found >= 0) currentIdx = found;
    }
    renderCurrentQuestion();
  } catch (err) {
    showToast(`加载题目队列失败: ${err.message}`, true);
  }
}

function renderCurrentQuestion() {
  $("queueCounter").textContent = queueItems.length
    ? `${currentIdx + 1} / ${queueItems.length}（总计 ${queueTotal}）`
    : `0 / 0`;

  const q = queueItems[currentIdx];
  if (!q) {
    $("qUidLabel").textContent = "当前筛选条件下暂无题目";
    $("qStatusBadge").textContent = "—";
    $("qFlagsBox").innerHTML = "";
    $("edStem").value = "";
    $("edCode").value = "";
    $("edSubQuestions").value = "[]";
    $("previewStage").innerHTML = `<div class="placeholder">当前队列为空。可切换状态筛选器查看 published 题目。</div>`;
    return;
  }

  $("qUidLabel").textContent = `${q.uid} · Ch${q.chapter_id} ${q.chapter_name}`;
  const badge = $("qStatusBadge");
  badge.textContent = q.status;
  badge.className = `badge b-${q.status}`;

  const flagsBox = $("qFlagsBox");
  flagsBox.innerHTML = "";
  (q.quality_flags || []).forEach((f) => {
    const chip = document.createElement("span");
    chip.className = "flag-chip";
    chip.textContent = f;
    flagsBox.appendChild(chip);
  });

  $("edTopic").value = q.topic_name || "";
  $("edImportance").value = q.importance === "了解" ? "了解" : "必背";
  $("edSession").value = q.exam_session || "";
  $("edExamNo").value = q.exam_no || "";
  $("edStem").value = q.shared_stem || "";
  $("edCode").value = q.code_block || "";
  $("edSubQuestions").value = JSON.stringify(q.sub_questions || [], null, 2);

  const defaultPage = (q.source_pages && q.source_pages.length > 0) ? q.source_pages[0] : 1;
  $("previewPageInput").value = String(defaultPage);
  loadSourcePreview();
}

async function loadSourcePreview() {
  const q = queueItems[currentIdx];
  if (!q) return;
  const src = $("previewSource").value;
  const page = Number($("previewPageInput").value) || 1;
  const stage = $("previewStage");
  stage.innerHTML = `<div class="placeholder">正在渲染原 PDF 第 ${page} 页…</div>`;

  if (currentBlobUrl) {
    URL.revokeObjectURL(currentBlobUrl);
    currentBlobUrl = null;
  }

  try {
    const resp = await apiFetch(
      `/api/v1/admin/questions/${encodeURIComponent(q.uid)}/source-preview?source=${src}&page=${page}&format=png`
    );
    const blob = await resp.blob();
    currentBlobUrl = URL.createObjectURL(blob);
    const srcKind = resp.headers.get("X-Preview-Source") || "pdf";
    const pdfName = decodeURIComponent(resp.headers.get("X-Preview-Pdf") || "");
    const totalP = resp.headers.get("X-Preview-Total-Pages") || "";
    $("previewMeta").textContent = srcKind === "pdf"
      ? `${pdfName} · p.${page}/${totalP}`
      : `回退已抽取插图 (${srcKind})`;
    stage.innerHTML = "";
    const img = document.createElement("img");
    img.src = currentBlobUrl;
    img.style.width = `${Math.round(currentZoom * 100)}%`;
    stage.appendChild(img);
  } catch (err) {
    $("previewMeta").textContent = "源 PDF 不可用";
    stage.innerHTML = `<div class="placeholder"><strong>无法加载源 PDF 预览</strong><br/>${err.message}<br/><span style="font-size:11px;">若在无原始 PDF 的云端部署，可直接在右侧校对结构化 JSON。</span></div>`;
  }
}

function applyZoom() {
  $("zoomLabel").textContent = `${Math.round(currentZoom * 100)}%`;
  const img = $("previewStage").querySelector("img");
  if (img) img.style.width = `${Math.round(currentZoom * 100)}%`;
}

async function patchCurrentQuestion(nextStatus, advanceAfter = false) {
  const q = queueItems[currentIdx];
  if (!q) return;
  let parsedSub = null;
  try {
    parsedSub = JSON.parse($("edSubQuestions").value);
    if (!Array.isArray(parsedSub) || parsedSub.length === 0) {
      throw new Error("sub_questions 必须为非空数组");
    }
  } catch (err) {
    showToast(`sub_questions JSON 解析错误: ${err.message}`, true);
    return;
  }

  const payload = {
    topic_name: $("edTopic").value.trim(),
    importance: $("edImportance").value,
    exam_session: $("edSession").value.trim() || null,
    exam_no: $("edExamNo").value ? Number($("edExamNo").value) : null,
    shared_stem: $("edStem").value.trim(),
    code_block: $("edCode").value.trim() || null,
    sub_questions: parsedSub,
    status: nextStatus
  };

  try {
    const resp = await apiFetch(`/api/v1/admin/questions/${encodeURIComponent(q.uid)}`, {
      method: "PATCH",
      body: payload
    });
    const updated = await resp.json();
    queueItems[currentIdx] = updated;
    showToast(`已保存 ${updated.uid} → ${updated.status}`);
    if (advanceAfter) {
      if (currentIdx + 1 < queueItems.length) {
        currentIdx += 1;
        renderCurrentQuestion();
      } else {
        showToast("已到达当前队列末尾！");
        renderCurrentQuestion();
      }
    } else {
      renderCurrentQuestion();
    }
  } catch (err) {
    showToast(`保存失败: ${err.message}`, true);
  }
}

async function loadFeedback() {
  const st = $("fbStatusFilter").value;
  const qs = st ? `?status=${encodeURIComponent(st)}` : "";
  try {
    const resp = await apiFetch(`/api/v1/admin/feedback${qs}`);
    const data = await resp.json();
    $("fbStatsLabel").textContent = `总计 ${data.total} 条 · 待处理 ${data.pending_count} 条`;
    const tbody = $("feedbackTbody");
    tbody.innerHTML = "";
    (data.items || []).forEach((item) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>#${item.id}</td>
        <td>
          <code>${item.question_uid}</code><br/>
          <span style="font-size:11px;color:var(--muted);">Ch${item.chapter_id || "?"} · ${item.topic_name || ""}</span>
        </td>
        <td>
          <span class="badge b-draft">${item.report_type}</span>
          <div style="margin-top:4px;">${item.detail}</div>
          ${item.resolution_note ? `<div style="font-size:11px;color:var(--green);margin-top:4px;">处理备注: ${item.resolution_note}</div>` : ""}
        </td>
        <td>${item.suggested_answer || "—"}</td>
        <td><span class="badge ${item.status === "resolved" ? "b-published" : "b-draft"}">${item.status}</span></td>
        <td style="white-space:nowrap;">
          <button onclick="jumpToProof('${item.question_uid}')">去校对</button>
          ${item.status === "pending"
            ? `<button class="btn-green" onclick="resolveFeedback(${item.id})">采纳并致谢</button>`
            : ""}
        </td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    showToast(`加载纠错队列失败: ${err.message}`, true);
  }
}

window.jumpToProof = async (uid) => {
  switchTab("proofing");
  $("filterStatus").value = "";
  $("filterQuery").value = uid;
  await loadQueue(uid);
};

window.resolveFeedback = async (id) => {
  const note = prompt("可选：填写修正备注（留空使用默认致谢文案）", "已核对教材并完成修订") ?? "";
  try {
    const resp = await apiFetch(`/api/v1/admin/feedback/${id}/resolve`, {
      method: "POST",
      body: { status: "resolved", resolution_note: note, notify_user: true }
    });
    const data = await resp.json();
    showToast(data.notification_sent ? `已标记修正并发送致谢通知 (#${data.notification_id})` : "已标记修正");
    loadFeedback();
  } catch (err) {
    showToast(`处理纠错失败: ${err.message}`, true);
  }
};

async function loadReleases() {
  try {
    const resp = await apiFetch("/api/v1/admin/releases");
    const data = await resp.json();
    $("activeCanaryBadge").textContent = `Canary: ${data.active_canary_version || "无"}`;
    $("activeProdBadge").textContent = `Production: ${data.active_production_version || "无"}`;
    $("diskSnapshotsLabel").textContent = `磁盘快照 (${(data.retained_disk_snapshots || []).length}): ${(data.retained_disk_snapshots || []).join(", ") || "无"}`;

    const tbody = $("releasesTbody");
    tbody.innerHTML = "";
    (data.releases || []).forEach((rel) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><span class="badge ${rel.channel === "canary" ? "b-canary" : "b-published"}">${rel.channel}</span></td>
        <td><code>${rel.global_version}</code></td>
        <td>${rel.chapter_count}</td>
        <td>${rel.release_notes || "—"}</td>
        <td>${rel.is_active ? '<span class="badge b-published">ACTIVE</span>' : '<span class="badge b-archived">历史</span>'}</td>
        <td>${rel.has_disk_snapshot ? "✓ 可回滚" : "仅元数据"}</td>
        <td style="font-size:11px;color:var(--muted);">${new Date(rel.created_at).toLocaleString()}</td>
        <td>
          ${!rel.is_active
            ? `<button class="btn-amber" onclick="rollbackToVersion('${rel.global_version}', '${rel.channel}')">回滚到此版</button>`
            : "当前生效"}
        </td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    showToast(`加载发布记录失败: ${err.message}`, true);
  }
}

async function triggerPublish(mode, targetVersion = null, channel = "production") {
  try {
    const body = {
      mode,
      target_version: targetVersion || $("pubVersionInput").value.trim() || null,
      release_notes: $("pubNotesInput").value.trim(),
      channel
    };
    const resp = await apiFetch("/api/v1/admin/publish", { method: "POST", body });
    const data = await resp.json();
    showToast(
      `${mode.toUpperCase()} 成功: ${data.global_version} (${data.chapter_count}章, ${data.manifest_bytes}B, ${data.elapsed_ms}ms)`
    );
    loadReleases();
  } catch (err) {
    showToast(`发布/回滚失败: ${err.message}`, true);
  }
}

window.rollbackToVersion = (ver, channel) => {
  if (!confirm(`确认将 ${channel} 渠道 3 秒原子回滚至版本 ${ver}？用户做题进度不受影响。`)) return;
  triggerPublish("rollback", ver, channel);
};

async function runImport() {
  let payload;
  try {
    payload = JSON.parse($("importJsonInput").value);
  } catch (err) {
    showToast(`导入 JSON 语法错误: ${err.message}`, true);
    return;
  }
  try {
    const resp = await apiFetch("/api/v1/admin/import", { method: "POST", body: payload });
    const data = await resp.json();
    $("importResultLabel").textContent =
      `接收 ${data.received_count} · 入库 ${data.imported_count} (published ${data.published_count} / draft ${data.draft_count}) · 精确重复跳过 ${data.exact_duplicate_count} · 向量疑似重复进 draft ${data.suspected_duplicate_count}`;
    showToast("批量查重导入完成");
  } catch (err) {
    showToast(`导入失败: ${err.message}`, true);
  }
}

function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${tabName}`));
  if (tabName === "feedback") loadFeedback();
  if (tabName === "releases") loadReleases();
}

// Keyboard shortcuts: Enter (Approve & Next), E (Focus Edit), S (Skip), Esc (Blur)
document.addEventListener("keydown", (ev) => {
  const proofingActive = $("view-proofing").classList.contains("active");
  if (!proofingActive) return;

  const tag = (document.activeElement && document.activeElement.tagName || "").toUpperCase();
  const isEditing = ["INPUT", "TEXTAREA", "SELECT"].includes(tag);

  if (ev.key === "Escape" && isEditing) {
    document.activeElement.blur();
    return;
  }
  if (isEditing) return;

  if (ev.key === "Enter") {
    ev.preventDefault();
    patchCurrentQuestion("published", true);
  } else if (ev.key === "e" || ev.key === "E") {
    ev.preventDefault();
    $("edStem").focus();
  } else if (ev.key === "s" || ev.key === "S") {
    ev.preventDefault();
    if (currentIdx + 1 < queueItems.length) {
      currentIdx += 1;
      renderCurrentQuestion();
    } else {
      showToast("已是最后一题");
    }
  }
});

// Wire controls
$("adminKeyInput").value = adminKey;
initChapterFilter();

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});
$("saveKeyBtn").addEventListener("click", () => {
  adminKey = $("adminKeyInput").value.trim();
  localStorage.setItem("softexam_admin_key", adminKey);
  loadQueue();
  showToast("已更新 Admin Key");
});
$("reloadQueueBtn").addEventListener("click", () => loadQueue());
$("filterStatus").addEventListener("change", () => loadQueue());
$("filterChapter").addEventListener("change", () => loadQueue());
$("prevItemBtn").addEventListener("click", () => {
  if (currentIdx > 0) { currentIdx -= 1; renderCurrentQuestion(); }
});
$("nextItemBtn").addEventListener("click", () => {
  if (currentIdx + 1 < queueItems.length) { currentIdx += 1; renderCurrentQuestion(); }
});
$("previewSource").addEventListener("change", loadSourcePreview);
$("previewPageInput").addEventListener("change", loadSourcePreview);
$("prevPageBtn").addEventListener("click", () => {
  const cur = Math.max(1, (Number($("previewPageInput").value) || 1) - 1);
  $("previewPageInput").value = String(cur);
  loadSourcePreview();
});
$("nextPageBtn").addEventListener("click", () => {
  const cur = (Number($("previewPageInput").value) || 1) + 1;
  $("previewPageInput").value = String(cur);
  loadSourcePreview();
});
$("zoomOutBtn").addEventListener("click", () => { currentZoom = Math.max(0.5, currentZoom - 0.25); applyZoom(); });
$("zoomInBtn").addEventListener("click", () => { currentZoom = Math.min(2.5, currentZoom + 0.25); applyZoom(); });
$("approveBtn").addEventListener("click", () => patchCurrentQuestion("published", true));
$("saveDraftBtn").addEventListener("click", () => patchCurrentQuestion("draft", false));
$("skipBtn").addEventListener("click", () => {
  if (currentIdx + 1 < queueItems.length) { currentIdx += 1; renderCurrentQuestion(); }
});
$("archiveBtn").addEventListener("click", () => patchCurrentQuestion("archived", true));
$("reloadFeedbackBtn").addEventListener("click", loadFeedback);
$("fbStatusFilter").addEventListener("change", loadFeedback);
$("publishCanaryBtn").addEventListener("click", () => triggerPublish("canary"));
$("publishProdBtn").addEventListener("click", () => triggerPublish("production"));
$("rollbackPrevBtn").addEventListener("click", () => triggerPublish("rollback", null, "production"));
$("runImportBtn").addEventListener("click", runImport);

// Auto-load on startup
loadQueue();
</script>
</body>
</html>
"""
