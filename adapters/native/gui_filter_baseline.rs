// Included only inside the archived baseline's existing #[cfg(test)] tests.
// It drives the original App::new and production UI; no filter assignment.

pub(super) fn filter_baseline_snapshot() -> Snapshot {
        let template = fixture().0.snapshot.unwrap().processes[0].clone();
        let processes = (991201..=991204)
            .map(|pid| {
                let mut e = template.clone();
                e.identity.pid = pid;
                e.cwd = Some(format!("/workspace/project-{pid}"));
                if pid == 991202 {
                    e.name = "python".into();
                    e.identity.command[0] = "python".into();
                    e.identity.executable = Some("/test/python".into());
                }
                if pid != 991203 {
                    e.identity.command.push("--watch".into());
                }
                if pid == 991204 {
                    e.listeners.clear();
                } else {
                    let port = 5173 + (pid - 991201) as u16;
                    e.listeners[0].port = port;
                    e.listeners[0].address = format!("127.0.0.1:{port}");
                }
                e
            })
            .collect();
        Snapshot {
            processes,
            warnings: vec![],
            scanned_at: 200,
        }
    }

fn baseline_controls(app: &App) -> serde_json::Value {
    serde_json::json!({
        "scope": match app.scope { Scope::Development => "development", Scope::Listeners => "listeners", Scope::All => "all" },
        "runtime": app.runtime, "purpose": app.purpose,
        "display": if app.grouped { "projects" } else { "processes" }
    })
}

fn baseline_paint(output: &egui::FullOutput) -> Vec<serde_json::Value> {
    fn visit(shape: &egui::Shape, clip: egui::Rect, found: &mut Vec<serde_json::Value>) {
        match shape {
            egui::Shape::Text(text) => {
                let rect = egui::Rect::from_min_size(text.pos, text.galley.size());
                found.push(serde_json::json!({"text": text.galley.job.text,
                    "rect": [rect.min.x,rect.min.y,rect.max.x,rect.max.y],
                    "clip": [clip.min.x,clip.min.y,clip.max.x,clip.max.y]}));
            }
            egui::Shape::Vec(shapes) => for child in shapes { visit(child, clip, found); },
            _ => {}
        }
    }
    let mut found = vec![];
    for clipped in &output.shapes { visit(&clipped.shape, clipped.clip_rect, &mut found); }
    assert!(found.len() < 2000, "bounded baseline paint capture");
    found
}

fn baseline_text_rect(output: &egui::FullOutput, needle: &str) -> egui::Rect {
    fn visit(shape: &egui::Shape, needle: &str, found: &mut Vec<egui::Rect>) {
        match shape {
            egui::Shape::Text(text) if text.galley.job.text == needle =>
                found.push(egui::Rect::from_min_size(text.pos, text.galley.size())),
            egui::Shape::Vec(shapes) => for child in shapes { visit(child, needle, found); },
            _ => {}
        }
    }
    let mut found = vec![];
    for clipped in &output.shapes { visit(&clipped.shape, needle, &mut found); }
    assert_eq!(found.len(), 1, "unique actual painted control: {needle}");
    found[0]
}

fn baseline_observe(app: &App, output: &egui::FullOutput) -> serde_json::Value {
    serde_json::json!({"controls":baseline_controls(app),
        "visible_ids":app.probe.baseline_matching,
        "shape_count":output.shapes.len(), "paint":baseline_paint(output)})
}

fn baseline_pointer(app: &mut App, ctx: &egui::Context, rect: egui::Rect, size: [f32;2]) -> egui::FullOutput {
    let viewport = egui::Rect::from_min_size(egui::Pos2::ZERO, egui::vec2(size[0],size[1]));
    assert!(rect.is_positive() && viewport.contains(rect.center()), "actual widget inside viewport");
    let _ = click_at_size(app,ctx,rect,size);
    frame_at_size(app,ctx,vec![],size)
}

fn baseline_choose(app: &mut App, ctx: &egui::Context, mut output: egui::FullOutput,
                   size: [f32;2], control: &str, phase: &str) -> (egui::FullOutput,serde_json::Value) {
    let before = baseline_controls(app);
    let before_ids = app.probe.baseline_matching.clone();
    let mut opening = None;
    let target;
    match control {
        "scope" if size[0] >= 1060.0 => { target = app.probe.views[&1]; }
        "scope" => {
            let rect = baseline_text_rect(&output,"Development");
            let _ = baseline_pointer(app,ctx,rect,size); opening = Some(rect);
            target = app.probe.baseline_scope_listener.expect("actual Listening option rendered");
        }
        "runtime" => {
            let rect = app.probe.runtime.expect("runtime widget rendered");
            let _ = baseline_pointer(app,ctx,rect,size); opening = Some(rect);
            target = *app.probe.baseline_runtime_options.get("Node.js").expect("actual Node.js option rendered");
        }
        "purpose" => {
            let rect = baseline_text_rect(&output,"Purpose: All");
            let _ = baseline_pointer(app,ctx,rect,size); opening = Some(rect);
            target = *app.probe.baseline_purpose_options.get("watcher").expect("actual Watcher option rendered");
        }
        _ => panic!("unsupported fixed baseline control"),
    }
    output = baseline_pointer(app,ctx,target,size);
    let after = baseline_controls(app);
    assert_ne!(before,after,"a real {control} choice must change the observed filter");
    let point = target.center();
    let action = serde_json::json!({"control":control,"input":"pointer","phase":phase,
        "before":before,"after":after,"before_visible_ids":before_ids,
        "visible_ids":app.probe.baseline_matching,
        "popup_point":opening.map(|r|vec![r.center().x,r.center().y]),
        "choice_point":[point.x,point.y],"filter_changed":true,
        "events":["PointerMoved","PointerButton Primary pressed","PointerButton Primary released"],
        "observation":baseline_observe(app,&output)});
    (output,action)
}

