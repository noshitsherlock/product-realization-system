"""Frozen test-only instrumentation for the reviewed GUI-filter baseline.

Call only on an owned export of the exact baseline, never a live product tree.
The constructor, filter expressions, widget actions and rendering stay intact.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

BASELINE = "e770419f867ee25b0e2c00a09e2c87a5fbb825d4"
GUI_SHA256 = "0fd212e9f1256c33301fd8b29d19b6e20ea8bd1304b0b15b89b084d4499e3403"
TEST_NAME = "gui::tests::native_filter_baseline_verification"


def instrument_source(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != GUI_SHA256:
        raise ValueError("GUI baseline source does not match the reviewed immutable commit.")
    text = source.decode("utf-8")
    refresh = "    fn refresh(&mut self, ctx: &egui::Context) {\n"
    probe = "struct Probe {\n"
    matching = "        let matching: BTreeSet<u32> = entries.iter().map(|e| e.pid()).collect();\n"
    if any(text.count(needle) != 1 for needle in (refresh, probe, matching)) or not text.endswith("\n}\n"):
        raise ValueError("The reviewed baseline instrumentation seams changed.")
    text = text.replace(refresh, refresh + """        #[cfg(test)]
        if std::env::var_os("SHERLOCK_VERIFICATION_REPORT_DIR").is_some() {
            self.auto_refresh = false;
            self.tx
                .send(Message::Snapshot(tests::filter_baseline_snapshot()))
                .expect("owned baseline fixture channel");
            return;
        }
""")
    text = text.replace(probe, probe + """    baseline_matching: Vec<u32>,
    baseline_runtime_options: std::collections::BTreeMap<String, egui::Rect>,
    baseline_purpose_options: std::collections::BTreeMap<String, egui::Rect>,
    baseline_scope_listener: Option<egui::Rect>,
""")
    text = text.replace(matching, matching + """        #[cfg(test)]
        {
            self.probe.baseline_matching = matching.iter().copied().collect();
        }
""")
    choices = (
        ('ui.selectable_value(&mut self.runtime, Some(r), runtime_label(r));',
         'baseline_runtime_options.insert(runtime_label(r).to_owned(), response.rect);'),
        ('ui.selectable_value(&mut self.purpose, Some(p), p.label());',
         'baseline_purpose_options.insert(p.key().to_owned(), response.rect);'),
        ('ui.selectable_value(&mut self.scope, Scope::Listeners, "Listening");',
         'baseline_scope_listener = Some(response.rect);'),
    )
    for needle, capture in choices:
        if text.count(needle) != 1:
            raise ValueError("The reviewed baseline widget probe seam changed.")
        text = text.replace(needle, 'let response = ' + needle + '\n'
                            '                                #[cfg(test)]\n'
                            '                                { self.probe.' + capture + ' }\n'
                            '                                let _ = response;')
    text = text[:-3] + '\n    include!("gui/gui_filter_baseline.rs");\n}\n'
    return text.encode("utf-8")


def instrument(root: Path) -> dict:
    root = Path(root)
    if root.is_symlink() or (root / ".git").exists() or (root / ".git").is_symlink():
        raise ValueError("Baseline instrumentation requires an owned source export without Git metadata.")
    gui = root / "src/gui.rs"
    if gui.is_symlink() or not gui.is_file():
        raise ValueError("Baseline GUI source must be a regular owned file.")
    original = gui.read_bytes()
    changed = instrument_source(original)
    helper = Path(__file__).with_name("gui_filter_baseline.rs").read_bytes()
    directory = root / "src/gui"
    if directory.is_symlink() or directory.exists():
        raise ValueError("The baseline helper directory must be fresh.")
    directory.mkdir(mode=0o700)
    with (directory / "gui_filter_baseline.rs").open("xb") as stream:
        stream.write(helper)
    gui.write_bytes(changed)
    return {"baseline": BASELINE, "original_gui_sha256": GUI_SHA256,
            "instrumented_gui_sha256": hashlib.sha256(changed).hexdigest(),
            "helper_sha256": hashlib.sha256(helper).hexdigest(), "test_name": TEST_NAME}
