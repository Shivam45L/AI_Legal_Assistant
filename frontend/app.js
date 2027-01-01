const uploadForm = document.querySelector("#uploadForm");
const fileInput = document.querySelector("#pdfFile");
const chooseFileButton = document.querySelector("#chooseFileButton");
const uploadPanel = document.querySelector("#uploadPanel");
const dashboardUploadSlot = document.querySelector("#dashboardUploadSlot");
const documentsUploadSlot = document.querySelector("#documentsUploadSlot");
const pdfDropArea = document.querySelector("#pdfDropArea");
const uploadFileName = document.querySelector("#uploadFileName");
const uploadFileHint = document.querySelector("#uploadFileHint");
const uploadProgressPanel = document.querySelector("#uploadProgressPanel");
const uploadProgress = document.querySelector("#uploadProgress");
const uploadProgressLabel = document.querySelector("#uploadProgressLabel");
const uploadProgressPercent = document.querySelector("#uploadProgressPercent");
const questionForm = document.querySelector("#questionForm");
const newChatButton = document.querySelector("#newChatButton");
const chatMemoryStatus = document.querySelector("#chatMemoryStatus");
const chatHint = chatMemoryStatus.textContent;
const welcomeCard = document.querySelector("#conversation .welcome-card").cloneNode(true);
let chatVersion = 0;
let chatBusy = false;
const questionInput = document.querySelector("#question");
const askButton = document.querySelector("#askButton");
const assistantUnavailable = document.querySelector("#assistantUnavailable");
const sourceCitationChips = document.querySelector("#sourceCitationChips");
const sourceEmptyState = document.querySelector("#sourceEmptyState");
const sourceFrameWrap = document.querySelector("#sourceFrameWrap");
const sourceFrame = document.querySelector("#sourceFrame");
const sourceSnippet = document.querySelector("#sourceSnippet");
const assistantLayout = document.querySelector("#assistantLayout");
const chatViewTab = document.querySelector("#chatViewTab");
const sourceViewTab = document.querySelector("#sourceViewTab");
const previousCitationButton = document.querySelector("#previousCitation");
const nextCitationButton = document.querySelector("#nextCitation");
const openCitationTabButton = document.querySelector("#openCitationTab");
const activeDocumentContext = document.querySelector("#activeDocumentContext");
const documentName = document.querySelector("#documentName");
const documentStatus = document.querySelector("#documentStatus");
const statusDot = document.querySelector("#statusDot");
const uploadMessage = document.querySelector("#uploadMessage");
const conversation = document.querySelector("#conversation");
const summarizeButton = document.querySelector("#summarizeButton");
const summaryStatus = document.querySelector("#summaryStatus");
const summaryPoints = document.querySelector("#summaryPoints");
const emailSummaryButton = document.querySelector("#emailSummaryButton");
const emailDialog = document.querySelector("#emailReportDialog");
const emailForm = document.querySelector("#emailReportForm");
const emailStatus = document.querySelector("#emailReportStatus");
const emailApproval = document.querySelector("#gmailApproval");
const emailSend = document.querySelector("#sendEmailReport");
const emailRecipient = document.querySelector("#emailRecipient");
const emailSubject = document.querySelector("#emailSubject");
const emailBody = document.querySelector("#emailBody");
const emailConfirmed = document.querySelector("#emailConfirmed");
const gmailConnect = document.querySelector("#connectGmailLink");
let emailDocumentId = null;
let emailFingerprint = null;
let emailDeliveryId = null;
let emailPolling = false;
let emailConnected = false;
let emailSubmitting = false;
let emailLoadVersion = 0;
let emailApprovalSnapshot = null;
const perspectiveInput = document.querySelector("#perspective");
const analyzeIssuesButton = document.querySelector("#analyzeIssuesButton");
const issueStatus = document.querySelector("#issueStatus");
const issueProgress = document.querySelector("#issueProgress");
const issueMetrics = document.querySelector("#issueMetrics");
const issueFlags = document.querySelector("#issueFlags");
const extractedValues = document.querySelector("#extractedValues");
const compareDocumentA = document.querySelector("#compareDocumentA");
const compareDocumentB = document.querySelector("#compareDocumentB");
const compareButton = document.querySelector("#compareButton");
const swapComparisonButton = document.querySelector("#swapComparisonButton");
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
const dashboardLoading = document.querySelector("#dashboardLoading");
const dashboardLoadError = document.querySelector("#dashboardLoadError");
const dashboardRetryLoad = document.querySelector("#dashboardRetryLoad");
const continuePanel = document.querySelector("#continuePanel");
const recentPanel = document.querySelector("#recentPanel");
const recentDocuments = document.querySelector("#recentDocuments");
const attentionPanel = document.querySelector("#attentionPanel");
const attentionList = document.querySelector("#attentionList");
const logoutButton = document.querySelector("#logoutButton");
const dashboardHeroSummary = document.querySelector("#dashboardHeroSummary");
const dashboardWorkRow = document.querySelector("#dashboardWorkRow");
const appSidebar = document.querySelector("#appSidebar");
const sidebarToggle = document.querySelector("#sidebarToggle");
const sidebarBackdrop = document.querySelector("#sidebarBackdrop");
const globalSearchButton = document.querySelector("#globalSearchButton");
const documentSearchDialog = document.querySelector("#documentSearchDialog");
const globalDocumentSearch = document.querySelector("#globalDocumentSearch");
const globalSearchResults = document.querySelector("#globalSearchResults");
const closeSearchButton = document.querySelector("#closeSearchButton");

let activeDocumentId = null;
let activeComparisonId = null;
let activeComparisonFilter = "all";
let currentComparisonState = null;
const comparisonUploadsBusy = new Set();
let ready = false;
let knownDocuments = [];
let dashboardRefreshTimer = null;
let documentsRefreshInFlight = false;
let dashboardRenderSequence = 0;
let documentListLoadFailed = false;
let currentCitations = [];
let currentCitationsList = null;
let currentCitationIndex = -1;
let sourceBlobUrl = null;
let sourceBlobDocumentId = null;
let sourceBlobPageNumber = null;
let sourcePageRequestId = 0;
const DOCUMENT_STORAGE_KEY = "lexai.activeDocumentId";
let reviewStage = "";
let reviewStageDocument = null;
let reviewRetryBusy = false;
let reviewActionError = "";

function renderReviewContext() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  const comparison = path === "/document-comparison";
  const reviewing = ["/document-analysis", "/find-clause", "/legal-assistant", "/risk-assessment"].includes(path);
  document.body.classList.toggle("review-route", reviewing || comparison);
  document.body.classList.toggle("comparison-route", comparison);
  const context = document.querySelector("#reviewContext");
  context.hidden = !reviewing;
  if (!reviewing) return;
  const rows = document.querySelector("#reviewDocumentRows");
  const message = document.querySelector("#reviewDocumentMessage");
  rows.replaceChildren();
  const selected = activeDocumentId ? {
    ...knownDocuments.find(item => item.document_id === activeDocumentId),
    document_id: activeDocumentId, filename: documentName.textContent, status: documentStatus.textContent,
  } : null;
  const entries = comparison
    ? [["Document A", knownDocuments.find(item => item.document_id === compareDocumentA.value), compareDocumentA],
       ["Document B", knownDocuments.find(item => item.document_id === compareDocumentB.value), compareDocumentB]]
    : [["Reviewing", selected, null]];
  for (const [label, item, select] of entries) {
    const row = document.createElement("div");
    row.className = "lx-review-document";
    const caption = document.createElement("span");
    caption.textContent = label;
    const name = document.createElement("strong");
    name.textContent = item?.filename || "No document selected";
    row.append(caption, name);
    if (item) row.append(dashboardStatusLabel(item.status));
    if (item?.status === "Error" && !comparison) {
      const retry = document.createElement("button");
      retry.className = "button button-quiet";
      retry.type = "button";
      retry.textContent = reviewRetryBusy ? "Retrying…" : "Retry";
      retry.disabled = reviewRetryBusy;
      retry.addEventListener("click", async () => {
        reviewRetryBusy = true;
        reviewActionError = "";
        renderReviewContext();
        try { await retryDocument(item); }
        finally { reviewRetryBusy = false; renderReviewContext(); }
      });
      row.append(retry);
    }
    const change = document.createElement("button");
    change.className = "button button-quiet";
    change.type = "button";
    change.textContent = item ? (comparison ? "Change" : "Change document") : "Choose document";
    change.setAttribute("aria-label", (item ? "Change " : "Choose ") + (comparison ? label : "document"));
    change.addEventListener("click", () => {
      if (select) {
        select.scrollIntoView({ block: "center" });
        select.focus({ preventScroll: true });
      } else {
        globalDocumentSearch.value = "";
        globalSearchButton.click();
      }
    });
    row.append(change);
    rows.append(row);
  }
  message.textContent = comparison
    ? (compareDocumentA.value && compareDocumentA.value === compareDocumentB.value ? "Choose two different versions." :
      entries.some(([, item]) => !item || item.status !== "Ready") ? "Choose two ready PDFs to compare." : "")
    : reviewActionError || (!selected ? "Choose a document to begin your review." :
      selected.status === "Processing" ? (reviewStageDocument === activeDocumentId && reviewStage ? reviewStage + " · " : "") + "Review tools will be available when processing finishes." :
      selected.status === "Error" ? "Processing failed. Retry this PDF or choose another document." : "");
}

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
  if (document.querySelector("#assistantPage").classList.contains("active")) {
    chatVersion++;
    chatBusy = false;
    questionInput.value = "";
    if (ready) loadChat();
  }
  syncClauseSearch();
  askButton.disabled = !ready;
  updateAssistantAvailability();
  summarizeButton.disabled = !ready;
  analyzeIssuesButton.disabled = !ready || !perspectiveInput.value;
  if (status !== "Processing") reviewStage = "";
  renderReviewContext();
}

function updateAssistantAvailability() {
  if (!assistantUnavailable) return;
  const canAsk = Boolean(activeDocumentId && ready);
  assistantUnavailable.hidden = canAsk;
  questionInput.disabled = !canAsk || chatBusy;
  askButton.disabled = !canAsk || chatBusy;
  newChatButton.disabled = !canAsk || chatBusy;
}

async function loadChat(reset = false) {
  const version = ++chatVersion;
  chatBusy = true;
  updateAssistantAvailability();
  chatMemoryStatus.textContent = reset ? "Clearing chat…" : "Loading chat…";
  try {
    const response = await apiFetch("/documents/" + activeDocumentId + "/chat", {
      method: reset ? "DELETE" : "GET", cache: "no-store",
    });
    if (!response.ok) throw new Error();
    const turns = reset ? [] : (await response.json()).turns;
    if (version !== chatVersion) return;
    clearAssistantSource(true);
    currentCitationsList = null;
    conversation.replaceChildren(welcomeCard.cloneNode(true));
    for (const turn of turns) {
      addMessage(turn.question, "user");
      addMessage(turn.answer, "assistant", turn.citations);
    }
    currentCitations = turns.at(-1)?.citations || [];
    if (currentCitations.length) renderLatestCitationChips(currentCitations);
    if (reset) {
      questionInput.value = "";
      questionInput.style.height = "auto";
      setAssistantTab("chat");
    }
    chatMemoryStatus.textContent = chatHint;
  } catch {
    if (version === chatVersion) chatMemoryStatus.textContent = reset
      ? "Chat could not be cleared. Try again." : "Could not load recent messages.";
  } finally {
    if (version === chatVersion) {
      chatBusy = false;
      updateAssistantAvailability();
      if (reset) questionInput.focus();
    }
  }
}

newChatButton.addEventListener("click", () => loadChat(true));

function updateCompareButton() {
  const byId = new Map(knownDocuments.map(document => [document.document_id, document]));
  const a = byId.get(compareDocumentA.value);
  const b = byId.get(compareDocumentB.value);
  compareButton.disabled = !a || !b || a.document_id === b.document_id || a.status !== "Ready" || b.status !== "Ready";
  compareButton.disabled ||= comparisonUploadsBusy.size > 0;
  swapComparisonButton.disabled = comparisonUploadsBusy.size > 0;
  renderReviewContext();
}

swapComparisonButton.addEventListener("click", () => {
  const valueA = compareDocumentA.value;
  compareDocumentA.value = compareDocumentB.value;
  compareDocumentB.value = valueA;
  saveSetting("lexai.compareDocumentA", compareDocumentA.value);
  saveSetting("lexai.compareDocumentB", compareDocumentB.value);
  removeSetting("lexai.activeComparisonId");
  activeComparisonId = null;
  currentComparisonState = null;
  comparisonResults.replaceChildren();
  updateCompareButton();
});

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
    documentListLoadFailed = false;
    dashboardLoading.classList.add("hidden");
    dashboardLoadError.classList.add("hidden");
    renderGlobalSearch();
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
  } catch {
    documentListLoadFailed = true;
    dashboardLoading.classList.add("hidden");
    dashboardLoadError.classList.remove("hidden");
    dashboardLoadError.querySelector("strong").textContent = knownDocuments.length
      ? "Could not refresh your documents."
      : "Documents are unavailable right now.";
    dashboardLoadError.querySelector("p").textContent = knownDocuments.length
      ? "Showing the last loaded list. Try refreshing again."
      : "Try refreshing your library.";
    comparisonStatus.textContent = "Could not load documents. Refresh and try again.";
    compareButton.disabled = true;
    documentCountLabel.textContent = "Unavailable";
    documentsList.replaceChildren();
    const message = document.createElement("p");
    message.className = "empty-state lx-documents-empty";
    message.textContent = "We couldn’t load your documents. Use Refresh to try again.";
    documentsList.append(message);
  } finally {
    documentsRefreshInFlight = false;
    renderDashboard();
    syncDashboardRefreshTimer();
  }
}

