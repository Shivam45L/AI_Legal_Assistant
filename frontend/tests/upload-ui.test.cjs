const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
const start = source.indexOf('uploadForm.addEventListener("submit"');
const end = source.indexOf('questionForm.addEventListener("submit"', start);

test("upload validation message is shown and the upload button becomes usable again", async () => {
  const button = { disabled: false, textContent: "Upload PDF" };
  let submit;
  let displayedError;
  const message = "Encrypted PDFs are not supported. Upload an unlocked PDF.";
  vm.runInNewContext(source.slice(start, end), {
    uploadForm: {
      addEventListener: (_, callback) => { submit = callback; },
      querySelector: () => button,
    },
    fileInput: { files: [{ name: "locked.pdf" }] },
    uploadMessage: { classList: { remove() {} }, textContent: "" },
    sendDocumentUpload: async () => { throw new Error(message); },
    setDocumentActionError: error => { displayedError = error; },
  });
  await submit({ preventDefault() {} });
  assert.equal(displayedError, message);
  assert.equal(button.disabled, false);
  assert.equal(button.textContent, "Upload PDF");
});
