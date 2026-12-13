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
const attentionDocumentsCount = document.querySelector("#attentionDocuments");
const dashboardGreeting = document.querySelector("#dashboardGreeting");
const dashboardGetStarted = document.querySelector("#dashboardGetStarted");
const continuePanel = document.querySelector("#continuePanel");
const recentPanel = document.querySelector("#recentPanel");
const recentDocuments = document.querySelector("#recentDocuments");
const attentionPanel = document.querySelector("#attentionPanel");
const attentionList = document.querySelector("#attentionList");
const logoutButton = document.querySelector("#logoutButton");

let activeDocumentId = null;
let activeComparisonId = null;
let ready = false;
let knownDocuments = [];
let dashboardRefreshTimer = null;
let documentsRefreshInFlight = false;
let dashboardRenderSequence = 0;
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

function clearLexaiStorage() {
  try {
    for (let index = localStorage.length - 1; index >= 0; index -= 1) {
      const key = localStorage.key(index);
      if (key && key.startsWith("lexai.")) localStorage.removeItem(key);
    }
  } catch { /* storage may be disabled */ }
}

async function apiFetch(...args) {
  const response = await fetch(...args);
  if (response.status === 401) {
    clearLexaiStorage();
    window.location.replace("/login");
  }
  return response;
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
  if (documentsRefreshInFlight) return;
  documentsRefreshInFlight = true;
  const previousA = compareDocumentA.value || readSetting("lexai.compareDocumentA") || "";
  const previousB = compareDocumentB.value || readSetting("lexai.compareDocumentB") || "";
  try {
    const response = await apiFetch("/documents");
    const documents = await response.json();
    if (!response.ok) throw new Error(documents.detail || "Could not load documents");
    knownDocuments = documents;
    totalDocuments.textContent = String(knownDocuments.length);
    readyDocuments.textContent = String(knownDocuments.filter(document => document.status === "Ready").length);
    processingDocuments.textContent = String(knownDocuments.filter(document => document.status === "Processing").length);
    attentionDocumentsCount.textContent = String(knownDocuments.filter(document => document.status === "Error").length);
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
  } finally {
    documentsRefreshInFlight = false;
    renderDashboard();
    syncDashboardRefreshTimer();
  }
}

function isDashboardRoute() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  return path === "/" || path === "/dashboard";
}

function syncDashboardRefreshTimer() {
  const shouldRefresh = isDashboardRoute() && knownDocuments.some(item => item.status === "Processing");
  if (shouldRefresh && dashboardRefreshTimer === null) {
    dashboardRefreshTimer = window.setInterval(() => {
      if (!documentsRefreshInFlight) refreshDocuments();
    }, 3000);
  } else if (!shouldRefresh && dashboardRefreshTimer !== null) {
    window.clearInterval(dashboardRefreshTimer);
    dashboardRefreshTimer = null;
  }
}

function dashboardStatusLabel(status) {
  const label = document.createElement("span");
  label.className = `status-label ${String(status || "").toLowerCase()}`;
  label.textContent = status || "Unknown";
  return label;
}

function dashboardUploadedDate(documentItem) {
  const time = document.createElement("time");
  time.className = "dashboard-uploaded-date";
  const date = new Date(documentItem.created_at || "");
  if (Number.isNaN(date.getTime())) {
    time.textContent = "Upload date unavailable";
  } else {
    time.dateTime = date.toISOString();
    time.textContent = `Uploaded ${date.toLocaleDateString(undefined, {
      year: "numeric", month: "short", day: "numeric",
    })}`;
  }
  return time;
}

function readableState(state) {
  const value = String(state || "NotStarted");
  if (value === "NotStarted") return "Not started";
  return value.charAt(0).toUpperCase() + value.slice(1).toLowerCase();
}

async function readDashboardState(url) {
  try {
    const response = await apiFetch(url);
    const state = await response.json();
    return response.ok ? state : { status: "Error" };
  } catch {
    return { status: "Error" };
  }
}

