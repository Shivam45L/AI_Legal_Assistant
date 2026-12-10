const userIdInput = document.querySelector("#userId");
const uploadForm = document.querySelector("#uploadForm");
const fileInput = document.querySelector("#pdfFile");
const questionForm = document.querySelector("#questionForm");
const questionInput = document.querySelector("#question");
const askButton = document.querySelector("#askButton");
const activeDocumentContext = document.querySelector("#activeDocumentContext");
const documentName = document.querySelector("#documentName");
const documentStatus = document.querySelector("#documentStatus");
const statusDot = document.querySelector("#statusDot");
const uploadMessage = document.querySelector("#uploadMessage");
const conversation = document.querySelector("#conversation");
const summarizeButton = document.querySelector("#summarizeButton");
const summaryStatus = document.querySelector("#summaryStatus");
const summaryPoints = document.querySelector("#summaryPoints");
const perspectiveInput = document.querySelector("#perspective");
const analyzeIssuesButton = document.querySelector("#analyzeIssuesButton");
const issueStatus = document.querySelector("#issueStatus");
const issueFlags = document.querySelector("#issueFlags");
const extractedValues = document.querySelector("#extractedValues");
const compareDocumentA = document.querySelector("#compareDocumentA");
const compareDocumentB = document.querySelector("#compareDocumentB");
const compareButton = document.querySelector("#compareButton");
const refreshDocumentsButton = document.querySelector("#refreshDocumentsButton");
const comparisonStatus = document.querySelector("#comparisonStatus");
const comparisonResults = document.querySelector("#comparisonResults");
const documentsList = document.querySelector("#documentsList");
const documentSearch = document.querySelector("#documentSearch");
const documentCountLabel = document.querySelector("#documentCountLabel");
const totalDocuments = document.querySelector("#totalDocuments");
const readyDocuments = document.querySelector("#readyDocuments");
const processingDocuments = document.querySelector("#processingDocuments");

let activeDocumentId = null;
let activeComparisonId = null;
let ready = false;
let knownDocuments = [];
const USER_STORAGE_KEY = "lexai.workspaceUserId";
const DOCUMENT_STORAGE_KEY = "lexai.activeDocumentId";

