(function () {
  function report(ok, detail) {
    const data = JSON.stringify({ ok, detail, userAgent: navigator.userAgent });
    location.replace("/_result?data=" + encodeURIComponent(data));
  }

  try {
    const output = document.querySelector("#result");
    if (output) {
      report(output.textContent.includes("BREAKING /tools/lookup"), output.textContent);
    } else {
      document.querySelector("button").click();
    }
  } catch (error) {
    report(false, String(error));
  }
})();
