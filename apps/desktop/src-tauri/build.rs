fn main() {
    // Listing the app's commands makes each one need a permission, so only the windows and
    // origins named in capabilities/ can call them. The school's own pages get none.
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&["get_server", "set_server", "app_info"]),
    ))
    .expect("failed to run tauri-build");
}