function readSetting(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function saveSetting(key, value) {
  try { localStorage.setItem(key, value); } catch { /* storage may be disabled */ }
}

function removeSetting(key) {
  try { localStorage.removeItem(key); } catch { /* storage may be disabled */ }
}

function headers() {
  return { "X-User-ID": userIdInput.value.trim() };
}

function setStatus(status) {
  documentStatus.textContent = status;
  statusDot.className = "status-dot";
  if (status === "Ready") statusDot.classList.add("ready");
  if (status === "Processing") statusDot.classList.add("processing");
  if (status === "Error") statusDot.classList.add("error");
  ready = status === "Ready";
  askButton.disabled = !ready;
  summarizeButton.disabled = !ready;
  analyzeIssuesButton.disabled = !ready || !perspectiveInput.value;
}

function updateCompareButton() {
  const byId = new Map(knownDocuments.map(document => [document.document_id, document]));
  const a = byId.get(compareDocumentA.value);
  const b = byId.get(compareDocumentB.value);
  compareButton.disabled = !a || !b || a.document_id === b.document_id || a.status !== "Ready" || b.status !== "Ready";
}

async function refreshDocuments() {
  const previousA = compareDocumentA.value || readSetting("lexai.compareDocumentA") || "";
  const previousB = compareDocumentB.value || readSetting("lexai.compareDocumentB") || "";
  try {
    const response = await fetch("/documents", { headers: headers() });
    const documents = await response.json();
    if (!response.ok) throw new Error(documents.detail || "Could not load documents");
    knownDocuments = documents;
    totalDocuments.textContent = String(knownDocuments.length);
    readyDocuments.textContent = String(knownDocuments.filter(document => document.status === "Ready").length);
    processingDocuments.textContent = String(knownDocuments.filter(document => document.status === "Processing").length);
    renderDocuments();
    for (const select of [compareDocumentA, compareDocumentB]) {
      const previous = select === compareDocumentA ? previousA : previousB;
      select.replaceChildren(new Option("Choose a ready document", ""));
      for (const document of knownDocuments) {
        const option = new Option(`${document.filename} (${document.status})`, document.document_id);
        option.disabled = document.status !== "Ready";
        select.add(option);
      }
      if (knownDocuments.some(document => document.document_id === previous)) select.value = previous;
    }
    saveSetting("lexai.compareDocumentA", compareDocumentA.value);
    saveSetting("lexai.compareDocumentB", compareDocumentB.value);
    comparisonStatus.textContent = knownDocuments.length < 2
      ? "Upload two documents to compare them."
      : "Choose two Ready documents. Document A is compared against Document B.";
    updateCompareButton();
  } catch (error) {
    comparisonStatus.textContent = error.message;
    compareButton.disabled = true;
  }
}

function renderDocuments() {
  const query = documentSearch.value.trim().toLowerCase();
  const visibleDocuments = knownDocuments.filter(document => document.filename.toLowerCase().includes(query));
  documentsList.replaceChildren();
  documentCountLabel.textContent = `${visibleDocuments.length} ${visibleDocuments.length === 1 ? "file" : "files"}`;
  if (!visibleDocuments.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    const icon = document.createElement("span");
    icon.className = "empty-icon";
    icon.textContent = "▤";
    const title = document.createElement("strong");
    title.textContent = knownDocuments.length ? "No matching documents" : "No documents yet";
    const description = document.createElement("p");
    description.textContent = knownDocuments.length ? "Try another file name." : "Upload a PDF to begin your review.";
    empty.append(icon, title, description);
    documentsList.append(empty);
    return;
  }

  for (const item of visibleDocuments) {
    const row = document.createElement("article");
    row.className = `document-row${item.document_id === activeDocumentId ? " is-active" : ""}`;
    const fileIcon = document.createElement("span");
    fileIcon.className = "file-icon";
    fileIcon.textContent = "PDF";
    const details = document.createElement("div");
    details.className = "document-details";
    const name = document.createElement("strong");
    name.textContent = item.filename;
    details.append(name);
    const statusWrap = document.createElement("span");
    statusWrap.className = `status-label ${item.status.toLowerCase()}`;
    statusWrap.textContent = item.status;
    const select = document.createElement("button");
    select.className = "select-document";
    select.type = "button";
    select.textContent = "Use";
    select.setAttribute("aria-pressed", String(item.document_id === activeDocumentId));
    select.setAttribute("aria-label", `Select ${item.filename}`);
    select.addEventListener("click", () => selectDocument(item));
    row.append(fileIcon, details, statusWrap, select);
    documentsList.append(row);
  }
}

function selectDocument(item) {
  activeDocumentId = item.document_id;
  saveSetting(DOCUMENT_STORAGE_KEY, activeDocumentId);
  documentName.textContent = item.filename;
  activeDocumentContext.classList.remove("hidden");
  setStatus(item.status);
  summaryStatus.textContent = "Summarize this selected document when ready.";
  summaryPoints.replaceChildren();
  issueFlags.replaceChildren();
  extractedValues.textContent = "No values extracted yet.";
  issueStatus.textContent = "Choose Client or Vendor, then review risks.";
  conversation.replaceChildren();
  addMessage(`“${item.filename}” is selected. Ask a question or choose a review tool.`, "assistant");
  uploadMessage.textContent = item.status === "Ready" ? "Ready for review." : "Document processing is in progress.";
  uploadMessage.classList.remove("error");
  renderDocuments();
  if (item.status === "Processing") updateStatus();
}

compareDocumentA.addEventListener("change", updateCompareButton);
compareDocumentB.addEventListener("change", updateCompareButton);
compareDocumentA.addEventListener("change", () => {
  saveSetting("lexai.compareDocumentA", compareDocumentA.value);
  removeSetting("lexai.activeComparisonId");
  comparisonResults.replaceChildren();
});
compareDocumentB.addEventListener("change", () => {
  saveSetting("lexai.compareDocumentB", compareDocumentB.value);
  removeSetting("lexai.activeComparisonId");
  comparisonResults.replaceChildren();
});
refreshDocumentsButton.addEventListener("click", refreshDocuments);
documentSearch.addEventListener("input", renderDocuments);
userIdInput.addEventListener("change", () => {
  saveSetting(USER_STORAGE_KEY, userIdInput.value.trim() || "demo-user");
  activeDocumentId = null;
  removeSetting(DOCUMENT_STORAGE_KEY);
  ready = false;
  activeDocumentContext.classList.add("hidden");
  askButton.disabled = true;
  summarizeButton.disabled = true;
  analyzeIssuesButton.disabled = true;
  refreshDocuments();
});

const pageRoutes = {
  "/": { view: "dashboardPage", title: "Dashboard", dashboard: true },
  "/dashboard": { view: "dashboardPage", title: "Dashboard", dashboard: true },
  "/my-documents": { view: "documentsPage", title: "My documents" },
  "/document-analysis": { view: "analysisPage", title: "AI document analysis" },
  "/legal-assistant": { view: "assistantPage", title: "Legal assistant" },
  "/risk-assessment": { view: "riskPage", title: "Risk assessment" },
  "/document-comparison": { view: "comparisonPage", title: "Compare documents" },
};

function activateCurrentView() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  const route = pageRoutes[path];
  if (!route) {
    window.location.replace("/");
    return false;
  }
  document.querySelectorAll(".page-view").forEach(view => {
    view.classList.toggle("active", view.id === route.view);
  });
  document.querySelectorAll(".nav-link").forEach(link => {
    const active = link.dataset.route === (path === "/dashboard" ? "/" : path);
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  document.querySelector("#pageTitle").textContent = route.title;
  document.title = `${route.title} — LexAI`;
  document.body.classList.toggle("dashboard-route", Boolean(route.dashboard));
  return true;
}

async function initializePage() {
  userIdInput.value = readSetting(USER_STORAGE_KEY) || "demo-user";
  perspectiveInput.value = readSetting("lexai.perspective") || "";
  if (!activateCurrentView()) return;
  await refreshDocuments();

  const savedDocumentId = readSetting(DOCUMENT_STORAGE_KEY);
  if (!savedDocumentId) return;
  try {
    const response = await fetch(`/documents/${savedDocumentId}`, { headers: headers() });
    if (!response.ok) throw new Error("Saved document selection is unavailable");
    const savedDocument = await response.json();
    activeDocumentId = savedDocument.document_id;
    documentName.textContent = savedDocument.filename;
    documentStatus.textContent = savedDocument.status;
    activeDocumentContext.classList.remove("hidden");
    setStatus(savedDocument.status);
    renderDocuments();
    if (savedDocument.status === "Processing") await updateStatus();
  } catch {
    activeDocumentId = null;
    ready = false;
    removeSetting(DOCUMENT_STORAGE_KEY);
    activeDocumentContext.classList.add("hidden");
  }
  await restoreCurrentPageData();
}

async function restoreCurrentPageData() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  if (path === "/document-analysis" && activeDocumentId && ready) {
    try {
      const response = await fetch(`/documents/${activeDocumentId}/summary`, { headers: headers() });
      const state = await response.json();
      if (!response.ok) throw new Error(state.detail || "Could not load saved summary");
      if (state.status === "Ready") {
        renderSummary(state.points || []);
        summaryStatus.textContent = state.points?.length ? "Saved summary" : "No clauses were extracted.";
      } else if (state.status === "Processing") {
        await pollSummary();
      } else if (state.status === "Error") {
        summaryStatus.textContent = state.error || "Summary failed.";
      }
    } catch (error) {
      summaryStatus.textContent = error.message;
    }
  }

  if (path === "/risk-assessment" && activeDocumentId && ready && perspectiveInput.value) {
    try {
      const response = await fetch(`/documents/${activeDocumentId}/issues?perspective=${encodeURIComponent(perspectiveInput.value)}`, { headers: headers() });
      const state = await response.json();
      if (!response.ok) throw new Error(state.detail || "Could not load saved risk review");
      if (state.status === "Ready") {
        renderIssueAnalysis(state);
        issueStatus.textContent = `${state.flags.length} issue(s) for the ${perspectiveInput.value} perspective.`;
      } else if (state.status === "Processing") {
        await pollIssueAnalysis();
      } else if (state.status === "Error") {
        issueStatus.textContent = state.error || "Issue analysis failed.";
      }
    } catch (error) {
      issueStatus.textContent = error.message;
    }
  }

  if (path === "/document-comparison") {
    const comparisonId = readSetting("lexai.activeComparisonId");
    if (!comparisonId) return;
    try {
      const response = await fetch(`/comparisons/${comparisonId}`, { headers: headers() });
      const state = await response.json();
      if (!response.ok) throw new Error(state.detail || "Could not load saved comparison");
      if (state.document_a_id !== compareDocumentA.value || state.document_b_id !== compareDocumentB.value) return;
      activeComparisonId = comparisonId;
      if (state.status === "Ready") {
        comparisonStatus.textContent = `Saved comparison: ${state.results.length} clause result(s).`;
        renderComparison(state);
      } else if (state.status === "Processing") {
        await pollComparison(comparisonId);
      } else if (state.status === "Error") {
        comparisonStatus.textContent = state.error || "Comparison failed.";
      }
    } catch (error) {
      comparisonStatus.textContent = error.message;
    }
  }
}

function renderComparison(state) {
  comparisonResults.replaceChildren();
  for (const result of state.results || []) {
    const card = document.createElement("article");
    card.className = `comparison-result comparison-${result.status}`;
    const heading = document.createElement("div");
    heading.className = "comparison-result-heading";
    const title = document.createElement("strong");
    title.textContent = result.title;
    const badge = document.createElement("span");
    badge.className = `change-badge change-${result.status}`;
    badge.textContent = result.status;
    heading.append(title, badge);
    const summary = document.createElement("p");
    summary.textContent = result.summary;
    const favors = document.createElement("p");
    favors.className = "comparison-favors";
    favors.textContent = `Favors: ${result.who_favors || "unclear"}${result.reason ? ` — ${result.reason}` : ""}`;
    card.append(heading, summary, favors);

    for (const [side, ref] of [["A", result.document_a_clause], ["B", result.document_b_clause]]) {
      const source = document.createElement("div");
      source.className = "comparison-source";
      const label = document.createElement("span");
      const documentId = side === "A" ? state.document_a_id : state.document_b_id;
      const selected = knownDocuments.find(item => item.document_id === documentId);
      label.textContent = `${side}: ${selected ? selected.filename : `Document ${side}`}`;
      source.append(label);
      if (ref) {
        const link = document.createElement("a");
        link.className = "page-link";
        link.href = ref.page_url;
        link.textContent = `Open page ${ref.page_number}`;
        link.addEventListener("click", event => {
          event.preventDefault();
          openPdfPage(ref.page_url, ref.page_number, card);
        });
        const excerpt = document.createElement("details");
        const summaryLabel = document.createElement("summary");
        summaryLabel.textContent = "Clause text";
        const clauseText = document.createElement("p");
        clauseText.textContent = ref.text;
        excerpt.append(summaryLabel, clauseText);
        source.append(link, excerpt);
      } else {
        const absent = document.createElement("span");
        absent.className = "comparison-absent";
        absent.textContent = "No matching clause";
        source.append(absent);
      }
      card.append(source);
    }
    comparisonResults.append(card);
  }
}

async function pollComparison(comparisonId) {
  while (activeComparisonId === comparisonId) {
    const response = await fetch(`/comparisons/${comparisonId}`, { headers: headers() });
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not get comparison status");
    if (state.status === "Ready") {
      comparisonStatus.textContent = `Comparison ready: ${state.results.length} clause result(s).`;
      renderComparison(state);
      return;
    }
    if (state.status === "Error") throw new Error(state.error || "Comparison failed");
    comparisonStatus.textContent = "Comparing matched clauses…";
    await new Promise(resolve => setTimeout(resolve, 1500));
  }
}

compareButton.addEventListener("click", async () => {
  if (compareButton.disabled) return;
  comparisonResults.replaceChildren();
  comparisonStatus.textContent = "Starting comparison…";
  compareButton.disabled = true;
  try {
    const response = await fetch("/comparisons", {
      method: "POST",
      headers: { ...headers(), "Content-Type": "application/json" },
      body: JSON.stringify({
        document_a_id: compareDocumentA.value,
        document_b_id: compareDocumentB.value,
      }),
    });
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not start comparison");
    activeComparisonId = state.comparison_id;
    saveSetting("lexai.activeComparisonId", activeComparisonId);
    if (state.status === "Ready") {
      comparisonStatus.textContent = `Comparison ready: ${state.results.length} clause result(s).`;
      renderComparison(state);
    } else {
      await pollComparison(activeComparisonId);
    }
  } catch (error) {
    comparisonStatus.textContent = error.message;
  } finally {
    updateCompareButton();
  }
});

function renderIssueAnalysis(state) {
  issueFlags.replaceChildren();
  for (const flag of state.flags || []) {
    const card = document.createElement("article");
    card.className = "issue-flag";
    const heading = document.createElement("div");
    heading.className = "issue-flag-heading";
    const title = document.createElement("strong");
    title.textContent = flag.title;
    const severity = document.createElement("span");
    const severityKey = String(flag.severity || "").trim().toLowerCase();
    const severityLabels = {
      high: { label: "▲ High", className: "high" },
      medium: { label: "◆ Medium", className: "medium" },
      low: { label: "● Low", className: "low" },
    };
    const severityDisplay = severityLabels[severityKey] || { label: "• Review", className: "unknown" };
    severity.className = `severity severity-${severityDisplay.className}`;
    severity.textContent = severityDisplay.label;
    heading.append(title, severity);
    const description = document.createElement("p");
    description.textContent = flag.description;
    const evidence = document.createElement("blockquote");
    evidence.textContent = flag.evidence;
    card.append(heading, description, evidence);
    for (const ref of flag.references || []) {
      const link = document.createElement("a");
      link.className = "page-link issue-page-link";
      link.href = ref.page_url;
      link.textContent = `Open page ${ref.page_number}`;
      link.addEventListener("click", event => {
        event.preventDefault();
        openPdfPage(ref.page_url, ref.page_number, card);
      });
      card.append(link);
    }
    issueFlags.append(card);
  }
  extractedValues.textContent = JSON.stringify(state.extracted_values || [], null, 2);
}

async function pollIssueAnalysis() {
  const perspective = perspectiveInput.value;
  while (activeDocumentId && perspective === perspectiveInput.value) {
    const url = `/documents/${activeDocumentId}/issues?perspective=${encodeURIComponent(perspective)}`;
    const response = await fetch(url, { headers: headers() });
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not read issue analysis status");
    issueStatus.textContent = state.status === "Processing" ? "Reviewing clauses…" :
      state.status === "Ready" ? `${state.flags.length} issue(s) found for the ${perspective} perspective.` :
      state.status === "Error" ? `Issue analysis failed: ${state.error || "unknown error"}` : "Preparing issue analysis…";
    if (state.status === "Ready") {
      renderIssueAnalysis(state);
      return;
    }
    if (state.status === "Error") return;
    await new Promise(resolve => setTimeout(resolve, 1500));
  }
}

perspectiveInput.addEventListener("change", () => {
  saveSetting("lexai.perspective", perspectiveInput.value);
  issueFlags.replaceChildren();
  extractedValues.textContent = "No values extracted yet.";
  issueStatus.textContent = perspectiveInput.value ? "Analyze to see risks from your perspective." : "Choose Client or Vendor after the PDF is ready.";
  analyzeIssuesButton.disabled = !ready || !perspectiveInput.value;
});

analyzeIssuesButton.addEventListener("click", async () => {
  if (!activeDocumentId || !ready || !perspectiveInput.value) return;
  const perspective = perspectiveInput.value;
  analyzeIssuesButton.disabled = true;
  issueStatus.textContent = "Starting clause review…";
  issueFlags.replaceChildren();
  try {
    const response = await fetch(`/documents/${activeDocumentId}/issues`, {
      method: "POST",
      headers: { ...headers(), "Content-Type": "application/json" },
      body: JSON.stringify({ perspective }),
    });
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not start issue analysis");
    if (state.status === "Ready") {
      renderIssueAnalysis(state);
      issueStatus.textContent = `${state.flags.length} issue(s) found for the ${perspective} perspective.`;
    } else {
      await pollIssueAnalysis();
    }
  } catch (error) {
    issueStatus.textContent = error.message;
  } finally {
    analyzeIssuesButton.disabled = !ready || !perspectiveInput.value;
  }
});

async function openPdfPage(path, page, container) {
  try {
    const response = await fetch(path, { headers: headers() });
    if (!response.ok) throw new Error("Could not open the source PDF");
    const blobUrl = URL.createObjectURL(await response.blob());
    window.open(`${blobUrl}#page=${page}`, "_blank", "noopener");
  } catch (error) {
    container.append(document.createTextNode(` ${error.message}`));
  }
}

function renderSummary(points) {
  summaryPoints.replaceChildren();
  for (const point of points) {
    const item = document.createElement("article");
    item.className = "summary-point";
    const text = document.createElement("p");
    text.textContent = point.text;
    item.append(text);
    const refs = document.createElement("div");
    refs.className = "summary-refs";
    for (const ref of point.clause_refs || []) {
      const link = document.createElement("a");
      link.className = "page-link";
      link.href = ref.page_url;
      link.textContent = `${ref.clause_type} · page ${ref.page_number}`;
      link.addEventListener("click", event => {
        event.preventDefault();
        openPdfPage(ref.page_url, ref.page_number, item);
      });
      refs.append(link);
    }
    item.append(refs);
    summaryPoints.append(item);
  }
}

async function pollSummary() {
  while (activeDocumentId) {
    const response = await fetch(`/documents/${activeDocumentId}/summary`, { headers: headers() });
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not read summary status");
    summaryStatus.textContent = state.status === "Processing" ? "Summarizing clauses…" :
      state.status === "Ready" ? (state.points.length ? "Summary ready" : "No clauses were extracted.") :
      state.status === "Error" ? `Summary failed: ${state.error || "unknown error"}` : "Preparing summary…";
    if (state.status === "Ready") {
      renderSummary(state.points);
      return;
    }
    if (state.status === "Error") return;
    await new Promise(resolve => setTimeout(resolve, 1500));
  }
}

summarizeButton.addEventListener("click", async () => {
  if (!activeDocumentId || !ready) return;
  summarizeButton.disabled = true;
  summaryStatus.textContent = "Starting clause summaries…";
  summaryPoints.replaceChildren();
  try {
    const response = await fetch(`/documents/${activeDocumentId}/summary`, {
      method: "POST", headers: headers(),
    });
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not start summarization");
    if (state.status === "Ready") {
      summaryStatus.textContent = state.points.length ? "Summary ready" : "No clauses were extracted.";
      renderSummary(state.points);
    } else {
      await pollSummary();
    }
  } catch (error) {
    summaryStatus.textContent = error.message;
  } finally {
    summarizeButton.disabled = !ready;
  }
});

function addMessage(text, role) {
  if (conversation.querySelector(".welcome-card")) conversation.replaceChildren();
  const row = document.createElement("div");
  row.className = `message-row ${role}`;
  const label = document.createElement("span");
  label.className = "message-label";
  label.textContent = role === "user" ? "YOU" : "ASSISTANT";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  row.append(label, bubble);
  conversation.append(row);
  conversation.scrollTop = conversation.scrollHeight;
  return row;
}

async function updateStatus() {
  while (activeDocumentId) {
    try {
      const response = await fetch(`/documents/${activeDocumentId}`, { headers: headers() });
      if (!response.ok) throw new Error("Could not get document status");
      const document = await response.json();
      setStatus(document.status);
      if (document.status === "Ready") {
        uploadMessage.textContent = "Your document is ready for questions.";
        refreshDocuments();
        return;
      }
      if (document.status === "Error") {
        uploadMessage.textContent = "The PDF could not be processed.";
        uploadMessage.classList.add("error");
        refreshDocuments();
        return;
      }
    } catch (error) {
      uploadMessage.textContent = error.message;
      uploadMessage.classList.add("error");
      return;
    }
    await new Promise(resolve => setTimeout(resolve, 1500));
  }
}

uploadForm.addEventListener("submit", async event => {
  event.preventDefault();
  const file = fileInput.files[0];
  if (!file) return;
  if (!userIdInput.value.trim()) {
    uploadMessage.textContent = "Enter your user ID first.";
    uploadMessage.classList.add("error");
    return;
  }

  const button = uploadForm.querySelector("button");
  button.disabled = true;
  uploadMessage.classList.remove("error");
  uploadMessage.textContent = "Uploading PDF…";
  const form = new FormData();
  form.append("file", file);

  try {
    const response = await fetch("/documents", { method: "POST", headers: headers(), body: form });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Upload failed");
    activeDocumentId = result.document_id;
    saveSetting(DOCUMENT_STORAGE_KEY, activeDocumentId);
    summaryPoints.replaceChildren();
    summaryStatus.textContent = "Available when document processing finishes.";
    issueFlags.replaceChildren();
    issueStatus.textContent = "Choose Client or Vendor after the PDF is ready.";
    extractedValues.textContent = "No values extracted yet.";
    documentName.textContent = file.name;
    activeDocumentContext.classList.remove("hidden");
    setStatus(result.status);
    await refreshDocuments();
    conversation.replaceChildren();
    addMessage(`I’m processing “${file.name}”. You can ask questions when it is ready.`, "assistant");
    await updateStatus();
    await refreshDocuments();
  } catch (error) {
    uploadMessage.textContent = error.message;
    uploadMessage.classList.add("error");
  } finally {
    button.disabled = false;
  }
});

questionForm.addEventListener("submit", async event => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question || !activeDocumentId || !ready) return;
  addMessage(question, "user");
  questionInput.value = "";
  askButton.disabled = true;

  try {
    const response = await fetch("/questions", {
      method: "POST",
      headers: { ...headers(), "Content-Type": "application/json" },
      body: JSON.stringify({ document_id: activeDocumentId, question }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Could not get an answer");
    addMessage(result.answer || "not found", "assistant");
    for (const citation of result.citations || []) {
      const card = document.createElement("div");
      card.className = "citation";
      const head = document.createElement("div");
      head.className = "citation-head";
      const link = document.createElement("a");
      link.className = "page-link";
      link.href = citation.page_url;
      link.textContent = `Open page ${citation.page_number}`;
      link.addEventListener("click", async clickEvent => {
        clickEvent.preventDefault();
        openPdfPage(citation.page_url, citation.page_number, card);
      });
      head.append(link);
      const snippet = document.createElement("div");
      snippet.textContent = citation.snippet;
      card.append(head, snippet);
      conversation.append(card);
    }
    conversation.scrollTop = conversation.scrollHeight;
  } catch (error) {
    addMessage(error.message, "assistant");
  } finally {
    askButton.disabled = !ready;
  }
});

questionInput.addEventListener("input", () => {
  questionInput.style.height = "auto";
  questionInput.style.height = `${Math.min(questionInput.scrollHeight, 100)}px`;
});

initializePage();
