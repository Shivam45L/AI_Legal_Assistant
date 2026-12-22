const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

// Run the actual email handlers with a small DOM and a completely mocked API.
function createEmailUi(overrides = {}) {
  const source = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  const start = source.indexOf("async function gmailRequest(");
  const end = source.lastIndexOf("initializePage();");
  assert.ok(start >= 0 && end > start);
  const elements = new Map(), storage = new Map(), calls = [];
  function element(id) {
    if (!elements.has(id)) elements.set(id, {
      value: "", checked: false, hidden: false, disabled: false, dataset: {}, listeners: {},
      addEventListener(name, fn) { this.listeners[name] = fn; },
      setAttribute() {}, setCustomValidity(message) { this.validity = message; },
      reportValidity() { return !this.validity; }, showModal() {}, close() {},
    });
    return elements.get(id);
  }
  const response = (data, status = 200) => ({ ok: status < 400, status, json: async () => data });
  const context = {
    document: { querySelector: element }, activeDocumentId: "document",
    emailSummaryButton: element("#emailSummaryButton"), emailDialog: element("#emailReportDialog"),
    emailForm: element("#emailReportForm"), emailStatus: element("#emailReportStatus"),
    emailApproval: element("#gmailApproval"), emailSend: element("#sendEmailReport"),
    emailRecipient: element("#emailRecipient"), emailSubject: element("#emailSubject"),
    emailBody: element("#emailBody"), emailConfirmed: element("#emailConfirmed"),
    gmailConnect: element("#connectGmailLink"), emailDocumentId: null, emailFingerprint: null,
    emailDeliveryId: null, emailPolling: false, emailConnected: false, emailSubmitting: false,
    emailLoadVersion: 0, emailApprovalSnapshot: null,
    sessionStorage: {
      getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value),
      removeItem: key => storage.delete(key),
    },
    crypto: { randomUUID: () => "a573680a-6401-41e9-8a2e-8ff4f60f98e9" },
    setTimeout: fn => fn(), Promise, confirm: () => false,
    apiFetch: async (url, options) => {
      calls.push({ url, options });
      for (const [prefix, handler] of Object.entries(overrides)) {
        if (url.startsWith(prefix)) return handler(response, options);
      }
      if (url === "/gmail/status") return response({ connected: true });
      if (url.endsWith("/preview")) return response({ subject: "Contract", body: "Report", fingerprint: "abc" });
      if (url === "/api/email/send") return response({ success: true, status: "Pending" }, 202);
      return response({ status: "Sent" });
    },
  };
  vm.runInNewContext(source.slice(start, end), context);
  async function openAndApprove() {
    await context.emailSummaryButton.listeners.click();
    context.emailRecipient.value = "client@example.com";
    context.emailRecipient.listeners.input();
    context.emailConfirmed.checked = true;
    context.emailConfirmed.listeners.change();
  }
  const submit = () => context.emailForm.listeners.submit({ preventDefault() {} });
  return { context, element, calls, storage, openAndApprove, submit };
}

test("approval is required and changing values invalidates it", async () => {
  const ui = createEmailUi();
  await ui.context.emailSummaryButton.listeners.click();
  assert.equal(ui.context.emailSend.disabled, true);
  await ui.submit();
  ui.context.emailRecipient.value = "invalid";
  ui.context.emailRecipient.listeners.input();
  assert.ok(ui.context.emailRecipient.validity);
  await ui.openAndApprove();
  ui.context.emailSubject.value = "Changed";
  ui.context.emailSubject.listeners.input();
  assert.equal(ui.context.emailConfirmed.checked, false);
  await ui.submit();
  assert.equal(ui.calls.filter(c => c.url === "/api/email/send").length, 0);
});

test("a changed message cannot use an earlier approval", async () => {
  const ui = createEmailUi();
  await ui.openAndApprove();
  ui.context.emailBody.value = "Changed";
  await ui.submit();
  assert.equal(ui.calls.filter(c => c.url === "/api/email/send").length, 0);
  assert.equal(ui.context.emailStatus.dataset.state, "error");
});

test("approved content is submitted once and success is shown", async () => {
  const ui = createEmailUi();
  await ui.openAndApprove();
  await ui.submit();
  await ui.submit();
  const sends = ui.calls.filter(c => c.url === "/api/email/send");
  assert.equal(sends.length, 1);
  const body = JSON.parse(sends[0].options.body);
  assert.equal(body.recipient, "client@example.com");
  assert.equal(body.subject, "Contract");
  assert.equal(body.body, "Report");
  assert.equal(body.confirmed, true);
  assert.equal(ui.context.emailStatus.textContent, "Email sent.");
  assert.equal(ui.context.emailStatus.dataset.state, "success");
});

test("API validation errors are displayed without retrying", async () => {
  const ui = createEmailUi({
    "/api/email/send": response => response({ success: false, errors: [{ field: "recipient", message: "Invalid address" }] }, 422),
  });
  await ui.openAndApprove();
  await ui.submit();
  assert.match(ui.context.emailStatus.textContent, /recipient.*Invalid address/);
  assert.equal(ui.context.emailConfirmed.checked, false);
  assert.equal(ui.calls.filter(c => c.url === "/api/email/send").length, 1);
});

test("uncertain delivery retains its request ID and blocks resubmission", async () => {
  const ui = createEmailUi({ "/gmail/deliveries/": response => response({ status: "Unknown" }) });
  await ui.openAndApprove();
  await ui.submit();
  await ui.submit();
  assert.match(ui.context.emailStatus.textContent, /uncertain/);
  assert.equal(ui.storage.size, 1);
  assert.equal(ui.calls.filter(c => c.url === "/api/email/send").length, 1);
});

test("Google approval requires a separate click", async () => {
  let approved = false;
  const ui = createEmailUi({
    "/gmail/deliveries/": (response, options) => {
      if (options?.method === "POST") { approved = true; return response({}); }
      return response(approved ? { status: "Cancelled" } :
        { status: "AwaitingApproval", approval: { message: "Review", question: "Allow?" } });
    },
  });
  await ui.openAndApprove();
  await ui.submit();
  assert.equal(ui.context.emailApproval.hidden, false);
  assert.equal(approved, false);
  await ui.element("#denyGmail").listeners.click();
  assert.equal(ui.context.emailStatus.textContent, "Email cancelled.");
});
