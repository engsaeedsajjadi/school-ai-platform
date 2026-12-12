//! School AI Platform for Windows, macOS and Linux (ADR-0023).
//!
//! The desktop app is a hardened window around the school's own web app, so every feature
//! the web app has (dashboards, classes, exams, live classes, reports, notifications and the
//! assistant) is there on the desktop without a second copy of the code. What the shell adds:
//! the school address kept across launches, a window that only ever shows that school, other
//! links sent to the system browser, a menu to reload, switch school and clear the cache,
//! signed in-app updates, and a log file without addresses' queries.

pub mod origin;
pub mod settings;

use std::path::PathBuf;
use std::sync::{Arc, RwLock};

use log::{info, warn};
use tauri::menu::{MenuBuilder, MenuItemBuilder, PredefinedMenuItem, SubmenuBuilder};
use tauri::webview::NewWindowResponse;
use tauri::{AppHandle, Manager, Runtime, State, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_opener::OpenerExt;
use url::Url;

use origin::{decide, for_log, normalize_server, Navigation};

const MAIN: &str = "main";
const SETUP_PAGE: &str = "index.html";

/// The school the window may show. Shared with the navigation handlers, which run on the
/// webview's own thread.
#[derive(Clone, Default)]
struct School(Arc<RwLock<Option<Url>>>);

impl School {
    fn get(&self) -> Option<Url> {
        self.0.read().map(|g| g.clone()).unwrap_or(None)
    }
    fn set(&self, url: Option<Url>) {
        if let Ok(mut g) = self.0.write() {
            *g = url;
        }
    }
}

struct ConfigDir(PathBuf);

fn open_outside<R: Runtime>(app: &AppHandle<R>, url: &Url) {
    info!("opening outside the app: {}", for_log(url));
    if let Err(err) = app.opener().open_url(url.as_str(), None::<&str>) {
        warn!("could not open {}: {err}", for_log(url));
    }
}

/// The app's own setup page. Tauri serves bundled pages at http://tauri.localhost on Windows
/// and at tauri://localhost elsewhere.
fn setup_page_url() -> Option<Url> {
    let base = if cfg!(windows) {
        "http://tauri.localhost/"
    } else {
        "tauri://localhost/"
    };
    Url::parse(base).and_then(|b| b.join(SETUP_PAGE)).ok()
}

fn show_setup<R: Runtime>(window: &WebviewWindow<R>) {
    if let Some(url) = setup_page_url() {
        let _ = window.navigate(url);
    }
}

#[derive(serde::Serialize)]
struct AppInfo {
    version: String,
    updates_configured: bool,
}

#[tauri::command]
fn get_server(school: State<'_, School>, dir: State<'_, ConfigDir>) -> Option<String> {
    school
        .get()
        .or_else(|| settings::load(&dir.0).school())
        .map(|u| u.to_string())
}

/// Saves the school address from the setup page and opens it. Returns the normalised
/// address, or a short error code the page turns into a sentence.
#[tauri::command]
fn set_server<R: Runtime>(
    window: WebviewWindow<R>,
    input: String,
    school: State<'_, School>,
    dir: State<'_, ConfigDir>,
) -> Result<String, String> {
    let url = normalize_server(&input).map_err(|e| e.to_string())?;
    settings::save(
        &dir.0,
        &settings::Settings {
            server: Some(url.to_string()),
        },
    )
    .map_err(|e| {
        warn!("could not save settings: {e}");
        "save_failed".to_string()
    })?;
    school.set(Some(url.clone()));
    info!("school set to {}", for_log(&url));
    window
        .navigate(url.clone())
        .map_err(|_| "navigate_failed".to_string())?;
    Ok(url.to_string())
}

#[tauri::command]
fn app_info<R: Runtime>(app: AppHandle<R>) -> AppInfo {
    AppInfo {
        version: app.package_info().version.to_string(),
        updates_configured: updates_configured(&app),
    }
}

/// Updates are on only in builds made with a signing key: tauri.conf.json ships an empty
/// public key and the release job merges in the real one (docs/desktop/README.md).
fn updates_configured<R: Runtime>(app: &AppHandle<R>) -> bool {
    app.config()
        .plugins
        .0
        .get("updater")
        .and_then(|u| u.get("pubkey"))
        .and_then(|k| k.as_str())
        .is_some_and(|k| !k.trim().is_empty())
}

fn check_for_updates<R: Runtime>(app: AppHandle<R>, quiet: bool) {
    if !updates_configured(&app) {
        if !quiet {
            app.dialog()
                .message(
                    "این نسخه بدون به‌روزرسانی خودکار ساخته شده است. نسخه تازه را از مدرسه بگیرید.",
                )
                .title("به‌روزرسانی")
                .kind(MessageDialogKind::Info)
                .show(|_| {});
        }
        return;
    }
    tauri::async_runtime::spawn(async move {
        use tauri_plugin_updater::UpdaterExt;
        let found = match app.updater() {
            Ok(updater) => updater.check().await,
            Err(e) => Err(e),
        };
        match found {
            Ok(Some(update)) => {
                let version = update.version.clone();
                let handle = app.clone();
                app.dialog()
                    .message(format!(
                        "نسخه {version} آماده است. نصب شود؟ برنامه پس از نصب دوباره باز می‌شود."
                    ))
                    .title("به‌روزرسانی")
                    .buttons(MessageDialogButtons::OkCancelCustom(
                        "نصب".into(),
                        "بعداً".into(),
                    ))
                    .show(move |yes| {
                        if !yes {
                            return;
                        }
                        tauri::async_runtime::spawn(async move {
                            info!("installing update {version}");
                            match update.download_and_install(|_, _| {}, || {}).await {
                                Ok(()) => handle.restart(),
                                Err(e) => {
                                    warn!("update failed: {e}");
                                    handle
                                        .dialog()
                                        .message(
                                            "نصب به‌روزرسانی انجام نشد. بعداً دوباره امتحان کنید.",
                                        )
                                        .kind(MessageDialogKind::Error)
                                        .show(|_| {});
                                }
                            }
                        });
                    });
            }
            Ok(None) => {
                if !quiet {
                    app.dialog()
                        .message("از آخرین نسخه استفاده می‌کنید.")
                        .title("به‌روزرسانی")
                        .show(|_| {});
                }
            }
            Err(e) => {
                warn!("update check failed: {e}");
                if !quiet {
                    app.dialog()
                        .message("بررسی به‌روزرسانی ممکن نشد. اتصال اینترنت را بررسی کنید.")
                        .kind(MessageDialogKind::Warning)
                        .show(|_| {});
                }
            }
        }
    });
}

fn build_menu<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<tauri::menu::Menu<R>> {
    let school = SubmenuBuilder::new(app, "مدرسه")
        .item(
            &MenuItemBuilder::with_id("reload", "بارگذاری دوباره")
                .accelerator("CmdOrCtrl+R")
                .build(app)?,
        )
        .item(&MenuItemBuilder::with_id("home", "صفحه اصلی مدرسه").build(app)?)
        .separator()
        .item(&MenuItemBuilder::with_id("switch", "تغییر مدرسه…").build(app)?)
        .item(&MenuItemBuilder::with_id("clear", "پاک کردن حافظه موقت و خروج از حساب…").build(app)?)
        .separator()
        .item(&MenuItemBuilder::with_id("updates", "بررسی به‌روزرسانی").build(app)?)
        .item(&MenuItemBuilder::with_id("about", "درباره برنامه").build(app)?)
        .separator()
        .item(&PredefinedMenuItem::quit(app, Some("خروج"))?)
        .build()?;
    let edit = SubmenuBuilder::new(app, "ویرایش")
        .item(&PredefinedMenuItem::undo(app, Some("واگرد"))?)
        .item(&PredefinedMenuItem::redo(app, Some("از نو"))?)
        .separator()
        .item(&PredefinedMenuItem::cut(app, Some("برش"))?)
        .item(&PredefinedMenuItem::copy(app, Some("رونوشت"))?)
        .item(&PredefinedMenuItem::paste(app, Some("چسباندن"))?)
        .item(&PredefinedMenuItem::select_all(app, Some("انتخاب همه"))?)
        .build()?;
    let view = SubmenuBuilder::new(app, "نما")
        .item(&PredefinedMenuItem::fullscreen(app, Some("تمام‌صفحه"))?)
        .item(&PredefinedMenuItem::minimize(app, Some("کوچک کردن"))?)
        .build()?;
    MenuBuilder::new(app)
        .items(&[&school, &edit, &view])
        .build()
}

/// Signs out and forgets everything the school's pages stored, after asking.
fn confirm_and_clear<R: Runtime>(app: &AppHandle<R>, then_setup: bool) {
    let (text, ok) = if then_setup {
        (
            "برای رفتن به مدرسه دیگر، از حساب فعلی خارج می‌شوید و حافظه موقت پاک می‌شود.",
            "تغییر مدرسه",
        )
    } else {
        (
            "از حساب خارج می‌شوید و همه داده‌های ذخیره‌شده این مدرسه در برنامه پاک می‌شود.",
            "پاک کردن",
        )
    };
    let handle = app.clone();
    app.dialog()
        .message(text)
        .title("تأیید")
        .kind(MessageDialogKind::Warning)
        .buttons(MessageDialogButtons::OkCancelCustom(
            ok.into(),
            "انصراف".into(),
        ))
        .show(move |yes| {
            if !yes {
                return;
            }
            let Some(window) = handle.get_webview_window(MAIN) else {
                return;
            };
            if let Err(e) = window.clear_all_browsing_data() {
                warn!("could not clear browsing data: {e}");
            }
            info!("browsing data cleared");
            if then_setup {
                show_setup(&window);
            } else if let Some(school) = handle.state::<School>().get() {
                let _ = window.navigate(school);
            }
        });
}

fn on_menu<R: Runtime>(app: &AppHandle<R>, id: &str) {
    let Some(window) = app.get_webview_window(MAIN) else {
        return;
    };
    match id {
        "reload" => {
            let _ = window.reload();
        }
        "home" => match app.state::<School>().get() {
            Some(school) => {
                let _ = window.navigate(school);
            }
            None => show_setup(&window),
        },
        "switch" => confirm_and_clear(app, true),
        "clear" => confirm_and_clear(app, false),
        "updates" => check_for_updates(app.clone(), false),
        "about" => {
            let version = app.package_info().version.to_string();
            let school = app
                .state::<School>()
                .get()
                .map(|u| u.origin().ascii_serialization())
                .unwrap_or_else(|| "تنظیم نشده".into());
            app.dialog()
                .message(format!(
                    "School AI Platform\nنسخه {version}\nمدرسه: {school}"
                ))
                .title("درباره برنامه")
                .show(|_| {});
        }
        _ => {}
    }
}

pub fn run() {
    let school = School::default();
    let nav_school = school.clone();
    let popup_school = school.clone();

    tauri::Builder::default()
        // Must come first: a second launch focuses the open window instead of starting again.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(w) = app.get_webview_window(MAIN) {
                let _ = w.unminimize();
                let _ = w.set_focus();
            }
        }))
        .plugin(
            tauri_plugin_log::Builder::new()
                .level(log::LevelFilter::Info)
                .clear_targets()
                .target(tauri_plugin_log::Target::new(
                    tauri_plugin_log::TargetKind::LogDir {
                        file_name: Some("school-desktop".into()),
                    },
                ))
                .max_file_size(1_000_000)
                .rotation_strategy(tauri_plugin_log::RotationStrategy::KeepSome(3))
                .build(),
        )
        .plugin(tauri_plugin_window_state::Builder::new().build())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(school.clone())
        .invoke_handler(tauri::generate_handler![get_server, set_server, app_info])
        .setup(move |app| {
            let dir = app.path().app_config_dir()?;
            let saved = settings::load(&dir).school();
            app.manage(ConfigDir(dir));
            school.set(saved.clone());

            let start = match &saved {
                Some(url) => WebviewUrl::External(url.clone()),
                None => WebviewUrl::App(SETUP_PAGE.into()),
            };
            let handle = app.handle().clone();
            let popup_handle = app.handle().clone();
            WebviewWindowBuilder::new(app, MAIN, start)
                .title("مدرسه هوشمند")
                .inner_size(1280.0, 820.0)
                .min_inner_size(900.0, 600.0)
                .menu(build_menu(app.handle())?)
                .on_navigation(move |url| match decide(url, nav_school.get().as_ref()) {
                    Navigation::Allow => true,
                    Navigation::External => {
                        open_outside(&handle, url);
                        false
                    }
                    Navigation::Block => {
                        warn!("blocked navigation to {}", for_log(url));
                        false
                    }
                })
                // Links with target=_blank and window.open: the school's own pages open in this
                // window, everything else goes to the system browser. No second window, so no
                // window without the rules above.
                .on_new_window(move |url, _features| {
                    match decide(&url, popup_school.get().as_ref()) {
                        Navigation::Allow => {
                            if let Some(w) = popup_handle.get_webview_window(MAIN) {
                                let _ = w.navigate(url);
                            }
                        }
                        Navigation::External => open_outside(&popup_handle, &url),
                        Navigation::Block => warn!("blocked new window for {}", for_log(&url)),
                    }
                    NewWindowResponse::Deny
                })
                .build()?;

            app.on_menu_event(|app, event| on_menu(app, event.id().as_ref()));
            info!(
                "started version {}, school {}",
                app.package_info().version,
                saved
                    .as_ref()
                    .map(for_log)
                    .unwrap_or_else(|| "not set".into())
            );
            check_for_updates(app.handle().clone(), true);
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running the School AI Platform desktop app");
}
