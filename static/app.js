"use strict";

const rows = document.querySelector("#merge-rows");
const count = document.querySelector("#file-count");
let rowSequence = 0;

function updateRows() {
  const children = Array.from(rows.children);
  children.forEach((row, index) => {
    row.querySelector("label").textContent = `PDF ${index + 1}`;
    row.querySelector(".up").disabled = index === 0;
    row.querySelector(".down").disabled = index === children.length - 1;
  });
  count.value = children.length;
}

function addRow() {
  const row = document.createElement("div");
  row.className = "upload-row";
  const label = document.createElement("label");
  const input = document.createElement("input");
  input.type = "file";
  input.name = "files";
  input.accept = ".pdf,application/pdf";
  input.required = true;
  input.id = `upload-${++rowSequence}`;
  label.htmlFor = input.id;
  row.append(label, input);
  for (const [direction, text] of [["up", "Move up"], ["down", "Move down"]]) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `secondary ${direction}`;
    button.textContent = text;
    button.addEventListener("click", () => {
      if (direction === "up" && row.previousElementSibling) {
        rows.insertBefore(row, row.previousElementSibling);
      } else if (direction === "down" && row.nextElementSibling) {
        rows.insertBefore(row.nextElementSibling, row);
      }
      updateRows();
    });
    row.append(button);
  }
  rows.append(row);
}

document.querySelector("#apply-count").addEventListener("click", () => {
  if (!count.reportValidity()) return;
  const desired = Number(count.value);
  while (rows.children.length < desired) addRow();
  while (rows.children.length > desired) rows.lastElementChild.remove();
  updateRows();
});
addRow();
addRow();
updateRows();

function downloadLink(file, label) {
  const link = document.createElement("a");
  link.href = file.url;
  link.textContent = label || file.name;
  link.download = file.name;
  link.className = "download";
  return link;
}

function showResults(container, data, operation) {
  if (operation === "analyze") {
    for (const [index, result] of data.analyses.entries()) {
      const section = document.createElement("section");
      section.className = "analysis-document";
      const heading = document.createElement("h3");
      heading.id = `analysis-document-${index + 1}`;
      heading.textContent = `${index + 1}. ${result.analysis ? result.analysis.filename : result.filename}`;
      section.setAttribute("aria-labelledby", heading.id);
      section.append(heading);
      if (result.error) {
        const error = document.createElement("p");
        error.className = "error";
        error.textContent = result.error;
        section.append(error);
      } else {
        showAnalysis(section, result.analysis);
      }
      container.append(section);
    }
    return;
  }
  if (operation === "encrypt") {
    const title = document.createElement("h3");
    title.textContent = "Your encrypted PDFs are ready";
    container.append(title);
    container.append(downloadLink(data.archive, "Download all encrypted PDFs as ZIP"));
    for (const file of data.files) {
      const item = document.createElement("div");
      item.className = "result-item";
      item.append(downloadLink(file));
      const detail = document.createElement("small");
      detail.textContent = `${file.page_count} page${file.page_count === 1 ? "" : "s"} • Open with the document Password or the Master Password`;
      item.append(detail);
      container.append(item);
    }
    return;
  }
  if (operation === "compress" || operation === "sign") {
    const title = document.createElement("h3");
    title.textContent = operation === "compress" ? "Your compressed PDFs are ready" : "Your signed PDFs are ready";
    container.append(title);
    container.append(downloadLink(data.archive, `Download all ${operation === "compress" ? "compressed" : "signed"} PDFs as ZIP`));
    for (const file of data.files) {
      const item = document.createElement("div");
      item.className = "result-item";
      item.append(downloadLink(file));
      if (operation === "compress") {
        const detail = document.createElement("dl");
        detail.className = "compression-detail";
        for (const [label, value] of [
          ["Original", `${file.original_size.toLocaleString()} bytes (${(file.original_size / 1048576).toFixed(2)} MiB)`],
          ["Compressed", `${file.compressed_size.toLocaleString()} bytes (${(file.compressed_size / 1048576).toFixed(2)} MiB)`],
          ["Saved", `${file.saved_bytes.toLocaleString()} bytes (${file.saved_percent}% )`],
          ["Pages", file.page_count],
          ["Images recompressed", file.recompressed_images || 0],
        ]) {
          const term = document.createElement("dt"); term.textContent = label;
          const valueNode = document.createElement("dd"); valueNode.textContent = value;
          detail.append(term, valueNode);
        }
        item.append(detail);
      } else {
        const detail = document.createElement("small");
        detail.textContent = `${file.page_count} page${file.page_count === 1 ? "" : "s"}`;
        item.append(detail);
      }
      container.append(item);
    }
    return;
  }
  const title = document.createElement("h3");
  title.textContent = operation === "split" ? "Your split files are ready"
    : operation === "merge" ? "Your merged PDF is ready"
      : "Your converted PDF is ready";
  container.append(title);
  if (operation === "split") {
    container.append(downloadLink(data.archive, "Download all files as ZIP"));
    for (const file of data.files) {
      const item = document.createElement("div");
      item.className = "result-item";
      item.append(downloadLink(file));
      const detail = document.createElement("small");
      detail.textContent = `${file.pages} page${file.pages === 1 ? "" : "s"}`;
      item.append(detail);
      container.append(item);
    }
  } else {
    container.append(downloadLink(data.file));
    if (operation === "merge") {
      const detail = document.createElement("p");
      detail.textContent = `${data.file.pages} pages, in your selected file order.`;
      container.append(detail);
    } else if (operation === "images-to-pdf") {
      const detail = document.createElement("p");
      detail.textContent = `${data.file.pages} images, ordered by filename.`;
      container.append(detail);
    }
  }
}

