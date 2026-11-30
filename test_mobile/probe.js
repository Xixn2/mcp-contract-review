(async function () {
  async function report(ok, detail) {
    await fetch('/_result', {method:'POST', body:JSON.stringify({ok, detail, userAgent:navigator.userAgent})});
  }
  try {
    const output = document.querySelector('#result');
    if (output) {
      await report(output.textContent.includes('BREAKING /tools/lookup'), output.textContent);
    } else {
      document.querySelector('form').submit();
    }
  } catch (error) { await report(false, String(error)); }
})();
