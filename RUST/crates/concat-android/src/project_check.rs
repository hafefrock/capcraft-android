//! Loads the app's project document with the engine's own loader and reports
//! what it could and could not take. A check before any export is written in
//! Rust: nothing is rendered, and nothing is saved.

use jni::JNIEnv;
use jni::objects::{JClass, JString};
use jni::sys::jstring;
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};

/// The app's document in the shape the engine reads: the one `timeline`'s
/// lanes and clips at the top, and the frame rate under the engine's names.
fn adapt(mut document: Value) -> Value {
    if let Some(object) = document.as_object_mut() {
        if let Some(Value::Object(mut timeline)) = object.remove("timeline") {
            for key in ["tracks", "clips"] {
                if let Some(value) = timeline.remove(key) {
                    object.insert(key.to_owned(), value);
                }
            }
        }
        if let Some(video) = object.get_mut("video").and_then(Value::as_object_mut) {
            for (from, to) in [("fpsNum", "rateNum"), ("fpsDen", "rateDen")] {
                if let Some(value) = video.get(from).cloned() {
                    video.insert(to.to_owned(), value);
                }
            }
        }
    }
    document
}

fn with_clips(document: &Value, clips: Vec<Value>) -> Value {
    let mut copy = document.clone();
    if let Some(object) = copy.as_object_mut() {
        object.insert("clips".to_owned(), Value::Array(clips));
    }
    copy
}

fn count(map: &mut BTreeMap<String, u32>, key: &str) {
    *map.entry(key.to_owned()).or_default() += 1;
}

fn report(text: &str) -> Value {
    let Ok(app) = serde_json::from_str::<Value>(text) else {
        return json!({"ok": false, "error": "project is not JSON"});
    };
    if !app.is_object() {
        return json!({"ok": false, "error": "project is not a JSON object"});
    }
    let document = adapt(app);
    let list = |key: &str| -> Vec<Value> {
        document
            .get(key)
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default()
    };
    let clips = list("clips");

    // One clip at a time, so that a single clip the engine cannot read is
    // named instead of failing the whole project.
    let mut kinds = BTreeMap::new();
    let mut skipped = BTreeMap::new();
    let mut readable = Vec::new();
    let mut unknown_effects = BTreeSet::new();
    let catalogue = concat_effects::Catalogue::builtin();
    for clip in &clips {
        let kind = clip.get("kind").and_then(Value::as_str).unwrap_or("?");
        count(&mut kinds, kind);
        let alone = concat_project::from_document(&with_clips(&document, vec![clip.clone()]));
        if alone.is_some_and(|project| project.active().clips.len() == 1) {
            readable.push(clip.clone());
        } else {
            count(&mut skipped, kind);
        }
        for key in ["videoEffects", "filters"] {
            for entry in clip
                .get(key)
                .and_then(Value::as_array)
                .into_iter()
                .flatten()
            {
                if let Some(id) = entry.get("id").and_then(Value::as_str)
                    && catalogue.get(id).is_none()
                {
                    unknown_effects.insert(id.to_owned());
                }
            }
        }
    }

    let Some(project) = concat_project::from_document(&with_clips(&document, readable)) else {
        return json!({
            "ok": false,
            "error": "the engine could not open the project (no track?)",
            "clips": kinds,
        });
    };
    // Fields the engine keeps but does not understand: they would not show in
    // an export made by it.
    let mut unknown_fields = BTreeMap::new();
    for clip in &project.active().clips {
        for key in clip.extra.keys() {
            count(&mut unknown_fields, key);
        }
    }
    let flat = concat_export::flatten::flatten_timeline(&project, None);
    json!({
        "ok": true,
        "clips": kinds,
        "read": project.active().clips.len(),
        "skipped": skipped,
        "unknown_fields": unknown_fields,
        "unknown_effects": unknown_effects,
        "media": list("media").len(),
        "media_read": project.media.len(),
        "media_clips_to_export": flat.len(),
    })
}

/// JNI method for `ProjectCheck.nativeCheckProject()`.
#[unsafe(no_mangle)]
pub extern "system" fn Java_io_github_artcraftandroid_capcraft_core_ProjectCheck_nativeCheckProject(
    mut env: JNIEnv<'_>,
    _class: JClass<'_>,
    project_json: JString<'_>,
) -> jstring {
    let text: String = match env.get_string(&project_json) {
        Ok(text) => text.into(),
        Err(_) => return std::ptr::null_mut(),
    };
    env.new_string(report(&text).to_string())
        .map(|string| string.into_raw())
        .unwrap_or(std::ptr::null_mut())
}