fn baseline_fresh(size: [f32;2]) -> (App,egui::Context,egui::FullOutput) {
    let ctx = egui::Context::default();
    let mut app = App::new(&ctx);
    assert!(!app.auto_refresh,"reviewed scan seam prevents live OS inventory");
    let output = frame_at_size(&mut app,&ctx,vec![],size);
    assert!(app.scope == Scope::Development && app.runtime.is_none() && app.purpose.is_none());
    assert!(app.grouped && app.pending.is_none() && app.bulk_pending.is_none());
    assert_eq!(app.probe.baseline_matching,vec![991201,991202,991203,991204]);
    assert!(app.stopping_pid.is_none() && !app.busy);
    (app,ctx,output)
}

#[test]
#[ignore = "root-reviewed baseline controls and paint evidence; isolated report directory required"]
fn native_filter_baseline_verification() {
    use std::io::Write as _;
    let directory = std::path::PathBuf::from(std::env::var_os("SHERLOCK_VERIFICATION_REPORT_DIR").expect("owned verification report directory"));
    assert!(directory.is_absolute() && directory.is_dir() && !directory.is_symlink());
    let report_path = directory.join("baseline-filter-verification.json");
    assert!(!report_path.exists(),"never overwrite baseline evidence");
    let snapshot = filter_baseline_snapshot();
    let inv = Inventory::build(&snapshot);
    let c = |pid| inv.classification(pid).expect("owned fixture classification");
    assert!(c(991201).runtime == Runtime::Node && c(991201).purposes.contains(&Purpose::Watcher));
    assert!(c(991202).runtime == Runtime::Python && c(991202).purposes.contains(&Purpose::Watcher));
    assert!(c(991203).runtime == Runtime::Node && !c(991203).purposes.contains(&Purpose::Watcher));
    assert!(c(991204).runtime == Runtime::Node && c(991204).purposes.contains(&Purpose::Watcher));
    let entries: Vec<_> = snapshot.processes.iter().map(|e| {
        let c = inv.classification(e.pid()).expect("owned fixture classification");
        serde_json::json!({"pid":e.pid(),"runtime":c.runtime,"purposes":c.purposes,"listening":!e.listeners.is_empty()})
    }).collect();
    let mut cases = vec![];
    for size in [[1440.0,960.0],[900.0,760.0]] {
        let (mut app,ctx,mut output) = baseline_fresh(size);
        let initial = baseline_observe(&app,&output);
        let mut actions = vec![];
        for control in ["scope","runtime","purpose"] {
            let (next,action) = baseline_choose(&mut app,&ctx,output,size,control,"before_relaunch");
            output = next; actions.push(action);
        }
        assert!(app.scope == Scope::Listeners && app.runtime == Some(Runtime::Node) && app.purpose == Some(Purpose::Watcher));
        assert_eq!(app.probe.baseline_matching,vec![991201]);
        let desired = baseline_observe(&app,&output);
        drop(app); drop(ctx);
        let (mut app,ctx,mut output) = baseline_fresh(size);
        let first = baseline_observe(&app,&output);
        for control in ["scope","runtime","purpose"] {
            let (next,action) = baseline_choose(&mut app,&ctx,output,size,control,"after_relaunch");
            output = next; actions.push(action);
        }
        assert_eq!(baseline_controls(&app),desired["controls"]);
        assert_eq!(app.probe.baseline_matching,vec![991201]);
        let count = actions.iter().filter(|a| a["phase"] == "after_relaunch" && a["before"] != a["after"]).count();
        assert_eq!(count,3,"actual baseline control transitions after reconstructing the original app");
        cases.push(serde_json::json!({"id":"baseline-restore","viewport":[size[0] as u32,size[1] as u32],
            "status":"passed","actions":actions,"controls":baseline_controls(&app),
            "visible_ids":app.probe.baseline_matching,"storage":{"baseline_has_no_filter_persistence":true},
            "manual_filter_changes":count,"initial":initial,"desired_before_relaunch":desired,
            "first_inventory_after_relaunch":first,"final":baseline_observe(&app,&output),
            "observations":["Original baseline App::new and production widgets executed with a controlled Snapshot at the scan boundary.",
                "App and egui Context were dropped and reconstructed in-process; this is not an OS-window or fresh-process claim.",
                "Initial first-inventory filters returned all four distinguishing entries; three actual widget filter choices restored the single target."]}));
    }
    let report = serde_json::json!({"schema_version":1,"kind":"baseline","harness":"egui-production-controls-v1",
        "evidence_kind":"headless-egui-controls-and-paint-not-physical-desktop",
        "baseline":"e770419f867ee25b0e2c00a09e2c87a5fbb825d4","cases":cases,
        "inventory":{"entries":entries,"pids":[991201,991202,991203,991204],"expected_matching_ids":[991201],
            "desired_filters":{"scope":"listeners","runtime":"node","purpose":"watcher"},
            "exclusions":[{"pid":991202,"dimension":"runtime"},{"pid":991203,"dimension":"purpose"},{"pid":991204,"dimension":"scope"}]}});
    let bytes = serde_json::to_vec_pretty(&report).expect("bounded baseline report");
    assert!(bytes.len() < 4*1024*1024,"bounded baseline report bytes");
    let mut file = std::fs::OpenOptions::new().write(true).create_new(true).open(&report_path).expect("fresh baseline evidence");
    file.write_all(&bytes).expect("write actual baseline report");
}