function renderGlobalSearch() {
  const query = globalDocumentSearch.value.trim().toLocaleLowerCase();
  const matches = knownDocuments.filter(item => item.filename.toLocaleLowerCase().includes(query));
  globalSearchResults.replaceChildren();

  if (!matches.length) {
    const empty = document.createElement("p");
    empty.className = "search-empty";
    empty.textContent = knownDocuments.length ? "No document names match your search." : "Your document library is empty.";
    globalSearchResults.append(empty);
    return;
  }

  matches.slice(0, 8).forEach(item => {
    const result = document.createElement("button");
    result.className = "global-search-result";
    result.type = "button";
    const name = document.createElement("strong");
    name.textContent = item.filename;
    const status = document.createElement("span");
    status.textContent = item.status;
    result.append(name, status);
    result.addEventListener("click", () => {
      selectDocument(item);
      documentSearchDialog.close();
      restoreCurrentPageData();
    });
    globalSearchResults.append(result);
  });
}

function setSidebarOpen(open) {
  document.body.classList.toggle("sidebar-open", open);
  sidebarToggle.setAttribute("aria-expanded", String(open));
  sidebarToggle.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
  if (open) appSidebar.querySelector(".nav-link")?.focus();
  else if (window.matchMedia("(max-width: 850px)").matches) sidebarToggle.focus();
}

globalSearchButton.addEventListener("click", () => {
  documentSearchDialog.showModal();
  renderGlobalSearch();
  globalDocumentSearch.focus();
});
globalDocumentSearch.addEventListener("input", renderGlobalSearch);
closeSearchButton.addEventListener("click", () => documentSearchDialog.close());
documentSearchDialog.addEventListener("click", event => {
  if (event.target === documentSearchDialog) documentSearchDialog.close();
});
sidebarToggle.addEventListener("click", () => {
  setSidebarOpen(sidebarToggle.getAttribute("aria-expanded") !== "true");
});
sidebarBackdrop.addEventListener("click", () => setSidebarOpen(false));
document.querySelectorAll(".nav-link").forEach(link => {
  link.addEventListener("click", () => setSidebarOpen(false));
});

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
  const normalized = ["Ready", "Processing", "Error"].includes(status) ? status : "Not started";
  label.className = `status-label lx-chip lx-chip-${normalized.toLowerCase().replaceAll(" ", "-")}`;
  label.textContent = status === "Error" ? "Failed" : status || "Unknown";
  return label;
}

function makeIcon(path, className = "lx-icon") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add(className);
  const shape = document.createElementNS("http://www.w3.org/2000/svg", "path");
  shape.setAttribute("d", path);
  svg.append(shape);
  return svg;
}

function dashboardUploadedDate(documentItem) {
  const time = document.createElement("time");
  time.className = "dashboard-uploaded-date";
  const date = new Date(documentItem.created_at || "");
  if (Number.isNaN(date.getTime())) {
    time.textContent = "Upload date unavailable";
  } else {
    time.dateTime = date.toISOString();
    const elapsed = date.getTime() - Date.now();
    const units = [
      [31536000000, "year"], [2592000000, "month"], [604800000, "week"],
      [86400000, "day"], [3600000, "hour"], [60000, "minute"],
    ];
    const [unitSize, unitName] = units.find(([size]) => Math.abs(elapsed) >= size) || [60000, "minute"];
    time.textContent = `Uploaded ${new Intl.RelativeTimeFormat(undefined, { numeric: "auto" }).format(Math.round(elapsed / unitSize), unitName)}`;
    time.title = date.toLocaleString();
  }
  return time;
}

function updateUploadSelection(file, wasDropped = false) {
  uploadMessage.textContent = "";
  uploadMessage.classList.remove("error");
  if (!file) {
    uploadFileName.textContent = "Drop a PDF here";
    uploadFileHint.textContent = "or choose a file from your device";
    return false;
  }
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    fileInput.value = "";
    uploadFileName.textContent = "PDF files only";
    uploadFileHint.textContent = "Choose a file ending in .pdf";
    uploadMessage.textContent = "Choose a PDF file to continue.";
    uploadMessage.classList.add("error");
    return false;
  }
  if (wasDropped) {
    const transfer = new DataTransfer();
    transfer.items.add(file);
    fileInput.files = transfer.files;
  }
  uploadFileName.textContent = file.name;
  uploadFileHint.textContent = "PDF selected · Ready to upload";
  return true;
}

function setDocumentActionError(message) {
  uploadMessage.textContent = message;
  uploadMessage.classList.add("error");
}

function renderUploadProgress(taskState) {
  if (!taskState || taskState.status === "Error") {
    uploadProgressPanel.hidden = true;
    return;
  }
  uploadProgressPanel.hidden = false;
  if (taskState.status === "Success") {
    uploadProgressLabel.textContent = "Document ready";
    uploadProgress.value = 100;
    uploadProgressPercent.textContent = "100%";
    return;
  }
  if (typeof taskState.progress === "number" && Number.isFinite(taskState.progress)) {
    uploadProgress.value = Math.max(0, Math.min(100, taskState.progress));
    uploadProgressPercent.textContent = `${Math.round(uploadProgress.value)}%`;
  } else {
    uploadProgress.removeAttribute("value");
    uploadProgressPercent.textContent = "";
  }
  uploadProgressLabel.textContent = taskState.status === "Queued"
    ? "Queued for processing"
    : "Processing your PDF";
}

function readableState(state) {
  const value = String(state || "NotStarted");
  if (value === "NotStarted") return "Not started";
  return value.charAt(0).toUpperCase() + value.slice(1).toLowerCase();
}

function setStateBadge(element, state, prefix, readyText) {
  const normalized = String(state || "NotStarted").toLowerCase();
  const label = normalized === "ready" ? readyText : normalized === "processing" ? "Processing" : normalized === "error" ? "Failed" : "Not started";
  element.className = `lx-state-badge lx-chip lx-chip-${normalized === "notstarted" ? "not-started" : normalized}`;
  element.textContent = label;
  element.setAttribute("aria-label", `${prefix}: ${label}`);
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
  continuePanel.classList.add("lx-continue-card");
  const heading = document.createElement("div");
  heading.className = "dashboard-panel-heading";
  const title = document.createElement("h2");
  title.className = "lx-card-title";
  title.id = "continueTitle";
  title.textContent = "Continue review";
  heading.append(title);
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

  const documentBlock = document.createElement("div");
  documentBlock.className = "lx-selected-document";
  const pdfBadge = document.createElement("span");
  pdfBadge.className = "lx-pdf-badge";
  pdfBadge.textContent = "PDF";
  const documentInfo = document.createElement("div");
  documentInfo.className = "lx-selected-info";
  const documentTitle = document.createElement("h3");
  documentTitle.className = "dashboard-selected-name lx-document-title";
  documentTitle.textContent = selectedDocument.filename;
  const meta = document.createElement("div");
  meta.className = "dashboard-selected-meta lx-selected-meta";
  meta.append(dashboardStatusLabel(selectedDocument.status), dashboardUploadedDate(selectedDocument));
  documentInfo.append(documentTitle, meta);
  documentBlock.append(pdfBadge, documentInfo);
  const changeLink = document.createElement("a");
  changeLink.className = "button button-quiet lx-change-document";
  changeLink.href = "/my-documents";
  changeLink.textContent = "Change document";
  const documentHead = document.createElement("div");
  documentHead.className = "lx-document-head";
  const findLink = document.createElement("a");
  findLink.href = "/find-clause";
  findLink.className = "button button-quiet";
  findLink.textContent = "Find a clause";
  const tools = document.createElement("div");
  tools.className = "lx-document-tools";
  if (selectedDocument.status === "Ready") tools.append(findLink);
  tools.append(changeLink);
  documentHead.append(documentBlock, tools);
  continuePanel.append(documentHead);

  const actions = document.createElement("nav");
  actions.className = "dashboard-feature-links lx-action-tiles";
  actions.setAttribute("aria-label", "Continue with selected document");
  const links = [
    ["Ask a question", "/legal-assistant", "Get answers with page citations", "M12 20h9M12 4h9M4 9h1m-1 6h1m2-9v12", "question"],
    ["Summarize", "/document-analysis", "Clause-by-clause summary", "M5 5h14M5 10h14M5 15h9M5 20h9", "summary"],
    ["Review risks", "/risk-assessment", "Flag issues for your role", "M12 3l8 3v6c0 5-3.4 8.2-8 9-4.6-.8-8-4-8-9V6zM12 8v5M12 16h.01", "risks"],
    ["Compare", "/document-comparison", "Match clauses against another version", "M4 8h14m-4-4 4 4-4 4M20 16H6m4-4-4 4 4 4", "compare"],
  ];
  for (const [label, href, description, icon, tileKey] of links) {
    const tile = document.createElement("div");
    tile.className = "lx-action-tile";
    const link = document.createElement("a");
    link.className = "lx-action-link";
    link.href = href;
    const iconBox = document.createElement("span");
    iconBox.className = "lx-action-icon";
    iconBox.append(makeIcon(icon));
    const titleText = document.createElement("strong");
    titleText.textContent = label;
    const desc = document.createElement("span");
    desc.className = "lx-action-description";
    desc.textContent = description;
    link.append(iconBox, titleText, desc);
    tile.append(link);
    if (tileKey === "summary" || tileKey === "risks") {
      const badge = document.createElement("span");
      badge.id = tileKey === "summary" ? "dashboardSummaryState" : "dashboardRiskState";
      setStateBadge(badge, selectedDocument.status === "Ready" ? "Processing" : "NotStarted", tileKey === "summary" ? "Summary" : "Risk review", tileKey === "summary" ? "Summary ready" : "Risks reviewed");
      tile.append(badge);
    }
    actions.append(tile);
  }
  continuePanel.append(actions);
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
    const row = document.createElement("tr");
    row.className = "dashboard-document-row lx-table-row";
    const documentCell = document.createElement("td");
    documentCell.className = "lx-table-document";
    const badge = document.createElement("span");
    badge.className = "lx-table-pdf";
    badge.textContent = "PDF";
    const details = document.createElement("div");
    details.className = "dashboard-document-details";
    const filename = document.createElement("strong");
    filename.textContent = item.filename;
    details.append(filename);
    documentCell.append(badge, details);
    const statusCell = document.createElement("td");
    statusCell.append(dashboardStatusLabel(item.status));
    const dateCell = document.createElement("td");
    dateCell.append(dashboardUploadedDate(item));
    const actionCell = document.createElement("td");
    actionCell.className = "lx-table-action";
    const active = item.document_id === activeDocumentId;
    if (item.status === "Error") {
      const retry = document.createElement("button");
      retry.className = "button button-quiet lx-table-button document-retry";
      retry.type = "button";
      retry.textContent = "Retry";
      retry.addEventListener("click", () => retryDocument(item));
      actionCell.append(retry);
    } else if (item.status === "Processing") {
      const useButton = document.createElement("button");
      useButton.className = "button button-quiet lx-table-button";
      useButton.type = "button";
      useButton.textContent = "Use";
      useButton.disabled = true;
      actionCell.append(useButton);
    } else if (active) {
      actionCell.classList.add("lx-in-use");
      actionCell.append(makeIcon("m5 12 4 4L19 6"), document.createTextNode("In use"));
    } else {
      const useButton = document.createElement("button");
      useButton.className = "button button-quiet lx-table-button";
      useButton.type = "button";
      useButton.textContent = "Use";
      useButton.setAttribute("aria-label", `Use ${item.filename}`);
      useButton.addEventListener("click", () => selectDocument(item));
      actionCell.append(useButton);
    }
    row.append(documentCell, statusCell, dateCell, actionCell);
    recentDocuments.append(row);
  }
}