function showAnalysis(container, analysis) {
  const title = document.createElement("h3");
  title.textContent = "Document summary";
  container.append(title);
  const summary = document.createElement("dl");
  summary.className = "analysis-summary";
  for (const [label, value] of [
    ["Filename", analysis.filename],
    ["File size", `${analysis.size_bytes.toLocaleString()} bytes (${(analysis.size_bytes / 1048576).toFixed(2)} MiB)`],
    ["Encrypted", analysis.encrypted ? "Yes" : "No"],
    ["Page count", analysis.page_count === null ? "Unavailable (encrypted)" : analysis.page_count],
  ]) {
    const term = document.createElement("dt");
    term.textContent = label;
    const detail = document.createElement("dd");
    detail.textContent = value;
    summary.append(term, detail);
  }
  container.append(summary);
  if (analysis.encrypted) {
    const notice = document.createElement("p");
    notice.textContent = "Upload an unencrypted copy to inspect metadata and page dimensions.";
    container.append(notice);
    return;
  }
  const metadataTitle = document.createElement("h3");
  metadataTitle.textContent = "Document metadata";
  container.append(metadataTitle);
  const metadata = document.createElement("dl");
  metadata.className = "analysis-summary";
  const labels = {
    Title: "Title", Author: "Author", Subject: "Subject", Keywords: "Keywords",
    Creator: "Creator application", Producer: "PDF producer",
    CreationDate: "Created", ModDate: "Modified",
  };
  const properties = { ...analysis.document_properties };
  for (const [key, value] of Object.entries(analysis.metadata)) {
    if (!(key in properties)) properties[key] = value;
  }
  for (const [key, value] of Object.entries(properties)) {
    const term = document.createElement("dt");
    term.textContent = labels[key] || key;
    const detail = document.createElement("dd");
    detail.textContent = value || "Not provided";
    metadata.append(term, detail);
  }
  if (!metadata.children.length) {
    const empty = document.createElement("p");
    empty.textContent = "No document metadata available.";
    container.append(empty);
  } else {
    container.append(metadata);
  }
  const wrapper = document.createElement("div");
  wrapper.className = "analysis-table";
  wrapper.tabIndex = 0;
  const table = document.createElement("table");
  const caption = document.createElement("caption");
  caption.textContent = "Page dimensions: MediaBox, adjusted for rotation and UserUnit. 72 points = 1 inch; cropped visible areas may differ.";
  table.append(caption);
  const head = table.createTHead().insertRow();
  for (const text of ["Page", "Width (pt)", "Height (pt)", "Orientation", "Rotation"]) {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = text;
    head.append(cell);
  }
  const body = table.createTBody();
  for (const page of analysis.pages) {
    const row = body.insertRow();
    for (const value of [page.number, page.width_points, page.height_points, page.orientation, `${page.rotation} degrees`]) {
      row.insertCell().textContent = value;
    }
  }
  wrapper.append(table);
  container.append(wrapper);
}

const operationMessages = {
  split: "Uploading and splitting PDF. Please keep this page open...",
  merge: "Uploading and merging PDFs. Please keep this page open...",
  analyze: "Uploading and analyzing PDFs. Please keep this page open...",
  "images-to-pdf": "Uploading images and creating a PDF. Please keep this page open...",
  "document-to-pdf": "Uploading and converting the document. Please keep this page open...",
  compress: "Uploading and compressing PDFs. Please keep this page open...",
  sign: "Uploading PDFs and applying digital signatures. Please keep this page open...",
  encrypt: "Uploading PDFs and applying password protection. Please keep this page open...",
};

