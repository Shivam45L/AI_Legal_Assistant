const userIdInput = document.querySelector("#userId");
const uploadForm = document.querySelector("#uploadForm");
const fileInput = document.querySelector("#pdfFile");
const questionForm = document.querySelector("#questionForm");
const questionInput = document.querySelector("#question");
const askButton = document.querySelector("#askButton");
const documentCard = document.querySelector("#documentCard");
const documentName = document.querySelector("#documentName");
const documentStatus = document.querySelector("#documentStatus");
const statusDot = document.querySelector("#statusDot");
const uploadMessage = document.querySelector("#uploadMessage");
const conversation = document.querySelector("#conversation");
const summarizeButton = document.querySelector("#summarizeButton");
const summaryStatus = document.querySelector("#summaryStatus");
const summaryPoints = document.querySelector("#summaryPoints");

let activeDocumentId = null;
let ready = false;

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
}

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
        return;
      }
      if (document.status === "Error") {
        uploadMessage.textContent = "The PDF could not be processed.";
        uploadMessage.classList.add("error");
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
    summaryPoints.replaceChildren();
    summaryStatus.textContent = "Available when document processing finishes.";
    documentName.textContent = file.name;
    documentCard.classList.remove("hidden");
    setStatus(result.status);
    conversation.replaceChildren();
    addMessage(`I’m processing “${file.name}”. You can ask questions when it is ready.`, "assistant");
    await updateStatus();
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