function renderAttentionDocuments() {
  attentionList.replaceChildren();
  const needsAttention = knownDocuments.filter(item => item.status === "Error" || item.status === "Processing");
  attentionPanel.classList.toggle("hidden", needsAttention.length === 0);
  for (const item of needsAttention) {
    const row = document.createElement("article");
    row.className = `dashboard-attention-row lx-attention-item ${item.status === "Error" ? "lx-attention-error" : "lx-attention-processing"}`;
    const heading = document.createElement("div");
    heading.className = "dashboard-attention-heading";
    const filename = document.createElement("strong");
    filename.className = "lx-attention-filename";
    filename.textContent = item.filename;
    heading.append(filename, dashboardStatusLabel(item.status));
    row.append(heading);
    if (item.status === "Error") {
      const error = document.createElement("p");
      error.className = "dashboard-processing-error";
      error.textContent = "Processing could not finish. Retry this PDF to try again.";
      const retry = document.createElement("button");
      retry.className = "button button-primary document-retry lx-small-action";
      retry.type = "button";
      retry.append(makeIcon("M20 11a8 8 0 0 0-14.9-4M4 4v4h4M4 13a8 8 0 0 0 14.9 4M20 20v-4h-4"), document.createTextNode("Retry"));
      retry.setAttribute("aria-label", `Retry processing ${item.filename}`);
      retry.addEventListener("click", () => retryDocument(item));
      const remove = document.createElement("button");
      remove.className = "button button-quiet lx-small-action lx-delete-action";
      remove.type = "button";
      remove.textContent = "Delete";
      remove.addEventListener("click", () => removeDocument(item));
      const actions = document.createElement("div");
      actions.className = "lx-attention-actions";
      actions.append(retry, remove);
      row.append(error, actions);
    } else {
      const note = document.createElement("p");
      note.className = "lx-processing-note";
      note.textContent = "Processing continues in the background.";
      row.append(note);
    }
    attentionList.append(row);
  }
}

async function renderDashboard() {
  if (!isDashboardRoute()) return;
  const renderId = ++dashboardRenderSequence;
  const hasDocuments = knownDocuments.length > 0;
  dashboardGetStarted.classList.toggle("hidden", hasDocuments || documentListLoadFailed);
  dashboardLoadError.classList.toggle("hidden", !documentListLoadFailed);
  dashboardWorkRow.classList.toggle("hidden", !hasDocuments);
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
  const attentionCount = knownDocuments.filter(item => item.status === "Error").length;
  const count = knownDocuments.length;
  const countLabel = `${count} ${count === 1 ? "document" : "documents"}`;
  const attentionLabel = attentionCount === 1 ? "1 document needs" : `${attentionCount} documents need`;
  dashboardHeroSummary.textContent = attentionCount
    ? `${countLabel} in your workspace · ${attentionLabel} attention.`
    : `${countLabel} in your workspace.`;

  if (!selectedDocument || selectedDocument.status !== "Ready") return;
  const [summaryState, clientRiskState, vendorRiskState] = await Promise.all([
    readDashboardState(`/documents/${selectedDocument.document_id}/summary`),
    readDashboardState(`/documents/${selectedDocument.document_id}/issues?perspective=client`),
    readDashboardState(`/documents/${selectedDocument.document_id}/issues?perspective=vendor`),
  ]);
  if (renderId !== dashboardRenderSequence || activeDocumentId !== selectedDocument.document_id) return;
  const summaryLabel = document.querySelector("#dashboardSummaryState");
  const riskLabel = document.querySelector("#dashboardRiskState");
  if (summaryLabel) setStateBadge(summaryLabel, summaryState.status, "Summary", "Summary ready");
  if (riskLabel) {
    const riskStates = [clientRiskState.status, vendorRiskState.status];
    const riskStatus = riskStates.includes("Ready") ? "Ready" :
      riskStates.includes("Processing") ? "Processing" :
        riskStates.includes("Error") ? "Error" : "NotStarted";
    setStateBadge(riskLabel, riskStatus, "Risk review", "Risks reviewed");
  }
}