for (const operation of Object.keys(operationMessages)) {
  const form = document.querySelector(`#${operation}-form`);
  const results = document.querySelector(`#${operation}-results`);
  const error = form.querySelector(".error");
  const status = form.querySelector(".status");
  const fieldset = form.querySelector("fieldset");
  let cleanupUrl = null;
  let busy = false;

  function setBusy(value, message) {
    busy = value;
    fieldset.disabled = value;
    status.hidden = !value;
    form.querySelector(".status-text").textContent = message || "";
    form.setAttribute("aria-busy", String(value));
    if (!value && operation === "merge") updateRows();
  }

  function showError(failure) {
    error.textContent = failure instanceof TypeError
      ? "Could not reach the server. Check your connection and try again."
      : failure.message;
    error.hidden = false;
  }

  async function cleanupPreviousJob() {
    if (!cleanupUrl) return;
    const response = await fetch(cleanupUrl, { method: "DELETE" });
    if (!response.ok) {
      const data = (response.headers.get("content-type") || "").includes("application/json")
        ? await response.json() : {};
      throw new Error(data.error || `Could not clean up the previous job (${response.status}). Try again.`);
    }
    cleanupUrl = null;
  }

  form.querySelector(".reset").addEventListener("click", async () => {
    if (busy) return;
    error.hidden = true;
    setBusy(true, "Cleaning up the previous job...");
    try {
      await cleanupPreviousJob();
      form.reset();
      if (operation === "merge") {
        rows.replaceChildren();
        addRow();
        addRow();
      }
      results.replaceChildren();
      error.textContent = "";
    } catch (failure) {
      showError(failure);
    } finally {
      setBusy(false);
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy) return;
    const payload = new FormData(form);
    error.hidden = true;
    setBusy(true, operationMessages[operation]);
    try {
      await cleanupPreviousJob();
      results.replaceChildren();
      const response = await fetch(`/api/${operation}`, { method: "POST", body: payload });
      if (!(response.headers.get("content-type") || "").includes("application/json")) {
        throw new Error(`The server returned an unexpected response (${response.status}).`);
      }
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "The operation failed.");
      cleanupUrl = data.cleanup_url;
      showResults(results, data, operation);
    } catch (failure) {
      showError(failure);
    } finally {
      setBusy(false);
    }
  });
}

const tabButtons = document.querySelectorAll('[role="tab"]');
const tabPanels = document.querySelectorAll('[role="tabpanel"]');

function activateTab(button) {
  for (const tab of tabButtons) {
    tab.setAttribute("aria-selected", String(tab === button));
  }
  for (const panel of tabPanels) {
    panel.hidden = panel.id !== button.dataset.tab;
  }
  button.focus();
}

const profileDialog = document.querySelector("#profile-dialog");
const profileForm = document.querySelector("#profile-form");
const profileError = document.querySelector("#profile-error");
const profileStatus = document.querySelector("#profile-status");

async function loadProfile() {
  try {
    const response = await fetch("/api/profile");
    if (!response.ok) return;
    const profile = await response.json();
    for (const field of ["name", "email", "organization", "phone", "address"]) {
      const input = document.querySelector(`#profile-${field}`);
      if (input) input.value = profile[field] || "";
    }
  } catch (_failure) {
    // Profile storage is optional and does not block the PDF tools.
  }
}

document.querySelector("#open-profile").addEventListener("click", () => {
  profileError.hidden = true;
  profileStatus.hidden = true;
  loadProfile().finally(() => profileDialog.showModal());
});
document.querySelector("#close-profile").addEventListener("click", () => profileDialog.close());
document.querySelector("#exit-app").addEventListener("click", async () => {
  if (!window.confirm("Exit NR PDF Workshop? This stops the local server and closes this application.")) return;
  try {
    await fetch("/api/shutdown", { method: "POST" });
  } catch (_failure) {
    // The server may terminate before the browser receives a response.
  }
  document.body.innerHTML = '<main><section class="card"><h1>NR PDF Workshop stopped</h1><p>You can close this browser tab.</p></section></main>';
  window.setTimeout(() => {
    try { window.close(); } catch (_failure) {}
  }, 300);
});
profileDialog.addEventListener("click", (event) => {
  if (event.target === profileDialog) profileDialog.close();
});
profileForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  profileError.hidden = true;
  profileStatus.hidden = true;
  const payload = Object.fromEntries(new FormData(profileForm).entries());
  try {
    const response = await fetch("/api/profile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not save profile.");
    document.querySelector("#profile-master").value = "";
    document.querySelector("#profile-master-confirm").value = "";
    profileStatus.textContent = "User Profile saved permanently on this computer.";
    profileStatus.hidden = false;
  } catch (failure) {
    profileError.textContent = failure.message;
    profileError.hidden = false;
  }
});
loadProfile();

async function loadSigningHistory() {
  try {
    const response = await fetch("/api/signing-history");
    if (!response.ok) return;
    const history = await response.json();
    for (const field of ["reason", "location", "contact"]) {
      const input = document.querySelector(`#sign-${field === "reason" ? "reason" : field}`);
      const datalist = document.querySelector(`#sign-${field}-history`);
      if (!datalist) continue;
      datalist.replaceChildren();
      for (const value of history[field] || []) {
        const option = document.createElement("option");
        option.value = value;
        datalist.append(option);
      }
      if (history[field] && history[field].length) input.value = history[field][0];
    }
  } catch (_failure) {
    // Field history is optional; the signing form remains usable offline.
  }
}
loadSigningHistory();

for (const button of tabButtons) {
  button.addEventListener("click", () => activateTab(button));
  button.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const buttons = Array.from(tabButtons);
    const index = buttons.indexOf(button);
    let next = index;
    if (event.key === "ArrowLeft") next = (index - 1 + buttons.length) % buttons.length;
    if (event.key === "ArrowRight") next = (index + 1) % buttons.length;
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = buttons.length - 1;
    activateTab(buttons[next]);
  });
}
