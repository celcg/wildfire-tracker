export function openPrivacyNotice(event) {
  const notice = document.getElementById("privacy");
  if (!notice) {
    return;
  }

  event.preventDefault();
  notice.open = true;
  window.history.replaceState(null, "", "#privacy");
  notice.scrollIntoView?.({ behavior: "smooth", block: "start" });
  notice.querySelector("summary")?.focus({ preventScroll: true });
}

