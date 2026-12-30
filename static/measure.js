(() => {
  const page = document.body.dataset.page;
  if (
    !page ||
    !window.webVitals ||
    navigator.doNotTrack === "1" ||
    navigator.globalPrivacyControl
  )
    return;
  for (const name of ["TTFB", "LCP", "CLS", "INP"])
    webVitals["on" + name](({ value }) =>
      fetch("/pulse", {
        method: "POST",
        credentials: "omit",
        headers: { "Content-Type": "application/json", "X-Tisa-Public": "1" },
        body: JSON.stringify({ page, metric: name, value }),
        keepalive: true,
      }).catch(() => {}),
    );
})();