function renderContinueCard(selectedDocument) {
  continuePanel.replaceChildren();
  const heading = document.createElement("div");
  heading.className = "dashboard-panel-heading";
  const titleGroup = document.createElement("div");
  const eyebrow = document.createElement("p");
  eyebrow.className = "eyebrow";
  eyebrow.textContent = "SELECTED DOCUMENT";
  const title = document.createElement("h3");
  title.id = "continueTitle";
  title.textContent = "Continue where you left off";
  titleGroup.append(eyebrow, title);
  heading.append(titleGroup);
  continuePanel.append(heading);

  if (!selectedDocument) {
    const message = document.createElement("p");
    message.className = "dashboard-empty-selection";
    message.textContent = "Choose a document to continue your review.";
    const link = document.createElement("a");
    link.className = "button button-primary";
    link.href = "/my-documents";
    link.textContent = "Choose a document";
    continuePanel.append(message, link);
    return;
  }

  const documentTitle = document.createElement("h4");
  documentTitle.className = "dashboard-selected-name";
  documentTitle.textContent = selectedDocument.filename;
  const meta = document.createElement("div");
  meta.className = "dashboard-selected-meta";
  meta.append(dashboardStatusLabel(selectedDocument.status), dashboardUploadedDate(selectedDocument));
  continuePanel.append(documentTitle, meta);

  const actions = document.createElement("nav");
  actions.className = "dashboard-feature-links";
  actions.setAttribute("aria-label", "Continue with selected document");
  const links = [
    ["Ask a question", "/legal-assistant"],
    ["Summarize", "/document-analysis"],
    ["Review risks", "/risk-assessment"],
    ["Compare", "/document-comparison"],
  ];
  for (const [label, href] of links) {
    const link = document.createElement("a");
    link.href = href;
    link.textContent = label;
    actions.append(link);
  }
  continuePanel.append(actions);

  const stateList = document.createElement("div");
  stateList.className = "dashboard-review-states";
  const summary = document.createElement("p");
  summary.id = "dashboardSummaryState";
  summary.textContent = `Summary: ${selectedDocument.status === "Ready" ? "Loading…" : "Not started"}`;
  const risks = document.createElement("p");
  risks.id = "dashboardRiskState";
  risks.textContent = `Risk review: ${selectedDocument.status === "Ready" ? "Loading…" : "Not started"}`;
  stateList.append(summary, risks);
  continuePanel.append(stateList);
}

function renderRecentDocuments() {
  recentDocuments.replaceChildren();
  const newest = [...knownDocuments]
    .sort((left, right) => {
      const leftTime = Date.parse(left.created_at || "") || 0;
      const rightTime = Date.parse(right.created_at || "") || 0;
      return rightTime - leftTime;
    })
    .slice(0, 5);

  for (const item of newest) {
    const row = document.createElement("article");
    row.className = "dashboard-document-row";
    const details = document.createElement("div");
    details.className = "dashboard-document-details";
    const filename = document.createElement("strong");
    filename.textContent = item.filename;
    const meta = document.createElement("div");
    meta.className = "dashboard-document-meta";
    meta.append(dashboardStatusLabel(item.status), dashboardUploadedDate(item));
    details.append(filename, meta);
    const useButton = document.createElement("button");
    useButton.className = "select-document";
    useButton.type = "button";
    useButton.textContent = "Use";
    useButton.setAttribute("aria-label", `Use ${item.filename}`);
    useButton.addEventListener("click", () => selectDocument(item));
    row.append(details, useButton);
    recentDocuments.append(row);
  }
}

function renderAttentionDocuments() {
  attentionList.replaceChildren();
  const needsAttention = knownDocuments.filter(item => item.status === "Error" || item.status === "Processing");
  attentionPanel.classList.toggle("hidden", needsAttention.length === 0);
  for (const item of needsAttention) {
    const row = document.createElement("article");
    row.className = "dashboard-attention-row";
    const heading = document.createElement("div");
    heading.className = "dashboard-attention-heading";
    const filename = document.createElement("strong");
    filename.textContent = item.filename;
    heading.append(filename, dashboardStatusLabel(item.status));
    row.append(heading);
    if (item.status === "Error") {
      const error = document.createElement("p");
      error.className = "dashboard-processing-error";
      error.textContent = item.processing_error || "Document processing failed. Retry when ready.";
      const retry = document.createElement("button");
      retry.className = "button button-quiet document-retry";
      retry.type = "button";
      retry.textContent = "Retry";
      retry.setAttribute("aria-label", `Retry processing ${item.filename}`);
      retry.addEventListener("click", () => retryDocument(item));
      row.append(error, retry);
    }
    attentionList.append(row);
  }
}

