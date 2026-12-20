//! The tray menu, and the menu bar on macOS. Both use the same item ids.

use std::sync::atomic::Ordering::Relaxed;

use tauri::{
    menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem, Submenu},
    tray::TrayIconBuilder,
    AppHandle, Manager, Wry,
};

use crate::{
    change_settings, overlay, restart_backend, selected_screen, set_hidden,
    settings_window::{self, Section},
    Hud,
};

const TRAY: &str = "tray";

pub fn create_tray(app: &AppHandle) -> tauri::Result<()> {
    TrayIconBuilder::with_id(TRAY)
        .icon(app.default_window_icon().expect("the icon is in tauri.conf.json").clone())
        .tooltip("NFL Fantasy HUD")
        .build(app)?;
    Ok(())
}

pub fn update(app: &AppHandle) {
    let result = || -> tauri::Result<()> {
        if let Some(tray) = app.tray_by_id(TRAY) {
            tray.set_menu(Some(tray_menu(app)?))?;
        }
        #[cfg(target_os = "macos")]
        app.set_menu(menu_bar(app)?)?;
        Ok(())
    }();
    if let Err(error) = result {
        eprintln!("Menu: {error}");
    }
}

fn item(app: &AppHandle, id: &str, text: &str, shortcut: Option<&str>) -> tauri::Result<MenuItem<Wry>> {
    MenuItem::with_id(app, id, text, true, shortcut)
}

fn toggle_text(app: &AppHandle) -> &'static str {
    if app.state::<Hud>().hidden.load(Relaxed) {
        "Show HUD"
    } else {
        "Hide HUD"
    }
}

fn alerts(app: &AppHandle, sound_shortcut: Option<&str>) -> tauri::Result<Submenu<Wry>> {
    let settings = app.state::<Hud>().settings();
    let check = |id, text, enabled, on, shortcut| CheckMenuItem::with_id(app, id, text, enabled, on, shortcut);
    let (big_plays, injuries) = (settings.highlights_enabled, settings.injuries_enabled);
    Submenu::with_items(
        app,
        "Alerts",
        true,
        &[
            &check("highlights", "Big Plays", true, big_plays, None)?,
            &check("highlight-sound", "Big Play Sound", big_plays, settings.sound_enabled, sound_shortcut)?,
            &check("injuries", "Injuries", true, injuries, None)?,
            &check("injury-sound", "Injury Sound", injuries, settings.injury_sound_enabled, None)?,
        ],
    )
}

fn tray_menu(app: &AppHandle) -> tauri::Result<Menu<Wry>> {
    let selected = selected_screen(app).map(|screen| screen.name);
    let screens = Submenu::new(app, "Show HUD on", true)?;
    for screen in overlay::screens(app) {
        let id = format!("screen-{}", screen.name);
        let is_selected = Some(&screen.name) == selected.as_ref();
        screens.append(&CheckMenuItem::with_id(app, id, screen.label(), true, is_selected, None::<&str>)?)?;
    }
    Menu::with_items(
        app,
        &[
            &item(app, "settings", "Settings…", None)?,
            &item(app, "toggle", toggle_text(app), None)?,
            &screens,
            &alerts(app, None)?,
            &PredefinedMenuItem::separator(app)?,
            &item(app, "updates", "Check for Updates…", None)?,
            &item(app, "restart", "Restart Backend", None)?,
            &item(app, "logs", "View Logs", None)?,
            &item(app, "bug", "Report a Bug…", None)?,
            &PredefinedMenuItem::separator(app)?,
            &item(app, "quit", "Quit NFL Fantasy HUD", None)?,
        ],
    )
}

#[cfg(target_os = "macos")]
fn menu_bar(app: &AppHandle) -> tauri::Result<Menu<Wry>> {
    let app_menu = Submenu::with_items(
        app,
        "NFL Fantasy HUD",
        true,
        &[
            &item(app, "about", "About NFL Fantasy HUD", None)?,
            &item(app, "updates", "Check for Updates…", None)?,
            &PredefinedMenuItem::separator(app)?,
            &item(app, "settings", "Settings…", Some("Cmd+S"))?,
            &PredefinedMenuItem::separator(app)?,
            &item(app, "toggle", toggle_text(app), Some("Cmd+H"))?,
            &alerts(app, Some("Cmd+M"))?,
            &PredefinedMenuItem::separator(app)?,
            &item(app, "quit", "Quit NFL Fantasy HUD", Some("Cmd+Q"))?,
        ],
    )?;
    // Without it, the shortcuts don't work in the text field
    let edit = Submenu::with_items(
        app,
        "Edit",
        true,
        &[
            &PredefinedMenuItem::undo(app, None)?,
            &PredefinedMenuItem::redo(app, None)?,
            &PredefinedMenuItem::separator(app)?,
            &PredefinedMenuItem::cut(app, None)?,
            &PredefinedMenuItem::copy(app, None)?,
            &PredefinedMenuItem::paste(app, None)?,
            &PredefinedMenuItem::select_all(app, None)?,
        ],
    )?;
    let window = Submenu::with_items(app, "Window", true, &[&PredefinedMenuItem::close_window(app, None)?])?;
    let help = Submenu::with_items(app, "Help", true, &[&item(app, "bug", "Report a Bug…", None)?])?;
    Menu::with_items(app, &[&app_menu, &edit, &window, &help])
}

pub fn on_event(app: &AppHandle, id: &str) {
    match id {
        "settings" => settings_window::open(app, None),
        "about" => settings_window::open(app, Some(Section::Credits)),
        "updates" => settings_window::open(app, Some(Section::Updates)),
        "toggle" => set_hidden(app, !app.state::<Hud>().hidden.load(Relaxed)),
        "highlights" => change_settings(app, |s| s.highlights_enabled = !s.highlights_enabled),
        "highlight-sound" => change_settings(app, |s| s.sound_enabled = !s.sound_enabled),
        "injuries" => change_settings(app, |s| s.injuries_enabled = !s.injuries_enabled),
        "injury-sound" => change_settings(app, |s| s.injury_sound_enabled = !s.injury_sound_enabled),
        "restart" => restart_backend(app),
        "logs" => settings_window::open_logs(app),
        "bug" => settings_window::report_bug(),
        "quit" => app.exit(0),
        _ => {
            if let Some(name) = id.strip_prefix("screen-") {
                change_settings(app, |settings| settings.screen = Some(name.into()));
            }
        }
    }
}
