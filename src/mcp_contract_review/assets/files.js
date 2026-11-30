document.querySelectorAll('input[type=file]').forEach(input => {
  input.addEventListener('change', () => {
    const file = input.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => { document.getElementById(input.dataset.target).value = reader.result; };
    reader.onerror = () => { document.getElementById('status').textContent = 'Could not read the file. Paste the JSON below.'; };
    reader.readAsText(file);
  });
});