async function renderDashboard() {
  if (!isDashboardRoute()) return;
  const renderId = ++dashboardRenderSequence;
  const hasDocuments = knownDocuments.length > 0;
  dashboardGetStarted.classList.toggle("hidden", hasDocuments);
  continuePanel.classList.toggle("hidden", !hasDocuments);
  recentPanel.classList.toggle("hidden", !hasDocuments);
  const selectedDocument = knownDocuments.find(item => item.document_id === activeDocumentId) || null;
  if (hasDocuments) {
    renderContinueCard(selectedDocument);
    renderRecentDocuments();
  } else {
    continuePanel.replaceChildren();
    recentDocuments.replaceChildren();
  }
  renderAttentionDocuments();

  if (!selectedDocument || selectedDocument.status !== "Ready") return;
  const [summaryState, clientRiskState, vendorRiskState] = await Promise.all([
    readDashboardState(`/documents/${selectedDocument.document_id}/summary`),
    readDashboardState(`/documents/${selectedDocument.document_id}/issues?perspective=client`),
    readDashboardState(`/documents/${selectedDocument.document_id}/issues?perspective=vendor`),
  ]);
  if (renderId !== dashboardRenderSequence || activeDocumentId !== selectedDocument.document_id) return;
  const summaryLabel = document.querySelector("#dashboardSummaryState");
  const riskLabel = document.querySelector("#dashboardRiskState");
  if (summaryLabel) summaryLabel.textContent = `Summary: ${readableState(summaryState.status)}`;
  if (riskLabel) {
    const riskStates = [clientRiskState.status, vendorRiskState.status];
    const riskStatus = riskStates.includes("Ready") ? "Ready" :
      riskStates.includes("Processing") ? "Processing" :
        riskStates.includes("Error") ? "Error" : "NotStarted";
    riskLabel.textContent = `Risk review: ${readableState(riskStatus)}`;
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
    const statusWrap = document.createElement("span");
    statusWrap.className = `status-label ${item.status.toLowerCase()}`;
    statusWrap.textContent = item.status;
    statusWrap.title = item.processing_error || `Status: ${item.status}`;
    details.append(name, statusWrap);
    if (item.status === "Error" && item.processing_error) {
      const error = document.createElement("small");
      error.className = "document-error";
      error.textContent = `Processing failed: ${item.processing_error}`;
      details.append(error);
    }
    const actions = document.createElement("div");
    actions.className = "document-actions";
    const select = document.createElement("button");
    select.className = "select-document";
    select.type = "button";
    select.textContent = "Use";
    select.setAttribute("aria-pressed", String(item.document_id === activeDocumentId));
    select.setAttribute("aria-label", `Select ${item.filename}`);
    select.addEventListener("click", () => selectDocument(item));
    actions.append(select);
    if (item.status === "Error") {
      const retry = document.createElement("button");
      retry.className = "document-action";
      retry.type = "button";
      retry.textContent = "Retry";
      retry.setAttribute("aria-label", `Retry processing ${item.filename}`);
      retry.addEventListener("click", () => retryDocument(item));
      actions.append(retry);
    }
    if (item.status === "Ready") {
      const rebuild = document.createElement("button");
      rebuild.className = "document-action";
      rebuild.type = "button";
      rebuild.textContent = "Rebuild index";
      rebuild.setAttribute("aria-label", `Rebuild search index for ${item.filename}`);
      rebuild.addEventListener("click", () => rebuildDocumentIndex(item));
      actions.append(rebuild);
    }
    const remove = document.createElement("button");
    remove.className = "document-action document-delete";
    remove.type = "button";
    remove.textContent = "Delete";
    remove.setAttribute("aria-label", `Delete ${item.filename}`);
    remove.addEventListener("click", () => removeDocument(item));
    actions.append(remove);
    row.append(fileIcon, details, actions);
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
  uploadMessage.textContent = item.status === "Ready" ? "Ready for review." :
    item.status === "Error" ? (item.processing_error || "Processing failed. Use Retry to try again.") :
      "Document processing is in progress.";
  uploadMessage.classList.remove("error");
  renderDocuments();
  renderDashboard();
  if (item.status === "Processing") updateStatus();
}

async function watchDocumentProcessing(documentId) {
  while (true) {
    const response = await apiFetch(`/documents/${documentId}`);
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not get document status");
    if (state.status !== "Processing") {
      await refreshDocuments();
      if (activeDocumentId === documentId) {
        setStatus(state.status);
        uploadMessage.textContent = state.status === "Ready"
          ? "Your document is ready for review."
          : `Processing failed: ${state.processing_error || "Unknown extraction or embedding error."}`;
        uploadMessage.classList.toggle("error", state.status === "Error");
      }
      return;
    }
    await new Promise(resolve => setTimeout(resolve, 1500));
  }
}

async function retryDocument(item) {
  const button = [...document.querySelectorAll(".document-retry")].find(
    candidate => candidate.getAttribute("aria-label") === `Retry processing ${item.filename}`
  );
  if (button) button.disabled = true;
  try {
    const response = await apiFetch(`/documents/${item.document_id}/retry`, { method: "POST" });
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not retry document processing");
    if (activeDocumentId === item.document_id) setStatus("Processing");
    uploadMessage.textContent = `Retrying processing for ${item.filename}…`;
    await refreshDocuments();
    await watchDocumentProcessing(item.document_id);
  } catch (error) {
    if (button) button.disabled = false;
    uploadMessage.textContent = error.message;
    uploadMessage.classList.add("error");
  }
}

async function rebuildDocumentIndex(item) {
  const button = [...documentsList.querySelectorAll("button")].find(
    candidate => candidate.getAttribute("aria-label") === `Rebuild search index for ${item.filename}`
  );
  if (button) button.disabled = true;
  try {
    const response = await apiFetch(`/documents/${item.document_id}/rebuild-index`, { method: "POST" });
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not rebuild the search index");
    if (activeDocumentId === item.document_id) setStatus("Processing");
    uploadMessage.textContent = `Rebuilding the search index for ${item.filename}…`;
    await refreshDocuments();
    await watchDocumentProcessing(item.document_id);
  } catch (error) {
    if (button) button.disabled = false;
    uploadMessage.textContent = error.message;
    uploadMessage.classList.add("error");
  }
}

async function removeDocument(item) {
  if (!window.confirm(`Delete “${item.filename}” and its saved clauses and search vectors? This cannot be undone.`)) return;
  try {
    const response = await apiFetch(`/documents/${item.document_id}`, { method: "DELETE" });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || "Could not delete document");
    }
    if (activeDocumentId === item.document_id) {
      activeDocumentId = null;
      ready = false;
      removeSetting(DOCUMENT_STORAGE_KEY);
      documentName.textContent = "No document selected";
      documentStatus.textContent = "Select a document";
      activeDocumentContext.classList.add("hidden");
      askButton.disabled = true;
      summarizeButton.disabled = true;
      analyzeIssuesButton.disabled = true;
    }
    if ([compareDocumentA.value, compareDocumentB.value].includes(item.document_id)) {
      removeSetting("lexai.activeComparisonId");
      comparisonResults.replaceChildren();
      activeComparisonId = null;
    }
    await refreshDocuments();
    renderDashboard();
    uploadMessage.textContent = `Deleted ${item.filename}.`;
    uploadMessage.classList.remove("error");
  } catch (error) {
    uploadMessage.textContent = error.message;
    uploadMessage.classList.add("error");
  }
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
  logoutButton.hidden = !route.dashboard;
  document.title = `${route.title} — LexAI`;
  document.body.classList.toggle("dashboard-route", Boolean(route.dashboard));
  syncDashboardRefreshTimer();
  return true;
}