function renderDocuments() {
  const query = documentSearch.value.trim().toLowerCase();
  const visibleDocuments = knownDocuments.filter(item => item.filename.toLowerCase().includes(query));
  documentsList.replaceChildren();
  documentCountLabel.textContent = query
    ? `${visibleDocuments.length} of ${knownDocuments.length} files`
    : `${knownDocuments.length} ${knownDocuments.length === 1 ? "file" : "files"}`;

  if (!visibleDocuments.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state lx-documents-empty";
    const title = document.createElement("strong");
    title.textContent = knownDocuments.length ? "No matching documents" : "No documents yet";
    const description = document.createElement("p");
    description.textContent = knownDocuments.length
      ? "Try a different document name."
      : "Upload a PDF to begin your review.";
    empty.append(title, description);
    if (!knownDocuments.length) {
      const uploadLink = document.createElement("a");
      uploadLink.className = "button button-primary";
      uploadLink.href = "#uploadPanel";
      uploadLink.textContent = "Upload a PDF";
      empty.append(uploadLink);
    }
    documentsList.append(empty);
    return;
  }

  const header = document.createElement("div");
  header.className = "lx-document-row lx-document-row-header";
  header.setAttribute("aria-hidden", "true");
  for (const label of ["DOCUMENT", "STATUS", "UPLOADED", "ACTIONS"]) {
    const cell = document.createElement("span");
    cell.textContent = label;
    header.append(cell);
  }
  documentsList.append(header);

  for (const item of visibleDocuments) {
    const row = document.createElement("article");
    row.className = `document-row lx-document-row${item.document_id === activeDocumentId ? " is-active" : ""}`;
    row.setAttribute("role", "listitem");

    const documentCell = document.createElement("div");
    documentCell.className = "lx-document-name-cell";
    const fileIcon = document.createElement("span");
    fileIcon.className = "file-icon";
    fileIcon.textContent = "PDF";
    const details = document.createElement("div");
    details.className = "document-details";
    const name = document.createElement("strong");
    name.textContent = item.filename;
    const fileType = document.createElement("span");
    fileType.textContent = "PDF document";
    details.append(name, fileType);
    documentCell.append(fileIcon, details);

    const statusCell = document.createElement("div");
    statusCell.className = "lx-document-status";
    statusCell.append(dashboardStatusLabel(item.status));
    const dateCell = document.createElement("div");
    dateCell.className = "lx-document-date";
    dateCell.append(dashboardUploadedDate(item));

    const actions = document.createElement("div");
    actions.className = "document-actions lx-document-actions";
    const select = document.createElement("button");
    select.className = "select-document";
    select.type = "button";
    select.textContent = item.document_id === activeDocumentId ? "In use" : "Use";
    select.setAttribute("aria-pressed", String(item.document_id === activeDocumentId));
    select.setAttribute("aria-label", `Select ${item.filename}`);
    select.addEventListener("click", () => selectDocument(item));
    actions.append(select);

    const open = document.createElement("a");
    open.className = "document-action";
    open.href = `/documents/${encodeURIComponent(item.document_id)}/file`;
    open.target = "_blank";
    open.rel = "noopener";
    open.textContent = "Open";
    open.setAttribute("aria-label", `Open ${item.filename}`);
    actions.append(open);

    if (item.status === "Error") {
      const error = document.createElement("small");
      error.className = "document-error";
      error.textContent = "Processing could not finish. Retry this PDF to try again.";
      documentCell.append(error);
      const retry = document.createElement("button");
      retry.className = "document-action document-retry";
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

    row.append(documentCell, statusCell, dateCell, actions);
    documentsList.append(row);
  }
}

function selectDocument(item) {
  const selectedDocumentChanged = activeDocumentId !== item.document_id;
  activeDocumentId = item.document_id;
  reviewStage = "";
  reviewActionError = "";
  renderUploadProgress(null);
  saveSetting(DOCUMENT_STORAGE_KEY, activeDocumentId);
  documentName.textContent = item.filename;
  activeDocumentContext.classList.remove("hidden");
  setStatus(item.status);
  summaryStatus.textContent = ready ? "" : "Select a ready document first.";
  summaryPoints.replaceChildren();
  emailSummaryButton.disabled = true;
  issueFlags.replaceChildren();
  extractedValues.textContent = "No values extracted yet.";
  showIssueProgress({});
  issueStatus.textContent = "Choose Client or Vendor, then review risks.";
  clearAssistantSource(selectedDocumentChanged);
  conversation.replaceChildren();
  addMessage(`“${item.filename}” is selected. Ask a question or choose a review tool.`, "assistant");
  uploadMessage.textContent = item.status === "Ready" ? "Ready for review." :
    item.status === "Error" ? "Processing could not finish. Retry this PDF to try again." :
      "Document processing is in progress.";
  uploadMessage.classList.remove("error");
  renderDocuments();
  renderDashboard();
  if (item.status === "Processing") updateStatus();
}

async function refreshUploadTaskProgress(taskId, documentId = activeDocumentId) {
  if (!taskId) return;
  try {
    const response = await apiFetch(`/tasks/${encodeURIComponent(taskId)}`);
    if (response.ok) {
      const state = await response.json();
      renderUploadProgress(state);
      if (documentId === activeDocumentId) {
        reviewStage = state.message || (state.status === "Queued" ? "Queued for processing" : "");
        reviewStageDocument = documentId;
        renderReviewContext();
      }
    }
  } catch {
    // Document status polling remains available if task progress is unavailable.
  }
}

async function watchDocumentProcessing(documentId, taskId = null) {
  while (true) {
    await refreshUploadTaskProgress(taskId, documentId);
    const response = await apiFetch(`/documents/${documentId}`);
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not get document status");
    if (state.status !== "Processing") {
      await refreshDocuments();
      renderUploadProgress(state.status === "Ready"
        ? { status: "Success", progress: 100 }
        : { status: "Error" });
      if (activeDocumentId === documentId) {
        setStatus(state.status);
        uploadMessage.textContent = state.status === "Ready"
          ? "Your document is ready for review."
          : "Processing could not finish. Retry this PDF to try again.";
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
    renderUploadProgress({ status: "Queued" });
    uploadMessage.textContent = `Retrying processing for ${item.filename}…`;
    await refreshDocuments();
    await watchDocumentProcessing(item.document_id, state.task_id);
  } catch {
    if (button) button.disabled = false;
    if (activeDocumentId === item.document_id) {
      reviewActionError = "Could not restart processing. Please try again.";
      renderReviewContext();
    }
    setDocumentActionError("Could not restart processing. Please try again.");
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
    renderUploadProgress({ status: "Queued" });
    uploadMessage.textContent = `Rebuilding the search index for ${item.filename}…`;
    await refreshDocuments();
    await watchDocumentProcessing(item.document_id, state.task_id);
  } catch {
    if (button) button.disabled = false;
    setDocumentActionError("Could not rebuild the search index. Please try again.");
  }
}

async function removeDocument(item) {
  if (!window.confirm(`Delete “${item.filename}” and its review data? This cannot be undone.`)) return;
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
      clearAssistantSource(true);
      updateAssistantAvailability();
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
  } catch {
    setDocumentActionError("Could not delete this document. Please try again.");
  }
}

compareDocumentA.addEventListener("change", updateCompareButton);
compareDocumentB.addEventListener("change", updateCompareButton);
compareDocumentA.addEventListener("change", () => {
  saveSetting("lexai.compareDocumentA", compareDocumentA.value);
  removeSetting("lexai.activeComparisonId");
  activeComparisonId = null;
  currentComparisonState = null;
  comparisonResults.replaceChildren();
  comparisonStatus.textContent = "Choose two Ready documents to compare.";
});
compareDocumentB.addEventListener("change", () => {
  saveSetting("lexai.compareDocumentB", compareDocumentB.value);
  removeSetting("lexai.activeComparisonId");
  activeComparisonId = null;
  currentComparisonState = null;
  comparisonResults.replaceChildren();
  comparisonStatus.textContent = "Choose two Ready documents to compare.";
});
refreshDocumentsButton.addEventListener("click", refreshDocuments);
dashboardRetryLoad.addEventListener("click", refreshDocuments);
chooseFileButton.addEventListener("click", () => fileInput.click());
documentSearch.addEventListener("input", renderDocuments);
fileInput.addEventListener("change", () => updateUploadSelection(fileInput.files[0] || null));
pdfDropArea.addEventListener("dragover", event => {
  event.preventDefault();
  pdfDropArea.classList.add("is-dragging");
});
pdfDropArea.addEventListener("dragleave", event => {
  if (!pdfDropArea.contains(event.relatedTarget)) pdfDropArea.classList.remove("is-dragging");
});
pdfDropArea.addEventListener("drop", event => {
  event.preventDefault();
  pdfDropArea.classList.remove("is-dragging");
  const file = event.dataTransfer.files[0];
  if (file && updateUploadSelection(file, true)) uploadForm.querySelector("button[type='submit']").focus();
});
const pageRoutes = {
  "/": { view: "dashboardPage", title: "Dashboard", dashboard: true },
  "/dashboard": { view: "dashboardPage", title: "Dashboard", dashboard: true },
  "/my-documents": { view: "documentsPage", title: "My documents" },
  "/document-analysis": { view: "analysisPage", title: "AI document analysis" },
  "/find-clause": { view: "findClausePage", title: "Find a clause" },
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
  if (route.dashboard) dashboardUploadSlot.append(uploadPanel);
  else if (route.view === "documentsPage") documentsUploadSlot.append(uploadPanel);
  document.querySelectorAll(".page-view").forEach(view => {
    view.classList.toggle("active", view.id === route.view);
  });
  document.querySelectorAll(".nav-link").forEach(link => {
    const active = link.dataset.route === (path === "/dashboard" ? "/" : path);
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  document.title = `${route.title} — JurisAI`;
  document.body.classList.toggle("dashboard-route", Boolean(route.dashboard));
  renderReviewContext();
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

document.addEventListener("keydown", event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    if (!documentSearchDialog.open) globalSearchButton.click();
  }
  if (event.key === "Escape") {
    if (document.body.classList.contains("sidebar-open")) setSidebarOpen(false);
  }
});

async function initializePage() {
  perspectiveInput.value = readSetting("lexai.perspective") || "";
  syncPerspectiveToggle();
  updateAssistantAvailability();
  if (!activateCurrentView()) return;
  await loadDashboardGreeting();
  await refreshDocuments();

  if (activeDocumentId) return;
  const savedDocumentId = readSetting(DOCUMENT_STORAGE_KEY);
  if (savedDocumentId) {
    try {
      const response = await apiFetch(`/documents/${savedDocumentId}`);
      if (!response.ok) throw new Error("Saved document selection is unavailable");
      const savedDocument = await response.json();
      if (activeDocumentId) return;
      activeDocumentId = savedDocument.document_id;
      documentName.textContent = savedDocument.filename;
      documentStatus.textContent = savedDocument.status;
      activeDocumentContext.classList.remove("hidden");
      setStatus(savedDocument.status);
      if (ready) summaryStatus.textContent = "";
      renderDocuments();
      if (savedDocument.status === "Processing") await updateStatus();
    } catch {
      activeDocumentId = null;
      ready = false;
      removeSetting(DOCUMENT_STORAGE_KEY);
      activeDocumentContext.classList.add("hidden");
      renderReviewContext();
    }
    await restoreCurrentPageData();
  }
  if (!activeDocumentId) syncClauseSearch();
  if (window.location.pathname.replace(/\/+$/, "") === "/legal-assistant") {
    showSourceMessage(activeDocumentId
      ? "Select a citation to view its page."
      : "Select a document to view its source.");
  }
  renderDashboard();
}

async function restoreCurrentPageData() {
  const documentId = activeDocumentId;
  const perspective = perspectiveInput.value;
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  if (path === "/document-analysis" && activeDocumentId && ready) {
    try {
      const response = await apiFetch(`/documents/${activeDocumentId}/summary`);
      const state = await response.json();
      if (activeDocumentId !== documentId) return;
      if (!response.ok) throw new Error(state.detail || "Could not load saved summary");
      if (state.status === "Ready") {
        renderSummary(state.points || []);
        summaryStatus.textContent = state.points?.length ? "Saved summary" : "No clauses were extracted.";
      } else if (state.status === "Processing") {
        await pollSummary();
      } else if (state.status === "Error") {
        summaryStatus.textContent = "The summary could not be completed. Please try again.";
      }
    } catch {
      summaryStatus.textContent = "We couldn’t load this summary. Try again shortly.";
    }
  }

  if (path === "/risk-assessment" && activeDocumentId && ready && perspectiveInput.value) {
    try {
      const response = await apiFetch(`/documents/${activeDocumentId}/issues?perspective=${encodeURIComponent(perspectiveInput.value)}`);
      const state = await response.json();
      if (activeDocumentId !== documentId || perspectiveInput.value !== perspective) return;
      if (!response.ok) throw new Error(state.detail || "Could not load saved risk review");
      if (state.status === "Ready") {
        renderIssueAnalysis(state);
        issueStatus.textContent = `${state.flags.length} ${state.flags.length === 1 ? "finding" : "findings"} · ${perspective} review`;
      } else if (state.status === "Processing") {
        await pollIssueAnalysis();
      } else if (state.status === "Error") {
        issueStatus.textContent = "The risk review could not be completed. Please try again.";
      }
    } catch {
      issueStatus.textContent = "We couldn’t load these findings. Choose a perspective and try again.";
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
        comparisonStatus.textContent = `Saved comparison: ${state.results.length} ${state.results.length === 1 ? "clause" : "clauses"}.`;
        renderComparison(state);
      } else if (state.status === "Processing") {
        await pollComparison(comparisonId);
      } else if (state.status === "Error") {
        comparisonStatus.textContent = "The comparison could not be completed. Please try again.";
      }
    } catch {
      comparisonStatus.textContent = "We couldn’t load this comparison. Try again shortly.";
    }
  }
}

function renderComparison(state) {
  currentComparisonState = state;
  comparisonResults.replaceChildren();
  const results = state.results || [];
  const documentA = knownDocuments.find(item => item.document_id === state.document_a_id);
  const documentB = knownDocuments.find(item => item.document_id === state.document_b_id);
  if (documentA && documentB) {
    const pair = document.createElement("div");
    pair.className = "lx-comparison-pair";
    for (const [label, item] of [["VERSION A", documentA], ["VERSION B", documentB]]) {
      const side = document.createElement("div");
      side.className = "lx-comparison-document";
      const sideLabel = document.createElement("span");
      sideLabel.textContent = label;
      const filename = document.createElement("strong");
      filename.textContent = item.filename;
      side.append(sideLabel, filename);
      pair.append(side);
    }
    comparisonResults.append(pair);
  }
  const counts = { all: results.length, changed: 0, added: 0, removed: 0, unchanged: 0, unmatched: 0 };
  for (const result of results) {
    const status = String(result.status || "changed").toLowerCase();
    if (Object.hasOwn(counts, status)) counts[status] += 1;
  }

  const summary = document.createElement("div");
  summary.className = "lx-comparison-summary";
  const count = document.createElement("strong");
  count.className = "lx-compared-count";
  count.textContent = `${results.length} ${results.length === 1 ? "clause" : "clauses"} compared`;
  const filters = document.createElement("div");
  filters.className = "lx-comparison-filters";
  const filterLabels = [["all", "All"], ["changed", "Changed"], ["added", "Added"], ["removed", "Removed"], ["unchanged", "Unchanged"], ["unmatched", "Unmatched"]];
  for (const [key, label] of filterLabels) {
    const button = document.createElement("button");
    button.className = `lx-filter-pill lx-filter-${key}${activeComparisonFilter === key ? " is-active" : ""}`;
    button.type = "button";
    button.setAttribute("aria-pressed", String(activeComparisonFilter === key));
    const dot = document.createElement("span");
    dot.className = "lx-filter-dot";
    const text = document.createElement("span");
    text.textContent = `${label} · ${counts[key]}`;
    button.append(dot, text);
    button.addEventListener("click", () => {
      activeComparisonFilter = key;
      renderComparison(currentComparisonState);
    });
    filters.append(button);
  }
  const legend = document.createElement("div");
  legend.className = "lx-comparison-legend";
  const removedLegend = document.createElement("span");
  removedLegend.className = "lx-legend-removed";
  removedLegend.textContent = "Removed";
  const addedLegend = document.createElement("span");
  addedLegend.className = "lx-legend-added";
  addedLegend.textContent = "Added";
  legend.append(removedLegend, addedLegend);
  if (results.length) {
    summary.append(count, filters, legend);
    comparisonResults.append(summary);
  }

  const displayed = results.filter(result => activeComparisonFilter === "all" || String(result.status || "changed").toLowerCase() === activeComparisonFilter);
  const regularResults = displayed.filter(result => !["removed", "unchanged"].includes(String(result.status || "changed").toLowerCase()));
  for (const result of regularResults) comparisonResults.append(renderComparisonCard(result));

  const removed = displayed.filter(result => String(result.status || "").toLowerCase() === "removed");
  for (const result of removed) {
    const details = document.createElement("details");
    details.className = "lx-removed-details";
    const header = document.createElement("summary");
    const type = document.createElement("span");
    type.className = "lx-clause-type-chip";
    type.textContent = String(result.clause_type || "Clause").toUpperCase();
    const status = comparisonStatusChip("removed");
    const onlyIn = document.createElement("span");
    onlyIn.className = "lx-only-in-label";
    onlyIn.textContent = "Only in version A";
    header.append(type, status, onlyIn);
    details.append(header, renderComparisonCard(result));
    comparisonResults.append(details);
  }

  const unchanged = displayed.filter(result => String(result.status || "").toLowerCase() === "unchanged");
  if (unchanged.length) {
    const details = document.createElement("details");
    details.className = "lx-unchanged-details";
    const summaryLine = document.createElement("summary");
    const types = [...new Set(unchanged.map(result => result.clause_type || "Clause"))];
    summaryLine.textContent = `Unchanged · ${unchanged.length} ${unchanged.length === 1 ? "clause" : "clauses"}: ${types.join(", ")}`;
    const cards = document.createElement("div");
    cards.className = "lx-collapsed-cards";
    for (const result of unchanged) cards.append(renderComparisonCard(result));
    details.append(summaryLine, cards);
    comparisonResults.append(details);
  }
  if (!results.length) {
    const empty = document.createElement("p");
    empty.className = "lx-comparison-empty";
    empty.textContent = "No clauses were available to compare.";
    comparisonResults.append(empty);
  }
}

function comparisonStatusChip(status) {
  const chip = document.createElement("span");
  const normalized = String(status || "changed").toLowerCase();
  chip.className = `lx-change-chip lx-change-${normalized}`;
  chip.textContent = normalized.charAt(0).toUpperCase() + normalized.slice(1);
  return chip;
}

function makeWordDiff(textA, textB) {
  const matchesA = [...textA.matchAll(/\S+/g)];
  const matchesB = [...textB.matchAll(/\S+/g)];
  if (matchesA.length > 4000 || matchesB.length > 4000) return null;
  const tokensA = matchesA.map((match, index) => ({
    word: match[0], before: textA.slice(index ? matchesA[index - 1].index + matchesA[index - 1][0].length : 0, match.index),
  }));
  const tokensB = matchesB.map((match, index) => ({
    word: match[0], before: textB.slice(index ? matchesB[index - 1].index + matchesB[index - 1][0].length : 0, match.index),
  }));
  const cols = tokensB.length + 1;
  const matrix = new Uint16Array((tokensA.length + 1) * cols);
  for (let i = tokensA.length - 1; i >= 0; i -= 1) {
    const row = i * cols;
    const nextRow = (i + 1) * cols;
    for (let j = tokensB.length - 1; j >= 0; j -= 1) {
      matrix[row + j] = tokensA[i].word === tokensB[j].word
        ? matrix[nextRow + j + 1] + 1
        : Math.max(matrix[nextRow + j], matrix[row + j + 1]);
    }
  }
  const operations = [];
  let i = 0;
  let j = 0;
  while (i < tokensA.length && j < tokensB.length) {
    if (tokensA[i].word === tokensB[j].word) {
      operations.push({ type: "equal", tokenA: tokensA[i], tokenB: tokensB[j] });
      i += 1; j += 1;
    } else if (matrix[(i + 1) * cols + j] >= matrix[i * cols + j + 1]) {
      operations.push({ type: "removed", token: tokensA[i++] });
    } else {
      operations.push({ type: "added", token: tokensB[j++] });
    }
  }
  while (i < tokensA.length) operations.push({ type: "removed", token: tokensA[i++] });
  while (j < tokensB.length) operations.push({ type: "added", token: tokensB[j++] });
  return {
    operations,
    tailA: textA.slice(matchesA.length ? matchesA.at(-1).index + matchesA.at(-1)[0].length : 0),
    tailB: textB.slice(matchesB.length ? matchesB.at(-1).index + matchesB.at(-1)[0].length : 0),
  };
}

function appendDiffText(target, diff, side) {
  for (const operation of diff.operations) {
    if (operation.type !== "equal" && operation.type !== side) continue;
    const token = operation.type === "equal" ? (side === "removed" ? operation.tokenA : operation.tokenB) : operation.token;
    target.append(document.createTextNode(token.before));
    if (operation.type === "equal") target.append(document.createTextNode(token.word));
    else {
      const mark = document.createElement("span");
      mark.className = operation.type === "removed" ? "lx-diff-removed" : "lx-diff-added";
      mark.textContent = token.word;
      target.append(mark);
    }
  }
  target.append(document.createTextNode(side === "removed" ? diff.tailA : diff.tailB));
}

function renderComparisonCard(result) {
  const status = String(result.status || "changed").toLowerCase();
  const card = document.createElement("article");
  card.className = `comparison-result lx-comparison-card lx-result-${status}`;
  const header = document.createElement("div");
  header.className = "lx-result-header";
  const tags = document.createElement("div");
  tags.className = "lx-result-tags";
  const type = document.createElement("span");
  type.className = "lx-clause-type-chip";
  type.textContent = String(result.clause_type || "Clause").toUpperCase();
  tags.append(type, comparisonStatusChip(status));
  const favors = document.createElement("span");
  const favor = String(result.who_favors || "unclear").toLowerCase();
  favors.className = `lx-favors-chip lx-favors-${favor}`;
  favors.textContent = favor === "client" ? "Favors Client" : favor === "vendor" ? "Favors Vendor" : favor === "neither" ? "Neutral" : "Unclear";
  const summary = document.createElement("p");
  summary.className = "lx-result-summary";
  summary.textContent = status === "unmatched"
    ? "Matching was uncertain. Review this clause manually."
    : result.summary || "No comparison summary was provided.";
  header.append(tags, summary);
  if (status !== "unmatched") header.append(favors);
  card.append(header);
  if (result.reason) {
    const reason = document.createElement("p");
    reason.className = "lx-result-reason";
    reason.textContent = result.reason;
    card.append(reason);
  }

  const versions = document.createElement("div");
  versions.className = "lx-version-grid";
  const refA = result.document_a_clause;
  const refB = result.document_b_clause;
  const diff = status === "changed" && refA && refB ? makeWordDiff(refA.text || "", refB.text || "") : null;
  for (const [side, ref] of [["A", refA], ["B", refB]]) {
    const source = document.createElement("section");
    source.className = `lx-version-column lx-version-${side.toLowerCase()}`;
    const label = document.createElement("div");
    label.className = "lx-version-label";
    const sideName = document.createElement("span");
    sideName.textContent = `VERSION ${side} · `;
    label.append(sideName);
    if (ref) {
      const pageLink = document.createElement("a");
      pageLink.href = ref.page_url;
      pageLink.textContent = `PAGE ${ref.page_number}`;
      pageLink.addEventListener("click", event => {
        event.preventDefault();
        openPdfPage(ref.page_url, ref.page_number);
      });
      label.append(pageLink);
    } else {
      const noPage = document.createElement("span");
      noPage.textContent = "PAGE —";
      label.append(noPage);
    }
    const body = document.createElement("p");
    body.className = "lx-clause-text";
    if (!ref) {
      body.classList.add("lx-clause-absent");
      body.textContent = status === "unmatched"
        ? `No confident match in version ${side}. Review the source manually.`
        : `This clause is not in version ${side}.`;
    } else if (status === "added" && side === "B") {
      const added = document.createElement("span");
      added.className = "lx-diff-added";
      added.textContent = ref.text || "";
      body.append(added);
    } else if (status === "removed" && side === "A") {
      const removed = document.createElement("span");
      removed.className = "lx-diff-removed";
      removed.textContent = ref.text || "";
      body.append(removed);
    } else if (status === "changed" && diff) {
      appendDiffText(body, diff, side === "A" ? "removed" : "added");
    } else {
      body.textContent = ref.text || "";
    }
    source.append(label, body);
    versions.append(source);
  }
  card.append(versions);
  return card;
}

async function pollComparison(comparisonId) {
  while (activeComparisonId === comparisonId) {
    const response = await apiFetch(`/comparisons/${comparisonId}`);
    const state = await response.json();
    if (!response.ok) throw new Error(state.detail || "Could not get comparison status");
    if (state.status === "Ready") {
      comparisonStatus.textContent = `Comparison ready: ${state.results.length} ${state.results.length === 1 ? "clause" : "clauses"}.`;
      renderComparison(state);
      return;
    }
    if (state.status === "Error") throw new Error(state.error || "Comparison failed. Please retry.");
    comparisonStatus.textContent = "Comparing matched clauses…";
    await new Promise(resolve => setTimeout(resolve, 1500));
  }
}

compareButton.addEventListener("click", async () => {
  if (compareButton.disabled) return;
  activeComparisonFilter = "all";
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
      comparisonStatus.textContent = `Comparison ready: ${state.results.length} ${state.results.length === 1 ? "clause" : "clauses"}.`;
      renderComparison(state);
    } else {
      await pollComparison(activeComparisonId);
    }
  } catch (error) {
    comparisonStatus.textContent = error.message || "The comparison could not finish. Please retry.";
  } finally {
    updateCompareButton();
  }
});

