//! The settings window (ui/) and the commands it uses. The overlay can't call them, Tauri refuses its address.

use std::{ffi::OsStr, process::Command, sync::atomic::Ordering::Relaxed, thread};

use serde::Serialize;
#[cfg(target_os = "macos")]
use tauri::window::{Effect, EffectsBuilder};
use tauri::{AppHandle, Manager, WebviewUrl, WebviewWindowBuilder};

use crate::{backend, change_settings, data_dir, overlay, selected_screen, settings::Settings, Hud, StatusKind};

const LABEL: &str = "settings";
pub const VERSION: &str = include_str!("../../VERSION");
const LINKS: [&str; 2] =
    ["https://github.com/Sunkarr/NFL-Fantasy-Live-Game-HUD", "https://buymeacoffee.com/jonasbratschi"];

#[derive(Clone, Copy)]
pub enum Section {
    Credits,
    /// The credits, and looks for an update
    Updates,
}

pub fn open(app: &AppHandle, section: Option<Section>) {
    let app = app.clone();
    // Not in the event handler: creating a window there can deadlock on Windows
    thread::spawn(move || {
        let hash = match section {
            None => "",
            Some(Section::Credits) => "credits",
            Some(Section::Updates) => "updates",
        };
        let result = match app.get_webview_window(LABEL) {
            Some(window) => window
                .show()
                .and_then(|()| window.unminimize())
                .and_then(|()| window.set_focus())
                .and_then(|()| window.eval(format!("window.show?.('{hash}')"))),
            None => create(&app, hash),
        };
        if let Err(error) = result {
            eprintln!("Settings window: {error}");
        }
    });
}

fn create(app: &AppHandle, hash: &str) -> tauri::Result<()> {
    let page = WebviewUrl::App(format!("index.html#{hash}").into());
    let builder = WebviewWindowBuilder::new(app, LABEL, page)
        .title("NFL Fantasy HUD")
        .resizable(false)
        .maximizable(false)
        .center();
    // The page draws title and toolbar as one, on the material of native windows
    #[cfg(target_os = "macos")]
    let builder = builder
        .inner_size(520.0, 500.0)
        .title_bar_style(tauri::TitleBarStyle::Overlay)
        .hidden_title(true)
        .minimizable(false)
        .transparent(true)
        .effects(EffectsBuilder::new().effect(Effect::WindowBackground).build());
    #[cfg(not(target_os = "macos"))]
    let builder = builder.inner_size(520.0, 473.0);
    builder.build()?.set_focus()
}

/// Tells an open window to ask for the state again
pub fn refresh(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(LABEL) {
        let _ = window.eval("window.refresh?.()");
    }
}