async function loadDashboardGreeting() {
  try {
    const response = await apiFetch("/auth/me");
    const result = await response.json();
    if (!response.ok || !result.identifier) return;
    const identifier = result.identifier;
    const name = identifier.includes("@") ? identifier.split("@")[0] : identifier;
    dashboardGreeting.textContent = `Welcome back, ${name}`;
  } catch {
    dashboardGreeting.textContent = "Welcome back";
  }
}

async function initializePage() {
  perspectiveInput.value = readSetting("lexai.perspective") || "";
  if (!activateCurrentView()) return;
  await loadDashboardGreeting();
  await refreshDocuments();

  const savedDocumentId = readSetting(DOCUMENT_STORAGE_KEY);
  if (savedDocumentId) {
    try {
      const response = await apiFetch(`/documents/${savedDocumentId}`);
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
  renderDashboard();
}

async function restoreCurrentPageData() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  if (path === "/document-analysis" && activeDocumentId && ready) {
    try {
      const response = await apiFetch(`/documents/${activeDocumentId}/summary`);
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
      const response = await apiFetch(`/documents/${activeDocumentId}/issues?perspective=${encodeURIComponent(perspectiveInput.value)}`);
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
      const response = await apiFetch(`/comparisons/${comparisonId}`);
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
    const response = await apiFetch(`/comparisons/${comparisonId}`);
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
    const response = await apiFetch("/comparisons", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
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
    const response = await apiFetch(url);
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
    const response = await apiFetch(`/documents/${activeDocumentId}/issues`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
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
    const response = await apiFetch(path);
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
    const response = await apiFetch(`/documents/${activeDocumentId}/summary`);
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
    const response = await apiFetch(`/documents/${activeDocumentId}/summary`, { method: "POST" });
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
      const response = await apiFetch(`/documents/${activeDocumentId}`);
      if (!response.ok) throw new Error("Could not get document status");
      const document = await response.json();
      setStatus(document.status);
      if (document.status === "Ready") {
        uploadMessage.textContent = "Your document is ready for questions.";
        refreshDocuments();
        return;
      }
      if (document.status === "Error") {
        uploadMessage.textContent = `Processing failed: ${document.processing_error || "Unknown extraction or embedding error."}`;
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

async function sendDocumentUpload(file, allowDuplicate = false) {
  const form = new FormData();
  form.append("file", file);
  const path = allowDuplicate ? "/documents?allow_duplicate=true" : "/documents";
  const response = await apiFetch(path, { method: "POST", body: form });
  const result = await response.json();
  if (response.status === 409 && result.existing_document && !allowDuplicate) {
    const existing = result.existing_document;
    const useExisting = window.confirm(
      `This PDF already exists as “${existing.filename}” (${existing.status}). ` +
      "Click OK to use that document, or Cancel to upload this file as a new version."
    );
    if (useExisting) {
      await refreshDocuments();
      const item = knownDocuments.find(document => document.document_id === existing.document_id) || existing;
      selectDocument(item);
      uploadMessage.textContent = `Using your existing document “${existing.filename}”.`;
      fileInput.value = "";
      return null;
    }
    return sendDocumentUpload(file, true);
  }
  if (!response.ok) throw new Error(result.detail || "Upload failed");
  return result;
}

uploadForm.addEventListener("submit", async event => {
  event.preventDefault();
  const file = fileInput.files[0];
  if (!file) return;
  const button = uploadForm.querySelector("button");
  button.disabled = true;
  uploadMessage.classList.remove("error");
  uploadMessage.textContent = "Uploading PDF…";
  try {
    const result = await sendDocumentUpload(file);
    if (!result) return;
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
    const response = await apiFetch("/questions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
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

logoutButton.addEventListener("click", async () => {
  logoutButton.disabled = true;
  clearLexaiStorage();
  try {
    await fetch("/auth/logout", { method: "POST" });
  } catch { /* navigate to login even if the logout request cannot connect */ }
  window.location.replace("/login");
});

initializePage();