function severityName(flag) {
  const key = String(flag.severity || "").trim().toLowerCase();
  return { high: "High", medium: "Medium", low: "Low" }[key] || "Review";
}

function renderIssueAnalysis(state) {
  showIssueProgress(state);
  issueFlags.replaceChildren();
  const flags = Array.isArray(state.flags) ? state.flags : [];
  if (flags.length) {
    const filters = document.createElement("div");
    filters.className = "lx-topic-list";
    filters.setAttribute("role", "group");
    filters.setAttribute("aria-label", "Filter findings by severity");
    for (const level of ["All", "High", "Medium", "Low", "Review"]) {
      const count = level === "All" ? flags.length : flags.filter(flag => severityName(flag) === level).length;
      if (!count) continue;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "lx-filter-pill";
      button.textContent = level + " (" + count + ")";
      button.setAttribute("aria-pressed", String(level === "All"));
      button.addEventListener("click", () => {
        for (const option of filters.children) option.setAttribute("aria-pressed", String(option === button));
        for (const card of issueFlags.querySelectorAll("[data-severity]")) {
          card.hidden = level !== "All" && card.dataset.severity !== level;
        }
      });
      filters.append(button);
    }
    issueFlags.append(filters);
  }
  if (!flags.length) {
    const empty = document.createElement("p");
    empty.className = "lx-review-empty";
    empty.textContent = "No issues were flagged for this perspective.";
    issueFlags.append(empty);
  }
  for (const flag of flags) {
    const card = document.createElement("article");
    card.className = `issue-flag lx-finding-card lx-finding-${String(flag.severity || "unknown").toLowerCase()}`;
    const heading = document.createElement("div");
    heading.className = "issue-flag-heading lx-finding-heading";
    const title = document.createElement("h3");
    title.className = "lx-finding-title";
    title.textContent = flag.title || "Review finding";
    const metadata = document.createElement("div");
    metadata.className = "lx-finding-metadata";
    if (flag.category) {
      const category = document.createElement("span");
      category.className = "lx-finding-category";
      category.textContent = flag.category;
      metadata.append(category);
    }
    const severity = document.createElement("span");
    card.dataset.severity = severityName(flag);
    severity.className = "severity severity-" + card.dataset.severity.toLowerCase() + " lx-severity-label";
    severity.textContent = card.dataset.severity;
    metadata.append(severity);
    heading.append(title, metadata);
    const description = document.createElement("p");
    description.className = "lx-finding-description";
    description.textContent = flag.description || "";
    card.append(heading);
    if (description.textContent) card.append(description);
    if (flag.evidence) {
      const evidence = document.createElement("blockquote");
      evidence.className = "lx-finding-evidence";
      const label = document.createElement("span");
      label.textContent = "Evidence";
      const quote = document.createElement("p");
      quote.textContent = flag.evidence;
      evidence.append(label, quote);
      card.append(evidence);
    }
    const references = Array.isArray(flag.references) ? flag.references : [];
    const seenPages = new Set();
    for (const ref of references) {
      if (seenPages.has(ref.page_number)) continue;
      seenPages.add(ref.page_number);
      const link = document.createElement("a");
      link.className = "page-link issue-page-link lx-finding-page";
      link.href = ref.page_url;
      link.textContent = `Open source · page ${ref.page_number}`;
      link.addEventListener("click", event => {
        event.preventDefault();
        openPdfPage(ref.page_url, ref.page_number);
      });
      card.append(link);
    }
    issueFlags.append(card);
  }
  renderExtractedValues(state.extracted_values);
}

function showIssueProgress(state) {
  const progress = state.progress;
  issueProgress.hidden = !progress || state.status !== "Processing";
  issueProgress.value = progress?.percent || 0;
  const metrics = state.metrics;
  issueMetrics.hidden = !metrics;
  issueMetrics.textContent = metrics
    ? `Processing time: ${Number(metrics.seconds || 0).toFixed(1)}s · API calls: ${metrics.api_calls || 0} · Retries: ${metrics.retries || 0} · Failures: ${metrics.failures || 0}`
    : "";
}

function renderExtractedValues(records) {
  extractedValues.replaceChildren();
  if (!Array.isArray(records) || !records.length) {
    extractedValues.textContent = "No values extracted yet.";
    return;
  }

  const fields = [
    ["notice_days", "Notice days"], ["liability_cap", "Liability cap"],
    ["liability_cap_amount", "Cap amount"], ["cap_currency", "Cap currency"],
    ["interest_rate_percent", "Interest rate (%)"], ["interest_period", "Interest period"],
    ["auto_renewal", "Auto-renewal"], ["governing_law", "Governing law"],
    ["risk_bearer", "Risk bearer"],
  ];
  for (const record of records) {
    const values = record.values || {};
    const card = document.createElement("article");
    card.className = "lx-extracted-card";
    const title = document.createElement("h4");
    title.textContent = (record.clause_type || "Clause") + " · page " + record.page_number;
    const list = document.createElement("dl");
    for (const [key, label] of fields) {
      let value = values[key];
      if (key === "interest_period" && !value) value = "unknown";
      if (value === null || value === undefined || value === "") continue;
      const term = document.createElement("dt");
      term.textContent = label;
      const definition = document.createElement("dd");
      definition.textContent = String(value);
      list.append(term, definition);
    }
    card.append(title, list);
    const quote = values.value_quotes?.interest_rate_percent;
    if (typeof quote === "string" && quote.trim()) {
      const evidence = document.createElement("blockquote");
      evidence.className = "lx-finding-evidence";
      const label = document.createElement("span");
      label.textContent = "Extracted interest quote";
      const text = document.createElement("p");
      text.textContent = quote;
      evidence.append(label, text);
      card.append(evidence);
    }
    extractedValues.append(card);
  }
}

async function pollIssueAnalysis() {
  const perspective = perspectiveInput.value;
  const documentId = activeDocumentId;
  while (documentId && documentId === activeDocumentId && perspective === perspectiveInput.value) {
    const url = `/documents/${activeDocumentId}/issues?perspective=${encodeURIComponent(perspective)}`;
    const response = await apiFetch(url);
    const state = await response.json();
    if (activeDocumentId !== documentId || perspective !== perspectiveInput.value) return;
    if (!response.ok) throw new Error(state.detail || "Could not read issue analysis status");
    showIssueProgress(state);
    issueStatus.textContent = state.status === "Processing"
      ? (state.progress?.total
        ? `${state.progress.completed} of ${state.progress.total} clauses reviewed · ${state.progress.percent}%`
        : "Reviewing clauses…") :
      state.status === "Ready" ? `${state.flags.length} ${state.flags.length === 1 ? "finding" : "findings"} · ${perspective} review` :
      state.status === "Error" ? (state.error || "The risk review could not be completed. Please try again.") : "Preparing issue analysis…";
    if (state.status === "Ready") {
      renderIssueAnalysis(state);
      return;
    }
    if (state.status === "Error") return;
    await new Promise(resolve => setTimeout(resolve, 1500));
  }
}

function syncPerspectiveToggle() {
  document.querySelectorAll(".lx-perspective-option").forEach(button => {
    const selected = button.dataset.perspective === perspectiveInput.value;
    button.setAttribute("aria-pressed", String(selected));
    button.classList.toggle("is-selected", selected);
  });
}

document.querySelectorAll(".lx-perspective-option").forEach(button => {
  button.addEventListener("click", () => {
    perspectiveInput.value = button.dataset.perspective;
    perspectiveInput.dispatchEvent(new Event("change", { bubbles: true }));
  });
});

perspectiveInput.addEventListener("change", () => {
  showIssueProgress({});
  syncPerspectiveToggle();
  saveSetting("lexai.perspective", perspectiveInput.value);
  issueFlags.replaceChildren();
  extractedValues.textContent = "No values extracted yet.";
  issueStatus.textContent = perspectiveInput.value ? "Analyze to see risks from your perspective." : "Choose Client or Vendor after the PDF is ready.";
  analyzeIssuesButton.disabled = !ready || !perspectiveInput.value;
});

analyzeIssuesButton.addEventListener("click", async () => {
  if (!activeDocumentId || !ready || !perspectiveInput.value) return;
  const perspective = perspectiveInput.value;
  const documentId = activeDocumentId;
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
    if (activeDocumentId !== documentId || perspective !== perspectiveInput.value) return;
    if (!response.ok) throw new Error(state.detail || "Could not start issue analysis");
    if (state.status === "Ready") {
      renderIssueAnalysis(state);
      issueStatus.textContent = `${state.flags.length} ${state.flags.length === 1 ? "finding" : "findings"} · ${perspective} review`;
    } else {
      await pollIssueAnalysis();
    }
  } catch {
    issueStatus.textContent = "The risk review could not start or finish. Please try again.";
  } finally {
    analyzeIssuesButton.disabled = !ready || !perspectiveInput.value;
  }
});

const sourcePreview = document.querySelector("#sourcePreview");
const previewFrame = document.querySelector("#sourcePreviewFrame");
sourcePreview.addEventListener("close", () => previewFrame.removeAttribute("src"));

function openPdfPage(path, page) {
  const url = pageOnlyUrl(path, page);
  document.querySelector("#sourcePreviewTitle").textContent = "Page " + page;
  document.querySelector("#sourcePreviewOpen").href = url;
  previewFrame.src = url;
  sourcePreview.showModal();
}

