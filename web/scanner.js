function openScanner(form, blank = false) {
  const dialog = document.createElement("dialog");
  dialog.id = "scanner";
  dialog.setAttribute("aria-labelledby", "scanTitle");
  const title = blank ? t("Scan blank form", "खाली फ़ॉर्म स्कैन करें") : form
    ? t("Scan checklist", "सूची स्कैन करें")
    : t("Scan document", "दस्तावेज़ स्कैन करें");
  const control = (id, glyph, label, cls = "") =>
    '<button type="button" id="' +
    id +
    '" class="' +
    cls +
    '">' +
    icon(glyph) +
    label +
    "</button>";
  dialog.innerHTML =
    '<div class="row"><h2 id="scanTitle">' +
    title +
    "</h2>" +
    control("dismiss", "x", t("Close", "बंद करें"), "compact") +
    "</div>" +
    '<p role="status"></p><div class="viewfinder"><video autoplay muted playsinline></video><canvas hidden></canvas></div>' +
    '<div class="actions" id="live">' +
    control("capture", "camera", t("Capture photo", "फ़ोटो लें"), "primary") +
    '<label class="button">' +
    icon("image") +
    t("Use phone camera or photo", "कैमरा या फ़ोटो चुनें") +
    '<input type="file" accept="image/*" capture="environment"></label></div>' +
    '<div class="actions" id="review" hidden>' +
    control("retake", "refresh-ccw", t("Retake", "फिर से लें")) +
    control("rotate", "rotate-cw", t("Rotate", "घुमाएँ")) +
    control(
      "confirmScan",
      "check",
      blank ? t("Use this photo", "यह फ़ोटो इस्तेमाल करें") : form ? t("Read scan", "सूची पढ़ें") : t("Upload scan", "स्कैन अपलोड करें"),
      "primary",
    ) +
    "</div>";
  document.body.append(dialog);
  const find = (selector) => dialog.querySelector(selector);
  const video = find("video"),
    canvas = find("canvas"),
    shutter = find("#capture"),
    status = find("p"),
    picker = find("input");
  let generation = 0;
  function stop() {
    generation++;
    shutter.disabled = true;
    video.srcObject?.getTracks().forEach((track) => track.stop());
    video.srcObject = null;
  }
  function pause() {
    if (document.hidden && !video.hidden) {
      stop();
      status.textContent = t(
        "Camera paused. Tap to restart.",
        "कैमरा रुका है। फिर शुरू करें।",
      );
      shutter.disabled = false;
      shutter.textContent = t("Restart camera", "कैमरा शुरू करें");
    }
  }
  function close() {
    dialog.close();
  }
  dialog.onclose = () => {
    stop();
    document.removeEventListener("visibilitychange", pause);
    window.removeEventListener("pagehide", close);
    dialog.remove();
  };
  document.addEventListener("visibilitychange", pause);
  window.addEventListener("pagehide", close);
  find("#dismiss").onclick = close;
  function preview(ready) {
    video.hidden = find("#live").hidden = ready;
    canvas.hidden = find("#review").hidden = !ready;
  }
  async function start() {
    stop();
    const current = generation;
    preview(false);
    status.textContent = t(
      "Allow camera access to scan one page.",
      "एक पेज स्कैन करने के लिए कैमरा अनुमति दें।",
    );
    shutter.textContent = t("Capture photo", "फ़ोटो लें");
    try {
      const feed = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1920 },
          height: { ideal: 1440 },
        },
        audio: false,
      });
      if (!dialog.open || current !== generation) {
        feed.getTracks().forEach((track) => track.stop());
        return;
      }
      video.srcObject = feed;
      await video.play();
      if (current !== generation) return;
      status.textContent = t(
        "Fit all four corners in the frame. Hold steady.",
        "चारों कोने फ़्रेम में रखें। कैमरा स्थिर रखें।",
      );
      shutter.disabled = false;
    } catch {
      if (current !== generation) return;
      stop();
      status.textContent = t(
        "Camera unavailable. Allow camera access and retry, or choose a photo.",
        "कैमरा उपलब्ध नहीं है। अनुमति देकर फिर कोशिश करें या फ़ोटो चुनें।",
      );
      shutter.textContent = t("Retry camera", "फिर कोशिश करें");
      shutter.disabled = false;
    }
  }
  function freeze(source, w, h) {
    const scale = Math.min(1, 2000 / Math.max(w, h));
    canvas.width = Math.round(w * scale);
    canvas.height = Math.round(h * scale);
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "white";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(source, 0, 0, canvas.width, canvas.height);
    stop();
    preview(true);
    status.textContent = t(
      "Check that every line is sharp and upright before sending.",
      "भेजने से पहले जाँचें कि हर लाइन साफ़ और सीधी है।",
    );
  }
  shutter.onclick = () => {
    if (!video.videoWidth || video.readyState < 2) return start();
    freeze(video, video.videoWidth, video.videoHeight);
  };
  picker.onclick = () => {
    stop();
    shutter.textContent = t("Restart camera", "कैमरा शुरू करें");
    shutter.disabled = false;
  };
  picker.onchange = async () => {
    const file = picker.files[0];
    if (!file) return;
    picker.value = "";
    stop();
    const current = generation;
    try {
      const image = await createImageBitmap(file);
      try {
        if (dialog.open && current === generation)
          freeze(image, image.width, image.height);
      } finally {
        image.close();
      }
    } catch {
      if (current !== generation) return;
      status.textContent = t(
        "Could not read photo. Choose a JPG or PNG.",
        "फ़ोटो नहीं पढ़ पाए। JPG या PNG चुनें।",
      );
      shutter.disabled = false;
    }
  };
  find("#retake").onclick = start;
  find("#rotate").onclick = () => {
    const copy = document.createElement("canvas");
    copy.width = canvas.width;
    copy.height = canvas.height;
    copy.getContext("2d").drawImage(canvas, 0, 0);
    canvas.width = copy.height;
    canvas.height = copy.width;
    const ctx = canvas.getContext("2d");
    ctx.translate(canvas.width, 0);
    ctx.rotate(Math.PI / 2);
    ctx.drawImage(copy, 0, 0);
  };
  find("#confirmScan").onclick = async () => {
    const current = generation;
    const buttons = find("#review").querySelectorAll("button");
    buttons.forEach((b) => (b.disabled = true));
    try {
      const blob = await new Promise((resolve) =>
        canvas.toBlob(resolve, "image/jpeg", 0.92),
      );
      if (!dialog.open || current !== generation) return;
      if (!blob || blob.size > 5000000)
        throw Error("Could not save scan. Retake the photo.");
      const file = new File([blob], "Scan-" + Date.now() + ".jpg", {
        type: "image/jpeg",
      });
      status.textContent = blank ? t("Reading the form…", "फ़ॉर्म पढ़ रहे हैं…") : t("Uploading photo…", "फ़ोटो अपलोड हो रही है…");
      if (blank) await attachBlank(file, true);
      else if (form) await importChecklist(form, file);
      else {
        await upload([file], true);
        if (modal.open) modal.close();
      }
      if (dialog.open) close();
    } catch (err) {
      if (!dialog.open) return error(err);
      status.textContent = err.message;
      buttons.forEach((b) => (b.disabled = false));
    }
  };
  icons();
  dialog.showModal();
  start();
}