#[derive(Serialize)]
pub struct ScreenState {
    name: String,
    label: String,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct State {
    settings: Settings,
    week: Option<u8>,
    screens: Vec<ScreenState>,
    /// Can differ from the one in the settings, if that isn't connected
    screen: Option<String>,
    /// Whether that screen has a notch
    has_notch: bool,
    hidden: bool,
    status: StatusKind,
    status_text: String,
    version: &'static str,
    version_text: String,
    platform: &'static str,
    overlay_url: String,
}

/// With the build number, and the commit if it isn't a release
fn full_version() -> String {
    // Set by build_mac_app.sh and build_windows_app.sh
    let build = option_env!("HUD_BUILD_NUMBER").map(|build| format!(" ({build})")).unwrap_or_default();
    let commit = option_env!("HUD_DEV_COMMIT").filter(|commit| !commit.is_empty());
    let commit = commit.map(|commit| format!(" dev {commit}")).unwrap_or_default();
    format!("{}{build}{commit}", VERSION.trim())
}

#[tauri::command(async)]
pub fn get_state(app: AppHandle) -> State {
    let hud = app.state::<Hud>();
    let screens = overlay::screens(&app);
    let selected = selected_screen(&app);
    let has_notch = selected.as_ref().is_some_and(|screen| screen.notch > 0.0);
    let screen = selected.map(|screen| screen.name);
    let week = *hud.week.lock().unwrap();
    let status = hud.status.lock().unwrap();
    State {
        settings: hud.settings(),
        week,
        screens: screens.iter().map(|s| ScreenState { name: s.name.clone(), label: s.label() }).collect(),
        screen,
        has_notch,
        hidden: hud.hidden.load(Relaxed),
        status: status.kind,
        status_text: status.text.clone(),
        version: VERSION.trim(),
        version_text: format!("Version {}", full_version()),
        platform: std::env::consts::OS,
        overlay_url: backend::url("/overlay"),
    }
}

#[tauri::command(async)]
pub fn update_settings(app: AppHandle, settings: Settings, week: Option<u8>) {
    *app.state::<Hud>().week.lock().unwrap() = week.filter(|week| (1..=18).contains(week));
    change_settings(&app, |current| *current = settings);
}

/// The overlay plays it, because it is already allowed to play sounds
#[tauri::command(async)]
pub fn preview_sound(app: AppHandle, name: String) -> Result<(), String> {
    if !name.chars().all(|c| c.is_ascii_lowercase() || c == '_') {
        return Err("unknown sound".into());
    }
    let window = app.state::<Hud>().window().ok_or("the HUD isn't running")?;
    window
        .eval(format!(
            "window.previewSound?.pause(); window.previewSound = new Audio('/static/sounds/{name}.wav'); \
             window.previewSound.volume = 0.95; window.previewSound.play();"
        ))
        .map_err(|error| error.to_string())
}

#[tauri::command(async)]
pub fn open_link(url: String) -> Result<(), String> {
    let allowed = LINKS.iter().any(|link| url == *link || url.starts_with(&format!("{link}/")));
    if !allowed {
        return Err("unknown address".into());
    }
    open_with_system(url.as_ref()).map_err(|error| error.to_string())
}

#[tauri::command(async)]
pub fn view_logs(app: AppHandle) {
    open_logs(&app);
}

#[tauri::command(async)]
pub fn restart_backend(app: AppHandle) {
    crate::restart_backend(&app);
}

#[tauri::command(async)]
pub fn reset_settings(app: AppHandle) {
    change_settings(&app, |settings| *settings = settings.reset());
}

/// Downloads the player list again. The backend answers with an error if that fails.
#[tauri::command(async)]
pub fn refresh_players() -> Result<(), String> {
    backend::post("/api/players/refresh-cache", &serde_json::json!({})).map_err(|error| error.to_string())
}

/// Shows the live table in the HUD with made-up results
#[tauri::command(async)]
pub fn preview_standings() -> Result<(), String> {
    backend::post("/api/test/standings", &serde_json::json!({})).map_err(|error| error.to_string())
}

#[tauri::command(async)]
pub fn open_data_folder(app: AppHandle) -> Result<(), String> {
    open_with_system(data_dir(&app).as_os_str()).map_err(|error| error.to_string())
}

#[tauri::command(async)]
pub fn close_settings(app: AppHandle) {
    if let Some(window) = app.get_webview_window(LABEL) {
        let _ = window.close();
    }
}

#[tauri::command]
pub fn quit(app: AppHandle) {
    app.exit(0);
}

pub fn open_logs(app: &AppHandle) {
    if let Err(error) = open_with_system(data_dir(app).join(backend::LOG).as_os_str()) {
        eprintln!("Logs: {error}");
    }
}

/// Opens the form of .github/ISSUE_TEMPLATE/bug_report.yml, with version and system filled in
#[tauri::command(async)]
pub fn report_bug() {
    let system = if cfg!(windows) { "Windows" } else { "macOS" };
    let address = format!("{}/issues/new?template=bug_report.yml&version={}&system={system}", LINKS[0], full_version());
    if let Err(error) = open_with_system(address.replace(' ', "%20").as_ref()) {
        eprintln!("Bug report: {error}");
    }
}

/// Opens a file or an address in the app the user has chosen for it
fn open_with_system(target: &OsStr) -> std::io::Result<()> {
    let mut command = if cfg!(windows) {
        let mut command = Command::new("rundll32.exe");
        command.arg("url.dll,FileProtocolHandler");
        command
    } else {
        Command::new("open")
    };
    command.arg(target).status().map(drop)
}