function pageOnlyUrl(path, page) {
  // Older saved citations point at the full PDF; convert them to its cited page.
  const cleanPath = path.split("#", 1)[0];
  if (/\/file$/.test(cleanPath)) return `${cleanPath.replace(/\/file$/, "")}/pages/${page}`;
  return cleanPath;
}

function formatSourcePages(refs) {
  const pages = [...new Set(refs.map(ref => Number(ref.page_number)))]
    .filter(page => Number.isInteger(page) && page > 0).sort((a, b) => a - b);
  if (!pages.length) return "Source";
  const ranges = [];
  for (let i = 0; i < pages.length; i++) {
    const first = pages[i];
    while (pages[i + 1] === pages[i] + 1) i++;
    ranges.push(first === pages[i] ? first : first + "–" + pages[i]);
  }
  return (pages.length === 1 ? "Page " : "Pages ") + ranges.join(", ");
}

function renderSummary(points) {
  summaryPoints.replaceChildren();
  emailSummaryButton.disabled = !Array.isArray(points) || !points.length;
  if (!Array.isArray(points) || !points.length) {
    const empty = document.createElement("p");
    empty.className = "lx-summary-empty";
    empty.textContent = "No clauses were available to summarize.";
    summaryPoints.append(empty);
    return;
  }
  const sources = document.createElement("section");
  sources.className = "lx-summary-sources";
  const sourcesToggle = document.createElement("button");
  sourcesToggle.className = "lx-summary-sources-toggle";
  sourcesToggle.type = "button";
  sourcesToggle.textContent = "Show sources";
  sourcesToggle.setAttribute("aria-expanded", "false");
  const sourcesContent = document.createElement("div");
  sourcesContent.className = "lx-summary-sources-content";
  sourcesContent.hidden = true;
  sourcesToggle.addEventListener("click", () => {
    const isExpanded = sourcesToggle.getAttribute("aria-expanded") === "true";
    sourcesToggle.setAttribute("aria-expanded", String(!isExpanded));
    sourcesToggle.textContent = isExpanded ? "Show sources" : "Hide sources";
    sourcesContent.hidden = isExpanded;
  });
  sources.append(sourcesToggle, sourcesContent);
  for (const [index, point] of points.entries()) {
    const item = document.createElement("p");
    item.className = "summary-paragraph";
    item.id = "summary-point-" + (index + 1);
    const number = document.createElement("span");
    number.className = "lx-summary-number";
    number.textContent = String(index + 1).padStart(2, "0");
    const body = document.createElement("span");
    body.textContent = point.text || "";
    item.append(number, body);
    const refs = document.createElement("div");
    refs.className = "summary-refs lx-summary-refs";
    const clauseRefs = Array.isArray(point.clause_refs) ? point.clause_refs : [];
    for (const [position, ref] of clauseRefs.entries()) {
      const link = document.createElement("a");
      link.className = "page-link lx-summary-ref";
      link.href = ref.page_url;
      const label = ref.clause_number ? "Clause " + ref.clause_number :
        (ref.clause_type && ref.clause_type !== "other" ? ref.clause_type : "Passage") + " · " + (position + 1);
      link.title = "Page " + ref.page_number;
      link.textContent = label;
      link.setAttribute("aria-label", `Open ${label}, page ${ref.page_number} for paragraph ${index + 1}`);
      link.addEventListener("click", event => {
        event.preventDefault();
        openPdfPage(ref.page_url, ref.page_number);
      });
      refs.append(link);
    }
    if (clauseRefs.length) {
      const row = document.createElement("div");
      row.className = "lx-source-row";
      const paragraph = document.createElement("a");
      paragraph.href = "#" + item.id;
      paragraph.textContent = "Paragraph " + (index + 1);
      const pageSummary = document.createElement("span");
      pageSummary.className = "lx-summary-pages";
      pageSummary.textContent = formatSourcePages(clauseRefs);
      const clauseDetails = document.createElement("details");
      clauseDetails.className = "lx-summary-clause-details";
      const clauseToggle = document.createElement("summary");
      clauseToggle.textContent = "Show clauses (" + clauseRefs.length + ")";
      clauseDetails.addEventListener("toggle", () => {
        clauseToggle.textContent = (clauseDetails.open ? "Hide" : "Show") + " clauses (" + clauseRefs.length + ")";
      });
      clauseDetails.append(clauseToggle, refs);
      row.append(paragraph, pageSummary, clauseDetails);
      sourcesContent.append(row);
    }
    summaryPoints.append(item);
  }
  if (sourcesContent.children.length) summaryPoints.append(sources);
}

async function pollSummary() {
  const documentId = activeDocumentId;
  while (documentId && documentId === activeDocumentId) {
    const response = await apiFetch(`/documents/${activeDocumentId}/summary`);
    const state = await response.json();
    if (activeDocumentId !== documentId) return;
    if (!response.ok) throw new Error(state.detail || "Could not read summary status");
    summaryStatus.textContent = state.status === "Processing" ? "Summarizing clauses…" :
      state.status === "Ready" ? (state.points.length ? "Summary ready - selected original clauses" : "No clauses were extracted.") :
      state.status === "Error" ? (state.error || "The summary could not be completed. Please try again.") : "Preparing summary…";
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
  const documentId = activeDocumentId;
  summarizeButton.disabled = true;
  summaryStatus.textContent = "Starting clause summaries…";
  summaryPoints.replaceChildren();
  emailSummaryButton.disabled = true;
  try {
    const response = await apiFetch(`/documents/${activeDocumentId}/summary`, { method: "POST" });
    const state = await response.json();
    if (activeDocumentId !== documentId) return;
    if (!response.ok) throw new Error(state.detail || "Could not start summarization");
    if (state.status === "Ready") {
      summaryStatus.textContent = state.points.length ? "Summary ready - selected original clauses" : "No clauses were extracted.";
      renderSummary(state.points);
    } else {
      await pollSummary();
    }
  } catch {
    summaryStatus.textContent = "The summary could not start or finish. Please try again shortly.";
  } finally {
    summarizeButton.disabled = !ready;
  }
});

function assistantAvatar() {
  const avatar = document.createElement("span");
  avatar.className = "lx-assistant-avatar";
  avatar.append(makeIcon("M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8zM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"));
  return avatar;
}

function addMessage(text, role, citations = []) {
  if (conversation.querySelector(".welcome-card")) conversation.replaceChildren();
  const row = document.createElement("div");
  row.className = `message-row lx-message-row ${role}`;
  const bubble = document.createElement("div");
  bubble.className = "bubble lx-bubble";
  bubble.textContent = text;
  if (role === "assistant") row.append(assistantAvatar());
  row.append(bubble);
  if (role === "assistant" && citations.length) row.append(buildAnswerSources(text, citations));
  conversation.append(row);
  conversation.scrollTop = conversation.scrollHeight;
  return row;
}

function setCitationButtonsSelected(container, index) {
  if (!container) return;
  container.querySelectorAll("button[data-citation-index]").forEach(button => {
    const selected = Number(button.dataset.citationIndex) === index;
    button.classList.toggle("is-selected", selected);
    button.setAttribute("aria-pressed", String(selected));
  });
}

function buildAnswerSources(answer, citations) {
  const sourceRow = document.createElement("div");
  sourceRow.className = "lx-answer-sources";
  const title = document.createElement("span");
  title.className = "lx-sources-label";
  title.textContent = "Sources";
  const chips = document.createElement("div");
  chips.className = "lx-answer-citation-list";
  currentCitationsList = chips;
  citations.forEach((citation, index) => {
    const chip = document.createElement("button");
    chip.className = "lx-citation-chip";
    chip.type = "button";
    chip.dataset.citationIndex = String(index);
    chip.textContent = `${index + 1} · Page ${citation.page_number}`;
    chip.addEventListener("click", () => {
      currentCitationsList = chips;
      if (currentCitations !== citations) {
        currentCitations = citations;
        renderLatestCitationChips(citations, false);
      }
      selectCitation(citation, index);
    });
    chips.append(chip);
  });
  const copy = document.createElement("button");
  copy.className = "lx-copy-answer";
  copy.type = "button";
  copy.setAttribute("aria-label", "Copy answer");
  copy.title = "Copy answer";
  copy.append(makeIcon("M8 8h11a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V10a2 2 0 0 1 2-2zM16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h1"));
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(answer);
      copy.replaceChildren(makeIcon("m5 12 4 4L19 6"));
      copy.setAttribute("aria-label", "Answer copied");
      copy.title = "Copied";
      window.setTimeout(() => {
        copy.replaceChildren(makeIcon("M8 8h11a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V10a2 2 0 0 1 2-2zM16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h1"));
        copy.setAttribute("aria-label", "Copy answer");
        copy.title = "Copy answer";
      }, 1500);
    } catch {
      copy.setAttribute("aria-label", "Could not copy answer");
    }
  });
  sourceRow.append(title, chips, copy);
  return sourceRow;
}

function clearAssistantSource(releasePdf = false) {
  currentCitations = [];
  currentCitationIndex = -1;
  sourceCitationChips.replaceChildren();
  sourceSnippet.hidden = true;
  sourceSnippet.textContent = "";
  sourcePageRequestId += 1;
  if (releasePdf) {
    if (sourceBlobUrl) URL.revokeObjectURL(sourceBlobUrl);
    sourceBlobUrl = null;
    sourceBlobDocumentId = null;
    sourceBlobPageNumber = null;
    sourceFrame.removeAttribute("src");
    sourceFrame.hidden = true;
    sourceFrameWrap.hidden = true;
  }
  showSourceMessage(activeDocumentId ? "Select a citation to view its page." : "Select a document to view its source.");
  previousCitationButton.disabled = true;
  nextCitationButton.disabled = true;
  openCitationTabButton.disabled = true;
}

function showSourceMessage(message) {
  sourceEmptyState.textContent = message;
  sourceEmptyState.hidden = false;
  sourceFrameWrap.hidden = true;
  sourceFrame.hidden = true;
}

function setAssistantTab(tabName) {
  const showSource = tabName === "source";
  assistantLayout.dataset.activePanel = showSource ? "source" : "chat";
  chatViewTab.classList.toggle("is-active", !showSource);
  sourceViewTab.classList.toggle("is-active", showSource);
  chatViewTab.setAttribute("aria-selected", String(!showSource));
  sourceViewTab.setAttribute("aria-selected", String(showSource));
  chatViewTab.tabIndex = showSource ? -1 : 0;
  sourceViewTab.tabIndex = showSource ? 0 : -1;
}

function showAssistantSourceView() {
  setAssistantTab("source");
  const citation = currentCitations[currentCitationIndex];
  if (activeDocumentId) loadAssistantSourcePage(citation?.page_number || sourceBlobPageNumber || 1, citation?.snippet || "");
}

async function loadAssistantSourcePage(pageNumber, snippet = "") {
  const page = Number.parseInt(pageNumber, 10);
  if (!activeDocumentId || !Number.isInteger(page) || page < 1) {
    showSourceMessage("Select a document to view its source.");
    return;
  }
  const requestId = ++sourcePageRequestId;
  if (sourceBlobUrl && sourceBlobDocumentId === activeDocumentId && sourceBlobPageNumber === page) {
    sourceFrame.src = `${sourceBlobUrl}#page=1`;
    sourceFrameWrap.hidden = false;
    sourceFrame.hidden = false;
    sourceEmptyState.hidden = true;
    sourceSnippet.textContent = snippet ? `Cited passage: “${snippet}”` : "";
    sourceSnippet.hidden = !snippet;
    openCitationTabButton.disabled = currentCitationIndex < 0;
    return;
  }

  showSourceMessage("Loading source page…");
  sourceSnippet.hidden = true;
  try {
    const response = await apiFetch(`/documents/${encodeURIComponent(activeDocumentId)}/pages/${page}`);
    if (!response.ok) throw new Error("Could not load this PDF page.");
    const nextBlobUrl = URL.createObjectURL(await response.blob());
    if (requestId !== sourcePageRequestId || activeDocumentId == null) {
      URL.revokeObjectURL(nextBlobUrl);
      return;
    }
    if (sourceBlobUrl) URL.revokeObjectURL(sourceBlobUrl);
    sourceBlobUrl = nextBlobUrl;
    sourceBlobDocumentId = activeDocumentId;
    sourceBlobPageNumber = page;
    sourceFrame.src = `${sourceBlobUrl}#page=1`;
    sourceFrameWrap.hidden = false;
    sourceFrame.hidden = false;
    sourceEmptyState.hidden = true;
    sourceSnippet.textContent = snippet ? `Cited passage: “${snippet}”` : "";
    sourceSnippet.hidden = !snippet;
    openCitationTabButton.disabled = currentCitationIndex < 0;
  } catch {
    if (requestId === sourcePageRequestId) showSourceMessage("Could not load this PDF page. Select a citation to try again.");
  }
}

