"""The microphone warning script (src/ui/head.py).

Regression: Gradio adds this script *after* the page's ``load`` event, so a bare
``addEventListener('load', ...)`` never fires and the warning never shows. It must run
immediately when the page is already loaded. (Verified in a real browser, see the PR.)
"""

from ui.head import MIC_CHECK_HEAD


def test_runs_immediately_when_the_page_is_already_loaded():
    assert "document.readyState === 'complete'" in MIC_CHECK_HEAD
    assert "addEventListener('load', check)" in MIC_CHECK_HEAD


def test_covers_the_insecure_origin_and_missing_device_cases():
    assert "window.isSecureContext" in MIC_CHECK_HEAD and "navigator.mediaDevices" in MIC_CHECK_HEAD
    assert "audioinput" in MIC_CHECK_HEAD
    assert "http://localhost:7860" in MIC_CHECK_HEAD


def test_toast_has_a_stable_id_and_can_be_dismissed():
    assert "cc-mic-warn" in MIC_CHECK_HEAD and "Dismiss" in MIC_CHECK_HEAD


def test_is_a_single_script_block():
    assert MIC_CHECK_HEAD.count("<script>") == 1 and MIC_CHECK_HEAD.count("</script>") == 1


def test_analyze_tab_defaults_to_the_microphone():
    import inspect

    from ui.tabs import analyze

    src = inspect.getsource(analyze)
    assert 'sources=["microphone", "upload"]' in src  # the first source is the one shown by default
