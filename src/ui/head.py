"""Static ``<head>`` additions: warns when Chrome cannot give the page a microphone."""

MIC_CHECK_HEAD = """
<script>
(function () {
  function check() {
  function toast(html) {
    var d = document.createElement('div');
    d.id = 'cc-mic-warn';
    d.style.cssText = 'position:fixed;right:18px;bottom:18px;max-width:380px;z-index:99999;padding:12px 14px 12px 14px;border-radius:12px;'
      + 'background:#fffbeb;color:#78350f;border:1px solid #f59e0b;box-shadow:0 8px 24px rgba(0,0,0,.2);font:13px/1.45 system-ui,sans-serif';
    d.innerHTML = html + '<div style="margin-top:8px;text-align:right"><a href="#" style="color:#b45309;font-weight:700" id="ccMicX">Dismiss</a></div>';
    document.body.appendChild(d);
    document.getElementById('ccMicX').onclick = function (e) { e.preventDefault(); d.remove(); };
  }
  if (!window.isSecureContext || !navigator.mediaDevices) {
    toast('<b>🎤 Microphone is blocked by Chrome.</b><br>Chrome only allows the microphone on <b>https://</b> or <b>http://localhost</b>. '
      + 'You opened this page from <code>' + location.host + '</code>. Open <b>http://localhost:7860</b> instead (not an IP address). Uploading a file still works.');
    return;
  }
  navigator.mediaDevices.enumerateDevices().then(function (devs) {
    if (!devs.some(function (d) { return d.kind === 'audioinput'; })) {
      toast('<b>🎤 Chrome sees no microphone.</b><br>On a Mac: System Settings → Privacy &amp; Security → Microphone → turn on <b>Google Chrome</b>, '
        + 'then reload. Also check that an input device is selected in Sound settings. Uploading a file still works.');
    }
  }).catch(function () {});
  }
  // Gradio may add this script after the page's load event, so run now if the page is already loaded.
  if (document.readyState === 'complete') { check(); } else { window.addEventListener('load', check); }
})();
</script>
"""