async function selectCitation(citation, index, switchToSource = true) {
  currentCitationIndex = index;
  setCitationButtonsSelected(sourceCitationChips, index);
  const answerLists = conversation.querySelectorAll(".lx-answer-citation-list");
  for (const list of answerLists) {
    setCitationButtonsSelected(list, list === currentCitationsList ? index : -1);
  }
  previousCitationButton.disabled = index <= 0;
  nextCitationButton.disabled = index >= currentCitations.length - 1;
  openCitationTabButton.disabled = true;
  if (switchToSource && window.matchMedia("(max-width: 1100px)").matches) setAssistantTab("source");
  await loadAssistantSourcePage(citation.page_number, citation.snippet || "");
}

function showSearchingMessage() {
  if (conversation.querySelector(".welcome-card")) conversation.replaceChildren();
  const row = document.createElement("div");
  row.className = "message-row lx-message-row assistant";
  row.append(assistantAvatar());
  const bubble = document.createElement("div");
  bubble.className = "bubble lx-bubble lx-searching-bubble";
  const dots = document.createElement("span");
  dots.className = "lx-searching-dots";
  dots.setAttribute("aria-hidden", "true");
  dots.textContent = "•••";
  const label = document.createElement("span");
  label.textContent = "Searching the contract";
  bubble.append(dots, label);
  row.append(bubble);
  conversation.append(row);
  conversation.scrollTop = conversation.scrollHeight;
  return { row, bubble };
}

function renderLatestCitationChips(citations, selectFirst = true) {
  sourceCitationChips.replaceChildren();
  citations.forEach((citation, index) => {
    const chip = document.createElement("button");
    chip.className = "lx-citation-chip";
    chip.type = "button";
    chip.dataset.citationIndex = String(index);
    chip.textContent = `${index + 1} · Page ${citation.page_number}`;
    chip.addEventListener("click", () => selectCitation(citation, index));
    sourceCitationChips.append(chip);
  });
  previousCitationButton.disabled = true;
  nextCitationButton.disabled = citations.length < 2;
  openCitationTabButton.disabled = citations.length === 0;
  if (!citations.length) {
    sourceEmptyState.textContent = "This answer has no page citations.";
    return;
  }
  sourceEmptyState.textContent = "Select a citation to view its page.";
  if (selectFirst) selectCitation(citations[0], 0, false);
}

async function updateStatus(taskId = null) {
  const documentId = activeDocumentId;
  while (documentId && activeDocumentId === documentId) {
    await refreshUploadTaskProgress(taskId, documentId);
    try {
      const response = await apiFetch(`/documents/${documentId}`);
      if (!response.ok) throw new Error("Could not get document status");
      const document = await response.json();
      if (activeDocumentId !== documentId) return;
      setStatus(document.status);
      if (document.status === "Ready") {
        renderUploadProgress(taskId ? { status: "Success", progress: 100 } : null);
        uploadMessage.textContent = "Your document is ready for questions.";
        refreshDocuments();
        return;
      }
      if (document.status === "Error") {
        renderUploadProgress({ status: "Error" });
        uploadMessage.textContent = "Processing could not finish. Retry this PDF to try again.";
        uploadMessage.classList.add("error");
        refreshDocuments();
        return;
      }
    } catch {
      if (activeDocumentId !== documentId) return;
      reviewActionError = "Could not refresh processing status. Choose the document again to retry.";
      renderReviewContext();
      renderUploadProgress({ status: "Error" });
      setDocumentActionError("Could not check document status. Please refresh the library.");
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
  const button = uploadForm.querySelector("button[type='submit']");
  button.disabled = true;
  button.textContent = "Uploading PDF…";
  uploadMessage.classList.remove("error");
  uploadMessage.textContent = "Uploading PDF…";
  try {
    const result = await sendDocumentUpload(file);
    if (!result) return;
    button.textContent = "Processing…";
    renderUploadProgress({ status: "Queued" });
    uploadMessage.textContent = "Your PDF is uploaded. Processing is starting.";
    activeDocumentId = result.document_id;
    saveSetting(DOCUMENT_STORAGE_KEY, activeDocumentId);
    summaryPoints.replaceChildren();
    summaryStatus.textContent = "Available when document processing finishes.";
    issueFlags.replaceChildren();
    issueStatus.textContent = "Choose Client or Vendor after the PDF is ready.";
    extractedValues.textContent = "No values extracted yet.";
    clearAssistantSource(true);
    documentName.textContent = file.name;
    activeDocumentContext.classList.remove("hidden");
    setStatus(result.status);
    await refreshDocuments();
    conversation.replaceChildren();
    addMessage(`I’m processing “${file.name}”. You can ask questions when it is ready.`, "assistant");
    await updateStatus(result.task_id);
    await refreshDocuments();
  } catch (error) {
    setDocumentActionError(error.message || "Could not upload this PDF. Check the file and try again.");
  } finally {
    button.disabled = false;
    button.textContent = "Upload PDF";
  }
});

questionForm.addEventListener("submit", async event => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question || !activeDocumentId || !ready || chatBusy) return;
  const version = chatVersion;
  chatBusy = true;
  addMessage(question, "user");
  questionInput.value = "";
  const documentId = activeDocumentId;
  const pending = showSearchingMessage();
  updateAssistantAvailability();
  askButton.disabled = true;

  try {
    const response = await apiFetch("/questions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document_id: activeDocumentId, question }),
    });
    let result;
    try {
      result = await response.json();
    } catch {
      throw new Error(`Could not get an answer (HTTP ${response.status}). Please try again.`);
    }
    if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Could not get an answer. Please try again.");
    if (activeDocumentId !== documentId || !pending.row.isConnected) return;
    chatMemoryStatus.textContent = result.memory_saved === false
      ? "This exchange wasn’t saved. Include context in your next question." : chatHint;
    const answer = result.answer || "not found";
    clearAssistantSource();
    currentCitations = result.citations || [];
    currentCitationIndex = -1;
    pending.bubble.classList.remove("lx-searching-bubble");
    pending.bubble.textContent = answer;
    if (currentCitations.length) pending.row.append(buildAnswerSources(answer, currentCitations));
    renderLatestCitationChips(currentCitations);
    conversation.scrollTop = conversation.scrollHeight;
  } catch (error) {
    pending.bubble.classList.remove("lx-searching-bubble");
    if (activeDocumentId !== documentId || !pending.row.isConnected) return;
    pending.bubble.textContent = error.message;
    clearAssistantSource();
  } finally {
    if (version === chatVersion) {
      chatBusy = false;
      updateAssistantAvailability();
      if (assistantLayout.dataset.activePanel === "chat") questionInput.focus();
    }
  }
});

document.querySelectorAll(".lx-prompt-chip").forEach(button => {
  button.addEventListener("click", () => {
    questionInput.value = button.textContent;
    questionInput.focus();
    questionInput.dispatchEvent(new Event("input", { bubbles: true }));
  });
});

chatViewTab.addEventListener("click", () => setAssistantTab("chat"));
sourceViewTab.addEventListener("click", showAssistantSourceView);
document.querySelector("#assistantViewTabs").addEventListener("keydown", event => {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  event.preventDefault();
  const nextTab = event.key === "Home" || event.key === "ArrowLeft" ? chatViewTab : sourceViewTab;
  nextTab.focus();
  if (nextTab === chatViewTab) setAssistantTab("chat");
  else showAssistantSourceView();
});

questionInput.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && !event.nativeEvent?.isComposing) {
    event.preventDefault();
    questionForm.requestSubmit();
  }
});

previousCitationButton.addEventListener("click", () => {
  if (currentCitationIndex > 0) selectCitation(currentCitations[currentCitationIndex - 1], currentCitationIndex - 1);
});
nextCitationButton.addEventListener("click", () => {
  if (currentCitationIndex < currentCitations.length - 1) selectCitation(currentCitations[currentCitationIndex + 1], currentCitationIndex + 1);
});
openCitationTabButton.addEventListener("click", () => {
  const citation = currentCitations[currentCitationIndex];
  if (activeDocumentId && citation) {
    window.open(`/documents/${encodeURIComponent(activeDocumentId)}/pages/${citation.page_number}`, "_blank", "noopener");
  }
});

questionInput.addEventListener("input", () => {
  questionInput.style.height = "auto";
  questionInput.style.height = `${Math.min(questionInput.scrollHeight, 100)}px`;
});

logoutButton.addEventListener("click", async () => {
  if (!window.confirm("Are you sure you want to log out?")) return;
  logoutButton.disabled = true;
  clearLexaiStorage();
  try {
    await fetch("/auth/logout", { method: "POST" });
  } catch { /* navigate to login even if the logout request cannot connect */ }
  window.location.replace("/login");
});

const clauseForm = document.querySelector("#findClauseForm");
const clauseControls = document.querySelector("#clauseControls");
const clauseQuery = document.querySelector("#findClauseQuery");
const clauseStatus = document.querySelector("#findClauseStatus");
const clauseResults = document.querySelector("#findClauseResults");
const clauseTopics = document.querySelector("#clauseTopics");
const clauseChooseDocument = document.querySelector("#clauseChooseDocument");
let clauseRequest = null;

function syncClauseSearch() {
  const enabled = Boolean(activeDocumentId && ready);
  clauseRequest?.abort();
  clauseRequest = null;
  clauseControls.disabled = !enabled;
  clauseChooseDocument.hidden = enabled;
  clauseResults.replaceChildren();
  clauseStatus.textContent = enabled ? "" : "Select a ready PDF to search its clauses.";
  clauseQuery.value = "";
  document.querySelector("#clauseBriefs").checked = false;
  updateTopicButtons();
}

clauseChooseDocument.addEventListener("click", () => globalSearchButton.click());

function updateTopicButtons() {
  for (const button of clauseTopics.children) {
    button.setAttribute("aria-pressed", String(button.textContent.toLowerCase() === clauseQuery.value.trim().toLowerCase()));
  }
}

for (const topic of ["Payment", "Termination", "Renewal", "Liability", "Indemnity", "Confidentiality", "Governing law"]) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "lx-filter-pill";
  button.textContent = topic;
  button.addEventListener("click", () => {
    clauseQuery.value = topic;
    clauseForm.requestSubmit();
  });
  clauseTopics.append(button);
}
clauseQuery.addEventListener("input", updateTopicButtons);

function clauseResult(clause, index) {
  const card = document.createElement("article");
  card.className = "lx-clause-match";
  const header = document.createElement("div");
  header.className = "lx-match-heading";
  const title = document.createElement("h2");
  const number = clause.text.match(/^\s*(?:clause\s+)?(\d+(?:\.\d+)*)[.)]?(?=\s|$)/i);
  title.textContent = number ? "Clause " + number[1] : "Passage " + (index + 1);
  const link = document.createElement("a");
  link.href = pageOnlyUrl(clause.page_url, clause.page_number);
  link.textContent = "View page " + clause.page_number;
  link.append(makeIcon("M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0"));
  link.addEventListener("click", event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    openPdfPage(clause.page_url, clause.page_number);
  });
  header.append(title, link);
  card.append(header);
  if (clause.brief) {
    const brief = document.createElement("p");
    brief.className = "lx-match-brief";
    brief.textContent = "AI brief · " + clause.brief;
    card.append(brief);
  }
  const text = document.createElement("p");
  text.className = "lx-clause-text";
  text.textContent = clause.text;
  card.append(text);
  if (clause.text.length > 450) {
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "lx-summary-sources-toggle";
    const showText = expanded => {
      text.textContent = expanded ? clause.text : clause.text.slice(0, 400).trimEnd() + "…";
      toggle.textContent = expanded ? "Show less" : "Show full clause";
      toggle.setAttribute("aria-expanded", String(expanded));
    };
    showText(false);
    toggle.addEventListener("click", () => showText(toggle.getAttribute("aria-expanded") !== "true"));
    card.append(toggle);
  }
  return card;
}

clauseForm.addEventListener("submit", async event => {
  event.preventDefault();
  const query = clauseQuery.value.trim();
  if (!ready || !activeDocumentId) return;
  if (!query) {
    clauseQuery.value = "";
    clauseQuery.reportValidity();
    return;
  }
  clauseRequest?.abort();
  const request = new AbortController();
  clauseRequest = request;
  const includeBriefs = document.querySelector("#clauseBriefs").checked;
  clauseResults.replaceChildren();
  updateTopicButtons();
  clauseStatus.textContent = includeBriefs ? "Finding clauses and preparing AI briefs…" : "Finding clauses…";
  try {
    const response = await apiFetch("/documents/" + activeDocumentId + "/clauses/find", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({query, include_briefs: includeBriefs}), signal: request.signal,
    });
    const data = await response.json();
    if (request.signal.aborted) return;
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Could not find clauses. Try again.");
    const count = data.clauses.length;
    const kind = data.related ? (count === 1 ? "related passage" : "related passages") : (count === 1 ? "match" : "matches");
    clauseStatus.textContent = count
      ? `${count} ${kind} for “${query}”`
      : "No matches for “" + query + "”. Try another phrase or topic.";
    clauseResults.replaceChildren(...data.clauses.map(clauseResult));
  } catch (error) {
    if (!request.signal.aborted) clauseStatus.textContent = error.message;
  }
});

