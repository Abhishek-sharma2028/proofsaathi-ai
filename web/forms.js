let smart;
function resetSmart() {
  smart = {
    page: 0,
    zoom: 100,
    compare: false,
    focus: null,
    history: [],
    redo: [],
    loading: false,
  };
}
const tool = (label, action, ico = "", cls = "compact") =>
  btn(label, "smart:" + action, ico, cls);
const formURL = (kind) =>
  "/api/" +
  path() +
  "/form/" +
  kind +
  "?page=" +
  smart.page +
  "&v=" +
  c.version;
const download = (label, kind) =>
  `<a class="button compact" href="${formURL(kind)}" download>${label}</a>`;
const stateColor = (f) =>
  f.value
    ? "good"
    : f.state === "Optional" || f.state === "By hand"
      ? "neutral"
      : f.state === "Review"
        ? "review"
        : "bad";
function matchingSuggestions(form) {
  return form.fields.filter((field) => {
    if (
      field.state !== "Review" ||
      field.ambiguous ||
      !["text", "date", "number", "cells"].includes(field.kind)
    ) return false;
    const values = field.sources.map((source) => source.value.trim());
    return values.length && values[0] && values.every((value) => value === values[0]);
  });
}

function smartWorkspace() {
  const s = c.form;
  if (!s || smart.page >= s.pages) smart.page = 0;
  const steps = [
    t("Upload form", "फ़ॉर्म"),
    t("Add documents", "दस्तावेज़"),
    t("Analysis", "विश्लेषण"),
    t("Review", "समीक्षा"),
    t("Download", "डाउनलोड"),
  ];
  const stage = !s
    ? 0
    : s.queued
      ? 2
      : !c.docs.length && !s.fields.some((f) => f.manual)
        ? 1
        : s.approved
          ? 4
          : 3;
  const rail = `<div class="flow">${steps.map((v, i) => `<span class="${i === stage ? "here" : ""}">${i + 1}　${v}</span>`).join("")}</div>`;
  if (!s)
    return (
      rail +
      `<div class="cols smart"><article><h2>${t("Start with your blank form", "खाली फ़ॉर्म चुनें")}</h2><p>Use an empty PDF, scan or photo. Keep all four edges visible. For this public demo, use fictional data.</p>
 <label class="drop">${icon("file-up")}${t("Drop a blank form or browse", "खाली फ़ॉर्म चुनें")}<small>PDF, PNG, JPG · 5 MB · 12 pages</small><input id="blankForm" type="file" accept=".pdf,.jpg,.jpeg,.png"></label>
 ${btn(t("Scan blank form", "खाली फ़ॉर्म स्कैन करें"), "scan:blank", "camera", "scanBtn")}
 <div role="status" id="formStatus">${smart.loading ? "Reading layout…" : ""}</div>
 <p>${c.docs.length} existing documents · ${c.requirements.length ? c.score + "% checklist complete" : "No checklist needed"}</p>${btn(c.requirements.length ? "Edit checklist" : "Add checklist", "edit", "list-checks", "compact")}</article>
 <article><small>FICTIONAL EXAMPLE</small><h3>Employee reimbursement</h3><p>Start with a blank employee form, add two records and resolve a name mismatch. Keep the signature blank.</p>
 ${tool("Try sample form", "blank", "file-pen-line", "primary")}<p><a href="/samples/blank">Blank PDF</a> · <a href="/samples/staff">Employee card</a> · <a href="/samples/claim">Receipt</a></p></article></div>`
    );
  const status = `<div class="row"><strong>${esc(s.name)}</strong><div class="tools">${download("Original", "original")}${tool("Remove form", "remove", "trash-2")}</div></div>`;
  if (s.queued || s.error || busy())
    return (
      rail +
      `<article>${status}<h3 role="status">${esc(s.error || (c.status === "Paused" ? "Processing paused" : "Checking documents and rendering the form…"))}</h3>${s.error ? tool("Retry", "retry") : c.status === "Paused" ? btn("Resume", "resume") : "<progress></progress>"}${timeline(5)}</article>`
    );
  const all = s.fields.filter((f) => f.kind !== "human"),
    filled = all.filter((f) => f.value).length;
  const fields = s.fields.filter((f) => f.page === smart.page);
  const issues =
    s.fields.filter((f) => f.state === "Conflict").length +
    c.rows.filter((r) => r.state === "Conflict").length;
  const sources = c.docs.filter((d) => d.scope == null);
  const active = sources.filter(
    (d) => d.pages?.length && (!s.selected || s.selected.includes(d.id)),
  );
  const pages = active.reduce((count, d) => count + d.pages.length, 0);
  const ok = !s.pending.length && (!c.requirements.length || c.score === 100);
  const options = `<div class="tools">${tool(t("Add documents", "दस्तावेज़ जोड़ें"), "docs", "upload")}${!sources.length ? tool("Add sample evidence", "evidence", "files", "primary") : ""}${btn(c.requirements.length ? "Edit checklist" : "Add checklist", "edit", "list-checks", "compact")}${tool("Undo", "undo", "undo-2").replace("<button", smart.history.length ? "<button" : "<button disabled")}${smart.redo.length ? tool("Redo", "redo", "redo-2") : ""}</div>`;
  return (
    rail +
    `<article class="smart">${status}<div class="metrics"><div>Document checklist<b>${c.requirements.length ? c.score + "%" : "Optional"}</b></div><div>Filled fields<b>${filled} / ${all.length}</b></div><div>Conflicts<b>${issues}</b></div><div>Review<b>${s.approved ? "Approved" : s.pending.length ? s.pending.length + " open" : "Pending"}</b></div></div>${options}
 <div class="studio"><section><div class="tools">
 ${smart.page > 0 ? tool("Previous", "prev", "chevron-left") : ""}<small>Page ${smart.page + 1} / ${s.pages}</small>${smart.page + 1 < s.pages ? tool("Next", "next", "chevron-right") : ""}
 ${tool("−", "out")}${smart.zoom}%${tool("+", "in")}${tool(smart.compare ? "Filled only" : "Compare", "compare", "columns-2")}</div>
 <div class="viewport"><div class="sheets" style="width:${smart.zoom}%">
 ${smart.compare ? `<div><small>ORIGINAL</small><img src="${formURL("before")}" alt="Original form"></div>` : ""}
 <div><small>FILLED PREVIEW</small><div class="paper"><img src="${formURL("after")}" alt="Filled form">${fields
   .map((f) => {
     let [x, y, w, h] = f.box;
     return `<button title="${esc(f.label)}" aria-label="Inspect ${esc(f.label)}" class="overlay ${stateColor(f)}" style="left:${x * 100}%;top:${y * 100}%;width:${w * 100}%;height:${h * 100}%" data-do="smart:field:${f.id}"></button>`;
   })
   .join("")}</div></div></div></div>
 </section><section><h3>${t("Review fields", "फ़ील्ड जाँचें")}</h3><small>${active.length} selected sources · click a field to edit or inspect evidence</small> ${matchingSuggestions(s).length > 1 ? '<div class="tools">' + tool(t("Review matching suggestions", "मेल खाने वाले सुझाव जाँचें"), "batch", "list-checks", "primary") + "</div>" : ""}
 <div class="fieldList">
 ${s.fields.map((f) => `<button class="fieldItem ${stateColor(f)}" data-do="smart:field:${f.id}"><span>${esc(f.label)}${f.required && !f.label.includes("*") ? " *" : ""}<b>${esc(f.value || f.state)}</b></span><small>${f.value ? f.state : "p. " + (f.page + 1)}</small></button>`).join("")}</div>
 ${c.requirements.length && c.score < 100 ? "<p>Complete the document checklist before approving.</p>" + btn("Review checklist", "tab:0", "list-checks", "compact") : ""}
 <p>Check every page for undetected fields. Complete signatures, declarations and photos by hand.</p>
 ${!s.approved && ok ? tool(t("Approve form", "फ़ॉर्म स्वीकृत करें"), "approve", "check", "primary") : ""}
 </section></div>
 <h3>${s.approved ? "Reviewed files" : "Partial or unreviewed files"}</h3>
 <p>${s.approved ? "Check signatures before use. Nothing is sent automatically." : "Draft only. Missing or unsafe values stay blank. Resolve open items before approval."}</p>
 <div class="tools">${download(s.approved ? "Download filled PDF" : "Download draft PDF", "pdf")}${download("Page PNG", "png")}${download("Page JPEG", "jpeg")}${download("Field report", "report")}${download("Missing report", "missing")}${s.approved && pages > 36 ? "<small>Choose up to 36 pages under Add documents.</small>" : s.approved && active.length ? download("Combined package", "package") : ""}</div>
 <details><summary>Agent activity</summary>${timeline(10)}</details></article>`
  );
}
async function attachBlank(file, strict = false) {
  if (!file || smart.loading) return;
  const url = path(),
    state = smart;
  state.loading = true;
  const data = new FormData();
  data.append("file", file);
  const status = $("#formStatus");
  if (status) status.textContent = "Reading labels and locating fields…";
  try {
    const v = await api(url + "/form?version=" + c.version, data);
    if (
      smart === state &&
      route === "case" &&
      url === path() &&
      v.version >= c.version
    ) {
      c = v;
      draw();
    }
  } catch (err) {
    if (status) status.textContent = err.message;
    if (strict) throw err;
    error(err);
  } finally {
    state.loading = false;
    if ($("#blankForm")) $("#blankForm").value = "";
  }
}
document.addEventListener("change", (e) => {
  if (e.target.id === "blankForm") attachBlank(e.target.files[0]);
});
async function sampleFile(name) {
  const r = await fetch("/samples/" + name);
  if (!r.ok) throw Error("Example unavailable");
  return new File([await r.blob()], name + ".pdf", { type: "application/pdf" });
}
function inspectField(id) {
  const f = c.form.fields.find((f) => f.id === id);
  smart.page = f.page;
  smart.focus = id;
  smart.version = c.version;
  draw();
  const check = ["check", "radio"].includes(f.kind);
  const movable = !f.native && !f.cells.length;
  dialog(
    esc(f.label),
    `<div class="smart"><small>PAGE ${f.page + 1} · ${esc(f.state)} · ${esc(f.kind)} ${esc(f.format)}</small>
 ${
   f.kind === "human"
     ? "<p>Leave this area for authorized completion by hand.</p>"
     : `<p>${f.state === "Conflict" ? "Sources disagree. Check the originals and confirm the correct value." : f.state === "Check layout" ? "Could not place this text safely. Shorten it or adjust a printed field." : f.value ? "Check this value against the source." : "Enter the missing value or add evidence."}</p>
 <label>${t("Field value", "मान")}
 ${check ? `<select id="smartValue"><option value="">Leave blank</option><option value="Yes" ${f.value ? "selected" : ""}>Checked</option></select>` : `<input id="smartValue" maxlength="${Math.min(f.limit || 180, 180)}" value="${esc(f.value || f.withheld || "")}" placeholder="${esc(f.format || f.label)}">`}</label>
 ${f.sources.map((e, i) => `<div class="evidence">${tool(esc(e.value), "choose:" + i, "check")}<a target="_blank" rel="noopener" href="/api/${path()}/file/${e.doc}${e.page}">${esc(e.source)} · p. ${e.page + 1} · ${esc(e.method)} ↗</a></div>`).join("")}
 ${movable ? `<details><summary>Position and alignment</summary><div class="pair">${f.box.map((n, i) => `<label>${["Left", "Top", "Width", "Height"][i]} %<input class="coord" type="number" step="0.1" min="0" max="100" value="${(100 * n).toFixed(4)}"></label>`).join("")}</div><label>Alignment<select id="align">${["left", "center", "right"].map((v) => `<option ${v === f.align ? "selected" : ""}>${v}</option>`).join("")}</select></label></details>` : ""}
 <div class="actions">${tool(t("Confirm value", "पुष्टि करें"), "save", "check", "primary")}${c.form.edits[id] ? tool("Use evidence", "reset") : ""}</div>`
 }</div>`,
  );
}
async function review(body) {
  const url = path();
  const v = await api(url + "/review", { version: c.version, ...body });
  if (route !== "case" || url !== path()) return;
  if (v.version >= c.version) c = v;
  modal.close();
  draw();
}
async function smartAction(op, arg) {
  const s = c.form;
  if (op === "blank") {
    const dest = location.hash,
      file = await sampleFile("blank");
    if (dest === location.hash) return attachBlank(file);
    return;
  }
  if (op === "evidence") {
    const dest = location.hash;
    const files = await Promise.all(["staff", "claim"].map(sampleFile));
    if (dest === location.hash) return upload(files);
    return;
  }
  if (op === "remove") {
    if (
      confirm(
        "Delete this blank form, all field decisions and its output? Supporting files stay in the case.",
      )
    ) {
      const url = path();
      const v = await api(url + "/form?version=" + c.version, "delete");
      if (route === "case" && path() === url) {
        c = v;
        resetSmart();
        draw();
      }
    }
    return;
  }
  if (op === "docs") {
    smart.version = c.version;
    dialog(
      "Supporting documents",
      `<p>Add more evidence or choose which existing files to use. Recipient uploads stay limited to their checklist item.</p>${drop()}${c.docs
        .filter((d) => d.scope == null)
        .map(
          (d) =>
            `<label class="pick"><input type="checkbox" name="source" value="${d.id}" ${!s.selected || s.selected.includes(d.id) ? "checked" : ""}>${esc(d.name)} ${d.pages?.length ? "" : "· unreadable"}</label>`,
        )
        .join(
          "",
        )}<div class="actions">${tool("Use selected", "select", "check", "primary")}</div>`,
    );
    return;
  }
  if (op === "batch") {
    smart.version = c.version;
    const rows = matchingSuggestions(s)
      .map((field) => `<label class="pick"><input type="checkbox" name="batch-field" value="${esc(field.id)}" checked><span>${esc(field.label)} · <strong>${esc(field.sources[0].value)}</strong></span></label>`)
      .join("");
    const confirmAll = t("Confirm all", "सभी की पुष्टि करें");
    const confirmSelected = t("Confirm selected values", "चुने हुए मानों की पुष्टि करें");
    dialog(
      t("Review OCR suggestions", "OCR सुझाव जाँचें"),
      `<p>Compare these values with your photos. Uncheck any value you want to review separately.</p>${rows}<div class="actions">${tool('<span id="batchConfirmLabel">' + confirmAll + '</span>', "batch-save", "check", "primary")}</div>`,
    );
    const label = modal.querySelector("#batchConfirmLabel");
    const button = label.closest("button");
    const boxes = [...modal.querySelectorAll('input[name="batch-field"]')];
    for (const box of boxes) {
      box.addEventListener("change", () => {
        const count = boxes.filter((item) => item.checked).length;
        label.textContent = count === boxes.length ? confirmAll : confirmSelected;
        button.disabled = count === 0;
      });
    }
    return;
  }
  if (op === "field") return inspectField(arg);
  if (
    ["save", "select", "reset", "choose", "batch-save"].includes(op) &&
    smart.version !== c.version
  )
    throw Error("Case updated. Close and reopen to review the latest version.");
  if (op === "batch-save") {
    const checked = new Set(
      [...modal.querySelectorAll('input[name="batch-field"]:checked')].map((input) => input.value),
    );
    const edits = matchingSuggestions(s).filter((field) => checked.has(field.id));
    if (!edits.length) throw Error("Select at least one value to confirm.");
    const before = Object.fromEntries(edits.map((field) => [field.id, s.edits[field.id] || null]));
    const after = Object.fromEntries(
      edits.map((field) => [field.id, { ...s.edits[field.id], value: field.sources[0].value.trim() }]),
    );
    await review({ changes: after });
    smart.history.push({ before, after });
    smart.redo = [];
    return;
  }
  if (op === "select")
    return review({
      selected: [
        ...document.querySelectorAll("dialog input[name=source]:checked"),
      ].map((e) => e.value),
    });
  if (op === "retry") return review({});
  if (op === "approve") return review({ approve: true });
  if (op === "choose") {
    $("#smartValue").value = s.fields.find((f) => f.id === smart.focus).sources[
      arg
    ].value;
    return;
  }
  if (op === "save" || op === "reset") {
    const id = smart.focus;
    const coords = [...document.querySelectorAll(".coord")].map(
      (e) => Number(e.value) / 100,
    );
    const next =
      op === "reset"
        ? null
        : {
            value: $("#smartValue").value.trim(),
            box: coords.length ? coords : null,
            align: $("#align")?.value || "left",
          };
    const change = { before: { [id]: s.edits[id] || null }, after: { [id]: next } };
    await review({ changes: change.after });
    smart.history.push(change);
    smart.redo = [];
    return;
  }
  if (op === "undo" || op === "redo") {
    const from = op === "undo" ? smart.history : smart.redo;
    const change = from.at(-1);
    if (!change) return;
    await review({
      changes: op === "undo" ? change.before : change.after,
    });
    (op === "undo" ? smart.redo : smart.history).push(from.pop());
    return;
  }
  if (op === "prev") smart.page--;
  if (op === "next") smart.page++;
  if (op === "compare") smart.compare = !smart.compare;
  if (op === "in") smart.zoom = Math.min(300, smart.zoom + 25);
  if (op === "out") smart.zoom = Math.max(75, smart.zoom - 25);
  draw();
}
