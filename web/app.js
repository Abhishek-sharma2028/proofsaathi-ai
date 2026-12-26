const $ = (s) => document.querySelector(s),
  main = $("main"),
  modal = $("dialog");
let hi = localStorage.lang === "hi",
  c,
  tab = "Overview",
  stream,
  poll,
  timer,
  route,
  docIndex = 0,
  page = 0;
const t = (en, h) => (hi ? h : en),
  esc = (v) =>
    String(v ?? "").replace(/[&<>"']/g, (s) => "&#" + s.charCodeAt() + ";");
const icon = (s) => '<i data-lucide="' + s + '"></i>',
  btn = (s, a, i = "", cl = "") =>
    '<button class="' +
    cl +
    '" data-do="' +
    a +
    '">' +
    (i ? icon(i) : "") +
    s +
    "</button>";
const logo =
  '<a class="brand" href="#"><img src="/web/mark.svg" alt="">ProofSaathi <b>AI</b></a>';
const translations = {
  Conflict: "अंतर",
  Missing: "गायब",
  Verified: "सत्यापित",
  Review: "जाँचें",
  Processing: "जाँच जारी है",
  "Needs attention": "ध्यान दें",
  "Ready for review": "समीक्षा के लिए तैयार",
  Approved: "स्वीकृत",
  "Remove file": "फ़ाइल हटाएँ",
  "Upload files": "फ़ाइल अपलोड करें",
  "View request": "अनुरोध देखें",
  "Review package": "पैकेज देखें",
  "Approve package": "पैकेज स्वीकृत करें",
  "Download PDF": "पीडीएफ डाउनलोड करें",
  "Activity log": "गतिविधि",
  "Requirements & next steps": "ज़रूरतें और अगले चरण",
  "Agent activity": "एजेंट की गतिविधि",
  "Edit checklist": "सूची बदलें",
  "View all": "सभी देखें",
  "Incorrect file": "गलत फ़ाइल",
  "Correct file": "सही फ़ाइल",
  "Create and analyze": "बनाएँ और जाँचें",
  "Approve & create link": "स्वीकृति दें और लिंक बनाएँ",
  "Example checklist": "उदाहरण सूची",
  "Case title": "केस का नाम",
  Category: "श्रेणी",
  "Shared reference": "संदर्भ",
  "Shared service date": "सेवा की तारीख",
  "Confirm requirements": "सूची की पुष्टि करें",
  "Copy message": "संदेश कॉपी करें",
  "Open portal ↗": "पोर्टल खोलें ↗",
  Revoke: "रद्द करें",
  "Draft reminder": "अनुस्मारक बनाएँ",
  Close: "बंद करें",
  Delete: "हटाएँ",
  Pause: "रोकें",
  Resume: "फिर शुरू करें",
  "Evidence verified": "प्रमाण सत्यापित",
  "Awaiting upload": "अपलोड की प्रतीक्षा",
};
const icons = () => {
  if (hi)
    document.querySelectorAll("button,label,.badge,h3,.button").forEach((el) =>
      el.childNodes.forEach((n) => {
        if (n.nodeType === 3 && Object.hasOwn(translations, n.nodeValue.trim()))
          n.nodeValue = translations[n.nodeValue.trim()];
      }),
    );
  lucide.createIcons();
};
const judge = () =>
  btn(
    t("Try sample case", "उदाहरण देखें") + icon("arrow-right"),
    "sample",
    "",
    "primary big",
  );
const start = () => btn(t("New case", "नया केस"), "new", "plus", "primary");
const badge = (s) =>
  '<span class="badge ' + esc(s.split(" ")[0]) + '">' + esc(s) + "</span>";
const notice = $("#toast");
modal.addEventListener("close", () => document.body.append(notice));
function toast(msg) {
  (modal.open ? modal : document.body).append($("#toast"));
  $("#toast").textContent = msg;
  clearTimeout(timer);
  timer = setTimeout(() => ($("#toast").textContent = ""), 5000);
}
function dialog(title, body) {
  document.body.append($("#toast"));
  modal.innerHTML =
    '<div class="row"><h2>' +
    title +
    "</h2>" +
    btn("Close", "close", "x", "compact") +
    "</div>" +
    body;
  modal.showModal();
  icons();
}
async function api(path, data, extra = {}) {
  const r = await fetch("/api/" + path, {
    method: data === "delete" ? "DELETE" : data ? "POST" : "GET",
    headers: {
      "X-Relay": "1",
      ...extra,
      ...(data instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
    },
    body:
      data && data !== "delete"
        ? data instanceof FormData
          ? data
          : JSON.stringify(data)
        : undefined,
  });
  if (!r.ok)
    throw Error((await r.json().catch(() => ({}))).detail || "Please retry.");
  return r.json();
}
const path = () => "c/" + c.id;
function header() {
  $("header").innerHTML =
    "<nav>" +
    logo +
    (route
      ? ""
      : '<div class="mid">' +
        btn(t("How it works", "यह कैसे काम करता है"), "how") +
        btn(t("Privacy", "गोपनीयता"), "settings") +
        "</div>") +
    '<div class="end">' +
    btn(hi ? "EN" : "हिंदी", "lang", "languages", "quiet") +
    (route === "drop"
      ? ""
      : btn(t("My cases", "मेरे केस"), "cases", "folder-open", "quiet") +
        (route
          ? btn("Settings", "settings", "settings", "icononly") + start()
          : btn(t("Start a case", "नया केस"), "new", "plus", "primary"))) +
    "</div></nav>";
}
function landing() {
  const steps = [
    [
      "files",
      t("Add your documents", "दस्तावेज़ जोड़ें"),
      "Upload forms, receipts and scans with your checklist.",
    ],
    [
      "scan-search",
      t("Check the evidence", "प्रमाण जाँचें"),
      "The agent reads each page and flags gaps or conflicting details.",
    ],
    [
      "send",
      t("Resolve gaps", "कमी दूर करें"),
      "Request replacements with a private link. New files are rechecked automatically.",
    ],
    [
      "package-check",
      t("Review your package", "पैकेज देखें"),
      "Approve an indexed PDF with evidence and an activity log.",
    ],
  ];
  main.innerHTML =
    '<section class="hero"><div><div class="eyebrow"><span class="dot"></span>' +
    t("Autonomous document agent", "स्वचालित दस्तावेज़ एजेंट") +
    "</div><h1>" +
    t(
      "Get stuck paperwork<br><em>moving again.</em>",
      "अटकी हुई कागज़ी<br>कार्रवाई आगे बढ़ाएँ।",
    ) +
    "</h1><p>" +
    t(
      "ProofSaathi AI checks your claim documents, finds what’s missing, and follows up to build a complete, review-ready package.",
      "दस्तावेज़ जाँचें, कमियाँ ढूँढें और समीक्षा के लिए पैकेज तैयार करें।",
    ) +
    '</p><div class="actions">' +
    judge() +
    btn(t("Create a case", "केस बनाएँ"), "new", "plus", "big") +
    btn(
      t("Smart Form Filling", "स्मार्ट फ़ॉर्म भरें"),
      "forms",
      "file-pen-line",
      "formStart",
    ) +
    "</div><small>" +
    icon("lock-keyhole") +
    t("Private by default", "निजी") +
    " <b>·</b> " +
    t("No sign-up needed", "पंजीकरण आवश्यक नहीं") +
    '</small></div><div class="art"><img src="/web/relay.svg" alt="Claim documents being checked and assembled"><div class="tag a">' +
    icon("scan-line") +
    t("Evidence matched", "प्रमाण मिला") +
    '</div><div class="tag b">' +
    icon("circle-alert") +
    t("Missing receipt", "रसीद गायब") +
    '</div><div class="tag d">' +
    icon("check-check") +
    t("Ready for review", "समीक्षा के लिए तैयार") +
    '</div></div></section><section id="how"><div class="kicker">01 — 04</div><h2>' +
    t("How it works", "यह कैसे काम करता है") +
    '</h2><div class="steps">' +
    steps
      .map(
        ([i, title, s], n) =>
          '<article><div class="row"><span class="tile">' +
          icon(i) +
          "</span><b>0" +
          (n + 1) +
          "</b></div><h3>" +
          title +
          "</h3><p>" +
          s +
          "</p></article>",
      )
      .join("") +
    "</div></section><footer>" +
    logo +
    "<span>Document preparation only. You control what gets shared.</span>" +
    btn("Privacy & settings", "settings") +
    "</footer>";
}
function settings() {
  dialog(
    t("Privacy & settings", "गोपनीयता"),
    "<p>This browser holds a private session key for seven days. Clearing cookies removes access. Cases expire after seven days of inactivity. Delete cases before leaving a shared device.</p><h3>Document processing</h3><p>Local OCR and a local machine-learning classifier run on the server. No external AI or email provider is connected. Share approved links yourself. Anyone with a link can upload for that item for 24 hours.</p><p>Use synthetic documents on the public demo. This tool checks paperwork only. It cannot decide eligibility.</p>" +
      btn(hi ? "Use English" : "हिंदी", "lang", "languages") +
      " " +
      btn("Manage cases", "cases", "folder"),
  );
}
function form() {
  dialog(
    t("Create a case", "नया केस"),
    '<form id="new"><label>Case title<input name="title" required maxlength="80" placeholder="e.g. December travel expenses"></label><label>Category<select name="category"><option>Reimbursement</option><option>Employee benefit</option><option>Other paperwork</option></select></label><div class="pair"><label>Shared reference<input name="reference" maxlength="50"></label><label>Shared service date<input name="date" type="date"></label></div><small>Leave blank unless every document must include these fields.</small><label>Approved recipient (optional)<input name="recipient" maxlength="120"></label><div class="actions">' +
      btn("Example checklist", "example", "list-checks") +
      '<label class="button">' +
      icon("upload") +
      'Read checklist<input type="file" id="import" hidden accept=".pdf,.png,.jpg,.jpeg"></label>' +
      scanChecklist() +
      '</div><div class="importInfo"></div><label>Confirm requirements<textarea name="requirements" required rows="5" placeholder="One document title per line"></textarea></label><small>Use titles from your documents. Put the identity record first. Prefix optional items with ?. Review imported text before creating.</small><button class="primary">Create and analyze</button></form>',
  );
}
async function dashboard() {
  const all = await api("cases");
  if (route !== "cases") return;
  main.innerHTML =
    '<section class="workspace"><div class="row"><h2>' +
    t("My cases", "मेरे केस") +
    "</h2>" +
    judge() +
    "</div><p>Private to this browser session · Inactive cases expire after seven days.</p>" +
    (all.length
      ? all
          .map(
            (x) =>
              '<article class="case"><a href="#case/' +
              x.id +
              '"><div class="row"><h3>' +
              esc(x.title) +
              "</h3>" +
              badge(x.status) +
              "</div><p>" +
              esc(x.category) +
              (x.sample ? " · Sample" : "") +
              (x.status === "Form workspace"
                ? " · Open form review</p><p>"
                : " · " +
                  x.rows.filter((r) => r.state !== "Verified").length +
                  " open items · " +
                  x.score +
                  '% complete</p><progress max="100" value="' +
                  x.score +
                  '"></progress><p>') +
              esc(x.last.text) +
              "</p></a>" +
              btn("Delete", "delete:" + x.id, "trash-2", "quiet") +
              "</article>",
          )
          .join("")
      : "<article><h3>No cases yet</h3><p>Try a fictional case or add your own checklist.</p>" +
        start() +
        "</article>") +
    "</section>";
  icons();
}
const busy = () => ["Processing", "Assembling"].includes(c.status);
const tabs = [
  "Overview",
  "Evidence graph",
  "Documents",
  "Activity",
  "Package",
  "Smart Form Filling",
];
const headings = [
  "अवलोकन",
  "प्रमाण",
  "दस्तावेज़",
  "गतिविधि",
  "पैकेज",
  "स्मार्ट फ़ॉर्म भरें",
];
const active = (l) => l && !l.closed && l.expires > Date.now() / 1000;
const share = (i) =>
  location.origin + "/#drop/" + c.id + "/" + i + "/" + c.links[i].secret;
function task(r, i, graph = false) {
  const j = c.docs.findIndex((d) => d.id === r.doc),
    d = c.docs[j],
    ok = r.state === "Verified",
    link = active(c.links[i]);
  const info =
    "<strong>" +
    esc(r.label) +
    "</strong>" +
    (c.optional.includes(i) ? " (optional)" : "");
  const proof = d
    ? btn(esc(d.name) + " · p. 1", "doc:" + j, "file-text", "source")
    : "";
  const action = ok
    ? ""
    : btn(
        link ? "View request" : t("Request file", "फ़ाइल माँगें"),
        "request:" + i,
        link ? "link" : "send",
        "compact",
      ) +
      (c.sample && r.label === "Application form"
        ? btn("Use corrected form", "fix", "file-check", "compact")
        : "");
  if (graph)
    return (
      '<div class="graph"><div>' +
      info +
      "<p>" +
      badge(r.state) +
      "</p></div><span>⟶</span><div>" +
      (proof || "No evidence") +
      (d
        ? d.pages
            .map((pg, n) =>
              btn(
                esc(
                  Object.entries(pg.fields)
                    .map(([k, v]) => k + " · " + v)
                    .join(" / "),
                ) || "Inspect",
                "page:" + j + ":" + n,
                "",
                "fields",
              ),
            )
            .join("")
        : "") +
      "</div><span>⟶</span><div>" +
      esc(r.reason) +
      action +
      "</div></div>"
    );
  return (
    '<div class="task"><div class="row"><div>' +
    info +
    "</div>" +
    badge(r.state) +
    "</div><p>" +
    esc(r.reason) +
    '</p><div class="actions">' +
    proof +
    action +
    "</div></div>"
  );
}
const timeline = (n = 200) =>
  '<div class="timeline">' +
  c.events
    .slice(-n)
    .reverse()
    .map(
      (e) =>
        '<div class="' +
        e.level +
        '"><small>' +
        esc(e.tool) +
        " · " +
        e.at.slice(11) +
        " UTC</small>" +
        esc(e.text) +
        "</div>",
    )
    .join("") +
  "</div>";
const scanChecklist = () =>
  btn(t("Scan checklist", "सूची स्कैन करें"), "scan", "camera");
const drop = (multiple = true) =>
  '<label class="drop">' +
  icon("cloud-upload") +
  t("Drop files here or browse", "फ़ाइल चुनें") +
  '<small>PDF, JPG, PNG · 5 MB each · 12 pages</small><input type="file" id="files" ' +
  (multiple ? "multiple" : "") +
  ' accept=".pdf,.png,.jpeg,.jpg"></label>' +
  btn(t("Scan document", "दस्तावेज़ स्कैन करें"), "scan", "camera", "scanBtn") +
  '<progress id="upload" hidden max="100"></progress>';
function documents() {
  const d = c.docs[docIndex],
    p = d?.pages?.[page];
  return (
    '<div class="cols"><article>' +
    drop() +
    (c.sample ? '<a href="/example/list">Download example checklist</a>' : "") +
    c.docs
      .map((f, i) =>
        btn(
          esc(f.name) +
            " · " +
            (f.size / 1024).toFixed(1) +
            " KB<br>" +
            esc(f.kind || "Queued"),
          "doc:" + i,
          "file",
          docIndex === i ? "sel" : "file",
        ),
      )
      .join("") +
    "</article><article>" +
    (d && !busy() ? btn("Remove file", "remove", "trash-2", "compact") : "") +
    (p
      ? '<div class="row"><h3>' +
        esc(d.kind) +
        "</h3>" +
        badge(
          p.method +
            (p.method === "OCR"
              ? " · " +
                Math.round(100 * p.confidence) +
                "% mean recognition score"
              : ""),
        ) +
        '</div><div class="actions">' +
        d.pages
          .map((_, i) =>
            btn(
              "Page " + (i + 1),
              "page:" + docIndex + ":" + i,
              "",
              page === i ? "primary" : "",
            ),
          )
          .join("") +
        '</div><img class="preview" src="/api/' +
        path() +
        "/file/" +
        d.id +
        page +
        '" alt="Source page"><h3>Extracted fields</h3>' +
        Object.entries(p.fields)
          .map(
            ([k, v]) =>
              "<p>" + esc(k) + " · <strong>" + esc(v) + "</strong></p>",
          )
          .join("") +
        "<details><summary>Page text</summary><pre>" +
        esc(p.text) +
        "</pre></details>"
      : "<p>" +
        (d?.pages
          ? "Could not read file. Upload a clear scan."
          : "Select a processed document to inspect its pages.") +
        "</p>") +
    "</article></div>"
  );
}
function pack() {
  const ready = ["Ready for review", "Approved"].includes(c.status),
    url = "/api/" + path() + "/file/";
  return (
    '<article><div class="row"><h3>Package review</h3>' +
    (ready
      ? c.status === "Approved"
        ? '<a class="button primary" href="' +
          url +
          'download">Download PDF</a>'
        : btn("Approve package", "approve", "check", "primary")
      : badge("Blocked")) +
    "</div><p>Completeness checks paperwork only. Review all pages, warnings and signatures before approval.</p>" +
    c.rows
      .map(
        (r, i) =>
          "<p>" + (i + 1) + ". " + esc(r.label) + " · " + esc(r.state) + "</p>",
      )
      .join("") +
    (ready
      ? '<a target="_blank" href="' +
        url +
        'package">Open PDF preview ↗</a><iframe title="Package preview" src="' +
        url +
        'package"></iframe>'
      : btn("Review requirements", "tab:0")) +
    "</article>"
  );
}
function draw() {
  const count = (s) => c.rows.filter((r) => r.state === s).length;
  main.innerHTML =
    '<section class="workspace"><div class="crumb"><a href="#cases">My cases</a> / ' +
    esc(c.reference || c.category) +
    (c.sample ? " / FICTIONAL SAMPLE" : "") +
    '</div><div class="row"><h2>' +
    esc(c.title) +
    "</h2>" +
    badge(c.status) +
    "</div>" +
    (!c.requirements.length || tab === tabs[5]
      ? ""
      : '<div class="meter"><div class="ring" style="--score:' +
        c.score +
        '%"><b>' +
        c.score +
        "%</b></div><div><h3>" +
        t("Document readiness", "दस्तावेज़ की तैयारी") +
        "</h3><p>" +
        c.rows.filter(
          (r, i) => r.state === "Verified" && !c.optional.includes(i),
        ).length +
        " of " +
        (c.requirements.length - c.optional.length) +
        " required · " +
        count("Conflict") +
        " conflicts · " +
        count("Review") +
        " to check · " +
        c.optional.length +
        " optional · " +
        c.docs.filter(
          (d) =>
            d.pages &&
            (!d.pages.length || d.pages.some((p) => p.text.trim().length < 12)),
        ).length +
        " unreadable</p></div>" +
        (busy()
          ? btn("Pause", "pause", "pause")
          : c.status === "Paused"
            ? btn("Resume", "resume", "play")
            : c.score === 100
              ? btn(
                  c.status === "Approved" ? "View package" : "Review package",
                  "tab:4",
                  "package",
                  "primary",
                )
              : btn("Upload files", "tab:2", "upload", "primary")) +
        "</div>") +
    '<div class="tabs">' +
    tabs
      .map((s, i) =>
        !c.requirements.length && [0, 1, 4].includes(i)
          ? ""
          : btn(t(s, headings[i]), "tab:" + i, "", s === tab ? "selected" : ""),
      )
      .join("") +
    "</div>" +
    (tab === tabs[0]
      ? '<div class="cols"><article><div class="row"><h3>Requirements & next steps</h3>' +
        (!busy()
          ? btn("Edit checklist", "edit", "list-checks", "compact")
          : "") +
        "</div>" +
        (busy()
          ? '<p class="working">Checking documents and updating the plan…</p>'
          : c.rows.map((r, i) => task(r, i)).join("")) +
        '</article><article><div class="row"><h3>Agent activity</h3>' +
        btn("View all", "tab:3", "", "quiet") +
        "</div>" +
        timeline(6) +
        "</article></div>"
      : tab === tabs[1]
        ? "<article><h3>Requirement → source & fields → resolution</h3><p>" +
          ["Verified", "Missing", "Conflict", "Review"].map(badge).join(" ") +
          "</p>" +
          c.rows.map((r, i) => task(r, i, true)).join("") +
          "</article>"
        : tab === tabs[2]
          ? documents()
          : tab === tabs[3]
            ? "<article><h3>Activity log</h3>" + timeline() + "</article>"
            : tab === tabs[5]
              ? smartWorkspace()
              : pack()) +
    "</section>";
  icons();
}
function request(i) {
  const l = c.links[i],
    r = c.rows[i];
  dialog(
    esc(r.label),
    active(l)
      ? "<p>Approved for " +
          esc(l.recipient) +
          " · expires " +
          new Date(l.expires * 1000).toLocaleString() +
          '</p><textarea readonly rows="6">' +
          esc(l.message) +
          '</textarea><div class="actions">' +
          btn("Copy message", "copy", "copy") +
          '<a class="button primary" href="' +
          share(i) +
          '" target="_blank">Open portal ↗</a>' +
          btn("Draft reminder", "followup:" + i, "clock") +
          btn("Revoke", "revoke:" + i) +
          "</div>"
      : "<p>" +
          esc(r.reason) +
          '</p><form id="request" data-i="' +
          i +
          '"><label>Authorized recipient<input required name="recipient" maxlength="120" value="' +
          esc(c.recipient) +
          '"></label><label><input type="checkbox" required> I approve creating a private upload link for this recipient. I will share it myself.</label><small>One item · 24 hours · Anyone with this link can upload. No email will be sent.</small><button class="primary">Approve & create link</button></form>',
  );
}
function portalData() {
  const [, id, i, s] = location.hash.slice(1).split("/");
  if (!/^[\w-]{43}$/.test(id) || !/^\d+$/.test(i) || !/^[\w-]{43}$/.test(s))
    throw Error("Invalid link");
  return ["drop/" + id + "/" + i, { "X-Link": s }];
}
async function portal() {
  const [url, h] = portalData(),
    d = await api(url, null, h);
  if (route !== "drop") return;
  main.innerHTML =
    '<section class="portal"><article><span class="tile">' +
    icon("shield-check") +
    "</span><p>PRIVATE REQUEST " +
    (d.sample ? " · SAMPLE" : "") +
    "</p><h2>" +
    esc(d.item) +
    "</h2><p>" +
    t("Upload a complete, legible copy.", "स्पष्ट और पूरी प्रति अपलोड करें।") +
    "</p><h3>" +
    esc(
      d.closed
        ? "Evidence verified"
        : hi && d.result.startsWith("Replacement insufficient")
          ? "यह फ़ाइल पर्याप्त नहीं है। कृपया सही दस्तावेज़ अपलोड करें।"
          : d.result,
    ) +
    "</h3>" +
    (!d.closed && !d.pending
      ? drop(false) +
        (d.sample && ["Application form", "Payment receipt"].includes(d.item)
          ? '<p>Try synthetic evidence</p><div class="actions">' +
            btn("Incorrect file", "wrong") +
            btn("Correct file", "right", "", "primary") +
            "</div>"
          : "")
      : "") +
    "<p>Expires " +
    new Date(d.expires * 1000).toLocaleString() +
    "</p></article></section>";
  icons();
  if (d.pending) poll = setTimeout(() => portal().catch(error), 900);
}

async function load() {
  $("#scanner")?.close();
  stream?.close();
  clearTimeout(poll);
  modal.close();
  const [r, id] = location.hash.slice(1).split("/");
  route = r;
  document.documentElement.lang = hi ? "hi" : "en";
  header();
  main.innerHTML = '<p class="workspace">Loading…</p>';
  icons();
  if (r === "cases") {
    await dashboard();
    poll = setInterval(() => {
      if (!modal.open) dashboard().catch(error);
    }, 12000);
  } else if (r === "case") {
    tab = tabs[0];
    docIndex = page = 0;
    const loaded = await api("c/" + encodeURIComponent(id));
    if (location.hash.split("/")[1] !== id || route !== "case") return;
    resetSmart();
    if (!loaded.requirements.length || location.hash.endsWith("/form"))
      tab = tabs[5];
    c = loaded;
    draw();
    const current = path();
    stream = new EventSource(
      "/api/" + current + "/events?version=" + c.version,
    );
    stream.onmessage = async (e) => {
      if (route !== "case" || current !== path() || Number(e.data) <= c.version)
        return;
      try {
        const v = await api(current);
        if (route === "case" && current === path() && v.version > c.version) {
          c = v;
          draw();
        }
      } catch (err) {
        error(err);
      }
    };
  } else if (r === "drop") await portal();
  else landing();
  icons();
}
function error(e) {
  toast(e.message);
  if (main.textContent === "Loading…") {
    main.innerHTML =
      '<article class="workspace"><h3>' +
      esc(e.message) +
      "</h3>" +
      btn("Retry", "retry") +
      "</article>";
  }
}
async function act(op, index = 0, extra = {}) {
  const v = await api(path() + "/act", {
    op,
    index,
    version: c.version,
    ...extra,
  });
  c = v;
  draw();
}
async function upload(files, strict = false) {
  const destination = location.hash;
  const [url, h] = route === "drop" ? portalData() : [path() + "/upload", {}];
  for (const file of files) {
    const data = new FormData();
    data.set("file", file);
    if (location.hash !== destination) return;
    await new Promise((resolve, reject) => {
      const x = new XMLHttpRequest();
      x.open("POST", "/api/" + url);
      x.setRequestHeader("X-Relay", "1");
      for (const k in h) x.setRequestHeader(k, h[k]);
      x.upload.onprogress = (e) => {
        const p = $("#upload");
        if (p) {
          p.hidden = false;
          p.value = (e.loaded / e.total) * 100;
        }
      };
      x.timeout = 90000;
      x.ontimeout = () =>
        reject(
          Error("Upload timed out. Check the document list before retrying."),
        );
      x.onload = () => {
        if (x.status !== 200 && !x.responseText.startsWith("{"))
          return reject(Error("Server unavailable. Please retry."));
        if (x.status === 200) resolve();
        else
          reject(
            Error(JSON.parse(x.responseText || "{}").detail || "Upload failed"),
          );
      };
      x.onerror = () => reject(Error("Network unavailable"));
      x.send(data);
    }).catch((err) => {
      if (strict) throw err;
      error(err);
    });
  }
  if (location.hash !== destination) return;
  if (route === "drop") await portal();
  else {
    c = await api(path());
    draw();
  }
}
const exampleItems =
  "Employee identification\nApplication form\nItemized invoice\nPayment receipt".split(
    "\n",
  );
async function importChecklist(form, file) {
  const field = form.querySelector("textarea");
  const fd = new FormData();
  fd.append("file", file);
  toast("Reading…");
  const raw = await api("import", fd);
  if (!form.isConnected) return;
  const list = raw
    .map((v) => v.replace(/^\s*(?:[-*•☐]|\d+[.)]|\[ \])\s*/, "").trim())
    .filter(
      (v) =>
        v &&
        !/^(?:example\s*checklist|document\s*checklist|required\s*documents|checklist):?$/i.test(
          v,
        ) &&
        !/^SAMPLE\s*ONLY\s*\/\s*FICTIONAL|^Training material only\./i.test(v),
    )
    // OCR sometimes merges words. Restore spacing only for known exact titles.
    .map(
      (v) =>
        [...exampleItems, "Travel itinerary", "Bank statement"].find(
          (item) => item.replaceAll(" ", "").toLowerCase() === v.toLowerCase(),
        ) ?? v,
    );
  if (!list.length)
    throw Error("No readable requirements. Try a clearer scan.");
  field.value = list.join("\n");
  field.dispatchEvent(new Event("input", { bubbles: true }));
  const info = form.querySelector(".importInfo");
  info.innerHTML =
    "<strong>" +
    list.length +
    " lines imported</strong> · Review before saving<details><summary>Compare with original text</summary><pre>" +
    esc(raw.join("\n")) +
    "</pre></details>";
  field.scrollIntoView({ block: "nearest" });
  toast("Review every line before creating.");
}
document.addEventListener("change", async (e) => {
  try {
    if (e.target.id === "files") {
      if (modal.contains(e.target)) modal.close();
      await upload([...e.target.files]);
    }
    if (e.target.id === "import" && e.target.files.length) {
      await importChecklist(e.target.form, e.target.files[0]);
    }
  } catch (err) {
    error(err);
  }
});
document.addEventListener("input", (e) => {
  if (e.target.matches("#edit textarea")) $("#impact").replaceChildren();
});
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target,
    o = Object.fromEntries(new FormData(f));
  e.submitter.disabled = true;
  try {
    if (f.id === "new" || f.id === "edit") {
      const lines = o.requirements
        .split("\n")
        .map((x) => x.trim())
        .filter(Boolean);
      o.optional = lines.flatMap((x, i) => (x.startsWith("?") ? [i] : []));
      o.requirements = lines.map((x) => x.replace(/^\?/, "").trim());
      if (f.id === "edit") {
        const version = Number(f.dataset.version);
        if (e.submitter.id === "simulate") {
          f.dataset.draft = f.elements.requirements.value;
          const result = await api(path() + "/checklist?preview=true", {
            ...o,
            version,
          });
          if (
            !f.isConnected ||
            f.dataset.draft !== f.elements.requirements.value
          )
            return;
          const impact = $("#impact");
          impact.innerHTML =
            '<div class="forecast"><small>CHECKLIST PREVIEW · UNSAVED</small><h2>' +
            result.before +
            "% → " +
            result.after +
            "%</h2><p>" +
            result.rows.filter((r) => r.state === "Verified").length +
            " documents can be reused</p></div>" +
            result.rows
              .map(
                (r) =>
                  '<div class="forecastRow"><div><strong>' +
                  esc(r.label) +
                  "</strong>" +
                  (r.added ? " · New" : "") +
                  (r.optional ? " · Optional" : "") +
                  "<small>" +
                  esc(r.state === "Verified" ? r.source : r.reason) +
                  "</small></div>" +
                  badge(r.state) +
                  "</div>",
              )
              .join("") +
            (result.removed.length
              ? "<p>Removed from checklist: " +
                esc(result.removed.join(", ")) +
                "</p>"
              : "") +
            "<p>Saving revokes " +
            result.links +
            ' active links and resets package approval. Your files stay in the case.</p><button class="primary">Confirm checklist</button>';
          impact.scrollIntoView({ block: "start" });
          return;
        }
        if (
          !$("#impact button") ||
          f.dataset.draft !== f.elements.requirements.value
        )
          return;
        c = await api(path() + "/checklist", { ...o, version });
        modal.close();
        draw();
      } else location.hash = "case/" + (await api("cases", o)).id;
    } else {
      const i = Number(f.dataset.i);
      await act("request", i, { recipient: o.recipient, hindi: hi });
      request(i);
    }
  } catch (err) {
    error(err);
  } finally {
    e.submitter.disabled = false;
  }
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  const a = b.dataset.do;
  if (!a) return;
  e.preventDefault();
  const [op, n, m] = a.split(":"),
    i = Number(n);
  b.disabled = true;
  try {
    switch (op) {
      case "scan":
        openScanner(b.form, n === "blank");
        break;
      case "close":
        modal.close();
        break;
      case "how":
        $("#how").scrollIntoView({
          behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "auto"
            : "smooth",
        });
        break;
      case "settings":
        settings();
        break;
      case "lang":
        hi = !hi;
        localStorage.lang = hi ? "hi" : "en";
        await load();
        break;
      case "cases":
        modal.close();
        location.hash = "cases";
        break;
      case "forms":
        location.hash = "case/" + (await api("forms", {})).id + "/form";
        break;
      case "smart":
        await smartAction(n, m);
        break;
      case "new":
        form();
        break;
      case "sample":
        location.hash = "case/" + (await api("sample", {})).id;
        break;
      case "example":
        $("textarea").value = exampleItems.join("\n");
        break;
      case "delete":
        if (
          confirm("Permanently delete this case, its documents and all links?")
        ) {
          await api("c/" + n, "delete");
          await dashboard();
        }
        break;
      case "tab":
        tab = tabs[i];
        if (route === "case")
          history.replaceState(
            null,
            "",
            "#case/" + c.id + (i === 5 ? "/form" : ""),
          );
        draw();
        break;
      case "page":
      case "doc":
        docIndex = i;
        page = Number(m || 0);
        tab = tabs[2];
        draw();
        break;
      case "request":
        request(i);
        break;
      case "copy":
        await navigator.clipboard.writeText($("dialog textarea").value);
        modal.close();
        toast("Copied");
        break;
      case "followup":
        await act(op, i, { hindi: hi });
        request(i);
        break;
      case "edit":
        dialog(
          "Checklist preview",
          '<form id="edit" data-version="' +
            c.version +
            '"><p>Try a revised list without changing the case. Prefix optional items with ?.</p><label class="button">Read checklist<input id="import" type="file" hidden accept=".pdf,.png,.jpg,.jpeg"></label>' +
            scanChecklist() +
            '<div class="importInfo"></div><textarea aria-label="Proposed requirements" name="requirements" required rows="5">' +
            esc(
              c.requirements
                .map((x, j) => (c.optional.includes(j) ? "? " : "") + x)
                .join("\n"),
            ) +
            '</textarea><button class="primary" id="simulate">Preview changes</button><section id="impact" aria-live="polite"></section></form>',
        );
        break;
      case "remove":
        if (
          confirm(
            "Delete this file and its previews? All current links and the previous approval will be revoked. Audit entries will remain.",
          )
        ) {
          c = await api(path() + "/docs/" + c.docs[docIndex].id, "delete");
          docIndex = page = 0;
          draw();
        }
        break;
      case "revoke":
        await act(op, i);
        modal.close();
        break;
      case "approve":
        if (
          !confirm(
            "I have reviewed this document package and approve it for download.",
          )
        )
          break;
      case "pause":
      case "resume":
        await act(op);
        break;
      case "fix":
      case "wrong":
      case "right": {
        const x = await fetch(
          "/example/" +
            (op === "right" && $("h2").textContent === "Application form"
              ? "fix"
              : op),
        );
        await upload([
          new File([await x.blob()], op + ".pdf", { type: "application/pdf" }),
        ]);
        break;
      }
      case "retry":
        await load();
        break;
    }
  } catch (err) {
    error(err);
  } finally {
    b.disabled = false;
  }
});
window.onhashchange = () => {
  scrollTo(0, 0);
  load().catch(error);
};
window.onoffline = () => toast("Offline · reconnect to continue");
window.ononline = () => load().catch(error);
load().catch(error);