// Each side keeps its own file, processing state and selected result.
for (const [side, select] of [["A", compareDocumentA], ["B", compareDocumentB]]) {
  const form = document.createElement("form");
  form.className = "lx-version-upload";
  form.setAttribute("aria-label", "Upload Document " + side);
  const heading = document.createElement("h3");
  heading.textContent = "Upload Document " + side;
  const drop = document.createElement("label");
  drop.className = "file-pick";
  const title = document.createElement("strong");
  title.textContent = "Drop a PDF here";
  const hint = document.createElement("span");
  hint.textContent = "or choose a file below";
  drop.append(makeIcon("M12 16V4m-4 4 4-4 4 4M5 14v5a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-5"), title, hint);
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ".pdf,application/pdf";
  input.id = "comparisonFile" + side;
  input.setAttribute("aria-label", "Choose PDF for Document " + side);
  drop.htmlFor = input.id;
  const button = document.createElement("button");
  button.type = "submit";
  button.className = "button button-quiet";
  button.textContent = "Upload Document " + side;
  button.disabled = true;
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  form.append(heading, drop, input, button, status);
  document.querySelector("#comparisonUploads").append(form);
  let pendingId = null;
  let busy = false;
  function chooseFile() {
    pendingId = null;
    const file = input.files[0];
    const valid = file && /\.pdf$/i.test(file.name);
    title.textContent = file?.name || "Drop a PDF here";
    button.disabled = !valid;
    button.textContent = "Upload Document " + side;
    status.textContent = file && !valid ? "Choose a PDF file." : "";
    status.classList.toggle("error", Boolean(file && !valid));
  }
  input.addEventListener("change", chooseFile);
  drop.addEventListener("dragover", event => {
    event.preventDefault();
    if (!busy) drop.classList.add("is-dragging");
  });
  drop.addEventListener("dragleave", () => drop.classList.remove("is-dragging"));
  drop.addEventListener("drop", event => {
    event.preventDefault();
    drop.classList.remove("is-dragging");
    if (busy) return;
    if (event.dataTransfer.files.length !== 1) {
      status.textContent = "Choose one PDF for Document " + side + ".";
      return;
    }
    input.files = event.dataTransfer.files;
    chooseFile();
  });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (busy || !input.files[0] || !/\.pdf$/i.test(input.files[0].name)) return;
    busy = true;
    comparisonUploadsBusy.add(side);
    input.disabled = button.disabled = select.disabled = true;
    updateCompareButton();
    status.classList.remove("error");
    button.textContent = "Processing…";
    try {
      if (!pendingId) {
        status.textContent = "Uploading " + input.files[0].name + "…";
        const data = new FormData();
        data.append("file", input.files[0]);
        const response = await apiFetch("/documents", { method: "POST", body: data });
        const result = await response.json();
        if (response.status === 409 && result.existing_document) {
          pendingId = result.existing_document.document_id;
          status.textContent = "Using the existing copy of this PDF.";
        } else {
          if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Upload failed. Try again.");
          pendingId = result.document_id;
        }
      }
      while (pendingId) {
        const response = await apiFetch("/documents/" + pendingId);
        if (!response.ok) throw new Error("Could not check processing. Try checking again.");
        const doc = await response.json();
        if (doc.status === "Error") {
          pendingId = null;
          throw new Error("Processing failed. Retry this PDF from My Documents or choose another file.");
        }
        if (doc.status === "Ready") {
          // Refresh both menus without allowing concurrent uploads to overwrite the other side.
          while (documentsRefreshInFlight) await new Promise(resolve => setTimeout(resolve, 100));
          await refreshDocuments();
          if (!knownDocuments.some(item => item.document_id === doc.document_id)) knownDocuments.push(doc);
          for (const menu of [compareDocumentA, compareDocumentB]) {
            let option = [...menu.options].find(item => item.value === doc.document_id);
            if (!option) { option = new Option("", doc.document_id); menu.add(option); }
            option.textContent = doc.filename + " (Ready)";
            option.disabled = false;
          }
          select.value = doc.document_id;
          select.dispatchEvent(new Event("change", { bubbles: true }));
          status.textContent = doc.filename + " is ready and selected as Document " + side + ".";
          pendingId = null;
          input.value = "";
          title.textContent = "Drop another PDF here";
          break;
        }
        status.textContent = "Processing " + (doc.filename || input.files[0].name) + "…";
        await new Promise(resolve => setTimeout(resolve, 1500));
      }
    } catch (error) {
      status.textContent = error.message;
      status.classList.add("error");
    } finally {
      busy = false;
      comparisonUploadsBusy.delete(side);
      input.disabled = select.disabled = false;
      button.disabled = !input.files.length;
      button.textContent = pendingId ? "Check processing again" : "Upload Document " + side;
      updateCompareButton();
    }
  });
}

async function gmailRequest(url, options) {
  const response = await apiFetch(url, options);
  let data;
  try {
    data = await response.json();
  } catch {
    data = {};
  }
  if (!response.ok) {
    const fields = Array.isArray(data.errors)
      ? data.errors.map(error => `${error.field}: ${error.message.replace(/^Value error, /, "")}`).join(" ")
      : "";
    const message = fields || data.message || (typeof data.detail === "string" ? data.detail : "Gmail request failed.");
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return data;
}

function emailJson(data) {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) };
}

function setEmailStatus(message, state = "info") {
  emailStatus.textContent = message;
  emailStatus.dataset.state = state;
  emailStatus.setAttribute("aria-busy", String(state === "loading"));
}

function updateEmailSend() {
  emailSend.disabled = !emailConnected || !emailFingerprint || !emailConfirmed.checked ||
    !emailApprovalSnapshot || Boolean(emailDeliveryId) || emailPolling || emailSubmitting;
}

function resetEmailConfirmation() {
  emailConfirmed.checked = false;
  emailApprovalSnapshot = null;
  updateEmailSend();
}

function emailValues() {
  return { recipient: emailRecipient.value, subject: emailSubject.value, body: emailBody.value };
}

function validateEmailRecipient() {
  const value = emailRecipient.value;
  const valid = !value || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
  emailRecipient.setCustomValidity(valid ? "" : "Enter a valid email address.");
  return valid;
}

emailRecipient.addEventListener("input", () => {
  validateEmailRecipient();
  resetEmailConfirmation();
});
emailSubject.addEventListener("input", resetEmailConfirmation);
emailConfirmed.addEventListener("change", () => {
  emailApprovalSnapshot = emailConfirmed.checked ? JSON.stringify(emailValues()) : null;
  updateEmailSend();
});

async function pollEmailDelivery() {
  if (emailPolling) return;
  emailPolling = true;
  emailForm.hidden = true;
  emailApproval.hidden = true;
  setEmailStatus("Checking email delivery…", "loading");
  try {
    for (let attempt = 0; emailDeliveryId && attempt < 60; attempt++) {
      const state = await gmailRequest("/gmail/deliveries/" + emailDeliveryId);
      if (state.status === "AwaitingApproval") {
        setEmailStatus("Google requires approval for this email.");
        document.querySelector("#gmailApprovalMessage").textContent = state.approval.message;
        document.querySelector("#gmailApprovalQuestion").textContent = state.approval.question;
        emailApproval.hidden = false;
        return;
      }
      if (["Sent", "Failed", "Cancelled", "Unknown"].includes(state.status)) {
        emailFingerprint = null;
        emailConfirmed.checked = false;
        emailApprovalSnapshot = null;
        const message = {
          Sent: "Email sent.", Failed: "Email could not be sent. Check your Gmail connection and permissions.",
          Cancelled: "Email cancelled.", Unknown: "Delivery is uncertain. Check Gmail Sent before sending again."
        }[state.status];
        setEmailStatus(state.error ? message + " " + state.error : message,
          state.status === "Sent" ? "success" : state.status === "Cancelled" ? "info" : "error");
        if (state.status !== "Unknown") {
          sessionStorage.removeItem("jurisai.email." + emailDocumentId);
          emailDeliveryId = null;
        }
        return;
      }
      setEmailStatus("Sending email…", "loading");
      await new Promise(resolve => setTimeout(resolve, 1500));
    }
    setEmailStatus("Still processing. Close and reopen to check delivery status.", "info");
  } catch (error) {
    setEmailStatus("Delivery is uncertain. Check Gmail Sent and reopen to check status before sending again.", "error");
  } finally {
    emailPolling = false;
    updateEmailSend();
  }
}

emailSummaryButton.addEventListener("click", async () => {
  if (!activeDocumentId) return;
  const loadVersion = ++emailLoadVersion;
  emailDocumentId = activeDocumentId;
  emailFingerprint = null;
  emailConnected = false;
  emailDeliveryId = sessionStorage.getItem("jurisai.email." + emailDocumentId);
  emailForm.hidden = false;
  emailApproval.hidden = true;
  gmailConnect.hidden = true;
  emailSend.disabled = true;
  emailRecipient.value = "";
  emailRecipient.setCustomValidity("");
  emailSubject.value = "";
  emailBody.value = "";
  resetEmailConfirmation();
  setEmailStatus("Loading Gmail connection and summary…", "loading");
  emailDialog.showModal();
  if (emailDeliveryId) {
    await pollEmailDelivery();
    return;
  }
  try {
    const [connection, preview] = await Promise.all([
      gmailRequest("/gmail/status"), gmailRequest("/gmail/reports/" + emailDocumentId + "/preview")
    ]);
    if (loadVersion !== emailLoadVersion) return;
    emailFingerprint = preview.fingerprint;
    emailSubject.value = preview.subject;
    emailBody.value = preview.body;
    emailConnected = connection.connected;
    gmailConnect.hidden = connection.connected;
    updateEmailSend();
    setEmailStatus(connection.connected ? "Review the recipient, subject and message before approving." : "Connect your Gmail account to send.");
  } catch (error) {
    if (loadVersion === emailLoadVersion) setEmailStatus(error.message, "error");
  }
});

emailForm.addEventListener("submit", async event => {
  event.preventDefault();
  if (!emailFingerprint || !emailConnected || !emailConfirmed.checked || emailDeliveryId || emailPolling) return;
  if (!validateEmailRecipient() || !emailRecipient.reportValidity()) return;
  if (emailApprovalSnapshot !== JSON.stringify(emailValues())) {
    resetEmailConfirmation();
    setEmailStatus("Review and approve the changed email before sending.", "error");
    return;
  }
  emailSend.disabled = true;
  emailSubmitting = true;
  emailDeliveryId = crypto.randomUUID();
  sessionStorage.setItem("jurisai.email." + emailDocumentId, emailDeliveryId);
  setEmailStatus("Submitting approved email…", "loading");
  try {
    await gmailRequest("/api/email/send", emailJson({
      request_id: emailDeliveryId, ...emailValues(), confirmed: true
    }));
    await pollEmailDelivery();
  } catch (error) {
    if (error.status >= 400 && error.status < 500) {
      sessionStorage.removeItem("jurisai.email." + emailDocumentId);
      emailDeliveryId = null;
      resetEmailConfirmation();
      setEmailStatus(error.message, "error");
    } else {
      setEmailStatus("Delivery is uncertain. Reopen to check status before sending again.", "error");
      emailForm.hidden = true;
    }
  } finally {
    emailSubmitting = false;
    updateEmailSend();
  }
});

async function respondToGmail(allow) {
  if (!emailDeliveryId || emailSubmitting || emailPolling) return;
  emailSubmitting = true;
  document.querySelector("#allowGmail").disabled = true;
  document.querySelector("#denyGmail").disabled = true;
  try {
    await gmailRequest("/gmail/deliveries/" + emailDeliveryId + "/approval", emailJson({ allow }));
    await pollEmailDelivery();
  } catch (error) {
    emailApproval.hidden = true;
    setEmailStatus("Approval status is uncertain. Close and reopen to check delivery.", "error");
  } finally {
    emailSubmitting = false;
    document.querySelector("#allowGmail").disabled = false;
    document.querySelector("#denyGmail").disabled = false;
  }
}

document.querySelector("#allowGmail").addEventListener("click", () => respondToGmail(true));
document.querySelector("#denyGmail").addEventListener("click", () => respondToGmail(false));
document.querySelector("#closeEmailReport").addEventListener("click", () => {
  if (!emailPolling && !emailSubmitting) emailDialog.close();
});
emailDialog.addEventListener("cancel", event => {
  if (emailPolling || emailSubmitting) event.preventDefault();
});
emailDialog.addEventListener("close", () => {
  emailLoadVersion++;
  if (emailDeliveryId && !emailPolling && emailApproval.hidden && emailStatus.textContent.includes("uncertain")) {
    if (confirm("Have you checked Gmail Sent? Clear this delivery record in the browser to start a new email?")) {
      sessionStorage.removeItem("jurisai.email." + emailDocumentId);
    }
  }
});

initializePage();
