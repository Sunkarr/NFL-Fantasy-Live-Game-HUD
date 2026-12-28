//! NFL Fantasy HUD: shows the overlay of the Python backend above everything else, and its settings.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod backend;
#[cfg(target_os = "macos")]
mod bundle;
mod menu;
mod overlay;
mod settings;
mod settings_window;
mod update;

use std::{
    path::PathBuf,
    process::Child,
    sync::{
        atomic::{AtomicBool, AtomicU32, Ordering::Relaxed},
        Mutex,
    },
    thread,
    time::Duration,
};

use overlay::Screen;
use serde_json::json;
use settings::Settings;
use tauri::{AppHandle, Manager, RunEvent, WebviewWindow};

#[derive(Clone, Copy, PartialEq, serde::Serialize)]
#[serde(rename_all = "lowercase")]
enum StatusKind {
    Starting,
    Running,
    Error,
}

struct Status {
    kind: StatusKind,
    text: String,
}

struct Hud {
    window: Mutex<Option<WebviewWindow>>,
    /// Only set if this app started the backend
    backend: Mutex<Option<Child>>,
    /// Held while the backend is started
    starting: Mutex<()>,
    status: Mutex<Status>,
    settings: Mutex<Settings>,
    /// None follows the current week
    week: Mutex<Option<u8>>,
    /// League and week the backend knows. Setting them again would reload the league for nothing.
    pushed: Mutex<Option<(serde_json::Value, Option<u8>)>>,
    hidden: AtomicBool,
    hovered: AtomicBool,
    /// Space below the bar while the page shows the standings
    extra_height: AtomicU32,
}

impl Hud {
    fn window(&self) -> Option<WebviewWindow> {
        self.window.lock().unwrap().clone()
    }

    fn settings(&self) -> Settings {
        self.settings.lock().unwrap().clone()
    }

    fn backend_exited(&self) -> bool {
        let mut backend = self.backend.lock().unwrap();
        backend.as_mut().is_some_and(|child| !matches!(child.try_wait(), Ok(None)))
    }
}

/// Settings, player list, log and an optional .env. The same folder as in earlier versions of the Mac app.
fn data_dir(app: &AppHandle) -> PathBuf {
    app.path().data_dir().expect("the user has a data folder").join("NFL Fantasy HUD")
}

fn main() {
    let builder = tauri::Builder::default();
    // Opening the app again shows the settings. On macOS the system does that (RunEvent::Reopen).
    #[cfg(windows)]
    let builder = builder.plugin(tauri_plugin_single_instance::init(|app, _, _| settings_window::open(app, None)));
    let app = builder
        .plugin(tauri_plugin_updater::Builder::new().build())
        .invoke_handler(tauri::generate_handler![
            settings_window::get_state,
            settings_window::update_settings,
            settings_window::preview_sound,
            settings_window::open_link,
            settings_window::view_logs,
            settings_window::report_bug,
            settings_window::restart_backend,
            settings_window::reset_settings,
            settings_window::refresh_players,
            settings_window::preview_standings,
            settings_window::open_data_folder,
            settings_window::close_settings,
            settings_window::quit,
            update::install_update,
        ])
        .on_menu_event(|app, event| menu::on_event(app, event.id().as_ref()))
        .setup(|app| {
            let handle = app.handle().clone();
            app.manage(Hud {
                window: Mutex::default(),
                backend: Mutex::default(),
                starting: Mutex::default(),
                status: Mutex::new(Status { kind: StatusKind::Starting, text: "Starting…".into() }),
                settings: Mutex::new(Settings::load(&data_dir(&handle))),
                week: Mutex::default(),
                pushed: Mutex::default(),
                hidden: AtomicBool::new(false),
                hovered: AtomicBool::new(false),
                extra_height: AtomicU32::new(0),
            });
            menu::create_tray(&handle)?;
            settings_window::open(&handle, None);
            thread::spawn(move || {
                start(&handle);
                watch(&handle);
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("the app could not start");

    app.run(|app, event| match event {
        // Closing the settings must not end the app
        RunEvent::ExitRequested { code: None, api, .. } => api.prevent_exit(),
        // Click on the Dock icon, or opening the app again while it runs
        #[cfg(target_os = "macos")]
        RunEvent::Reopen { .. } => settings_window::open(app, None),
        RunEvent::Exit => stop_backend(app),
        _ => {}
    });
}

fn stop_backend(app: &AppHandle) {
    let child = app.state::<Hud>().backend.lock().unwrap().take();
    if let Some(child) = child {
        backend::stop(child);
    }
}

/// Starts the backend if needed, hands it the settings and shows the HUD. Blocks until that is done.
fn start(app: &AppHandle) {
    let hud = app.state::<Hud>();
    let _starting = hud.starting.lock().unwrap();
    start_locked(app);
}

/// Only while `starting` is held: the port must not change during a start
fn start_locked(app: &AppHandle) {
    let hud = app.state::<Hud>();
    backend::set_port(hud.settings().port);
    set_status(app, StatusKind::Starting, "Starting…");
    let result = || -> Result<(), Box<dyn std::error::Error>> {
        if !backend::is_healthy() {
            backend::check_port()?;
            let child = backend::start(&data_dir(app))?;
            *hud.backend.lock().unwrap() = Some(child);
            backend::wait_until_healthy(|| hud.backend_exited())?;
        }
        *hud.pushed.lock().unwrap() = None;
        let url = backend::url("/overlay");
        if let Some(window) = hud.window() {
            // It reconnects by itself, but only to the port it was loaded from
            if window.url()?.as_str() != url {
                window.navigate(url.parse()?)?;
                hud.hovered.store(false, Relaxed);
            }
        } else {
            let screen = selected_screen(app).ok_or("No screen found")?;
            let window = overlay::create(app, &url, &screen.monitor, notch_offset(app, &screen))?;
            *hud.window.lock().unwrap() = Some(window);
        }
        Ok(())
    }();
    match result {
        Ok(()) => {
            set_status(app, StatusKind::Running, &format!("Live Game Engine Connected ({})", backend::url("")));
            push_settings(app);
        }
        Err(error) => set_status(app, StatusKind::Error, &error.to_string()),
    }
}

fn restart_backend(app: &AppHandle) {
    let app = app.clone();
    thread::spawn(move || {
        let hud = app.state::<Hud>();
        let _starting = hud.starting.lock().unwrap();
        set_status(&app, StatusKind::Starting, "Restarting…");
        stop_backend(&app);
        start_locked(&app);
    });
}

/// Fades the HUD under the mouse, reacts to screens that are connected or removed, and to a crash of the backend
fn watch(app: &AppHandle) {
    let hud = app.state::<Hud>();
    let mut known_screens = Vec::new();
    for tick in (0..25).cycle() {
        thread::sleep(Duration::from_millis(80));
        if tick == 0 {
            let screens: Vec<_> =
                overlay::screens(app).iter().map(|s| (s.label(), *s.monitor.position(), s.notch)).collect();
            if known_screens != screens {
                known_screens = screens;
                refresh(app);
                move_to_selected_screen(app);
            }
            let running = hud.status.lock().unwrap().kind == StatusKind::Running;
            if running && hud.backend_exited() {
                set_status(app, StatusKind::Error, "The backend has stopped. View Logs shows why.");
            }
        }
        let Some(window) = hud.window() else { continue };
        if hud.hidden.load(Relaxed) {
            continue;
        }
        let app = app.clone();
        let _ = window.clone().run_on_main_thread(move || {
            let hovered = overlay::is_hovered(&window, app.state::<Hud>().extra_height.load(Relaxed));
            if app.state::<Hud>().hovered.swap(hovered, Relaxed) != hovered {
                let _ = overlay::set_faded(&window, hovered);
            }
        });
    }
}

/// The screen from the settings, or the main one while that isn't connected
fn selected_screen(app: &AppHandle) -> Option<Screen> {
    let name = app.state::<Hud>().settings().screen;
    let mut screens = overlay::screens(app);
    let index = screens.iter().position(|screen| Some(&screen.name) == name.as_ref()).unwrap_or(0);
    (index < screens.len()).then(|| screens.swap_remove(index))
}

/// How far the HUD moves down to be below the notch
fn notch_offset(app: &AppHandle, screen: &Screen) -> f64 {
    if app.state::<Hud>().settings().below_notch {
        screen.notch
    } else {
        0.0
    }
}

fn move_to_selected_screen(app: &AppHandle) {
    if let (Some(window), Some(screen)) = (app.state::<Hud>().window(), selected_screen(app)) {
        let extra = app.state::<Hud>().extra_height.load(Relaxed);
        let _ = overlay::place(&window, &screen.monitor, notch_offset(app, &screen), extra);
    }
}

/// Called when the page asks for more or less space below the bar
fn set_extra_height(app: &AppHandle, extra: u32) {
    if app.state::<Hud>().extra_height.swap(extra, Relaxed) != extra {
        move_to_selected_screen(app);
    }
}

fn set_hidden(app: &AppHandle, hidden: bool) {
    let hud = app.state::<Hud>();
    let Some(window) = hud.window() else { return };
    hud.hidden.store(hidden, Relaxed);
    if hidden {
        let _ = window.hide();
    } else {
        let _ = window.show();
        move_to_selected_screen(app);
    }
    refresh(app);
}

fn set_status(app: &AppHandle, kind: StatusKind, text: &str) {
    *app.state::<Hud>().status.lock().unwrap() = Status { kind, text: text.into() };
    refresh(app);
}

/// Shows the current state in the menus and the settings window
fn refresh(app: &AppHandle) {
    menu::update(app);
    settings_window::refresh(app);
}

/// Saves the settings and applies them at once
fn change_settings(app: &AppHandle, change: impl FnOnce(&mut Settings)) {
    let hud = app.state::<Hud>();
    let (old, new) = {
        let mut settings = hud.settings.lock().unwrap();
        let old = settings.clone();
        change(&mut settings);
        (old, settings.clone())
    };
    if old != new {
        if let Err(error) = new.save(&data_dir(app)) {
            eprintln!("The settings can't be saved: {error}");
        }
        if old.screen != new.screen || old.below_notch != new.below_notch {
            move_to_selected_screen(app);
        }
        if new.needs_restart(&old) {
            return restart_backend(app); // Also hands over the settings
        }
    }
    let app = app.clone();
    thread::spawn(move || {
        push_settings(&app);
        refresh(&app);
    });
}

/// Hands the current settings to the backend. It forgets them when it stops.
fn push_settings(app: &AppHandle) {
    let hud = app.state::<Hud>();
    if hud.status.lock().unwrap().kind != StatusKind::Running {
        return; // start() does it
    }
    // One at a time, and the settings are read afterwards, so the last change always wins
    let mut pushed = hud.pushed.lock().unwrap();
    let settings = hud.settings();
    let week = *hud.week.lock().unwrap();
    let result = || -> std::io::Result<()> {
        let display = json!({
            "mode": settings.mode,
            "speed": settings.speed,
            "theme": "clean_minimal",
            "top_players_only": settings.top_players_only,
            "highlights_enabled": settings.highlights_enabled,
            "sound_enabled": settings.sound_enabled,
            "sound_theme": settings.sound_theme,
            "injuries_enabled": settings.injuries_enabled,
            "injury_sound_enabled": settings.injury_sound_enabled,
            "injury_sound_theme": settings.injury_sound_theme,
            "highlight_threshold": settings.highlight_threshold,
            "standings_enabled": settings.standings_enabled,
        });
        backend::post("/api/settings", &display)?;
        let mut league = json!({ "platform": settings.platform, "league_id": settings.league_id });
        if settings.platform == "espn" {
            for (name, cookie) in [("espn_s2", &settings.espn_s2), ("espn_swid", &settings.espn_swid)] {
                if !cookie.is_empty() {
                    league[name] = json!(cookie);
                }
            }
        }
        let target = (league, week);
        if pushed.as_ref() != Some(&target) {
            *pushed = None;
            backend::post("/api/league", &target.0)?;
            backend::post("/api/week", &json!({ "week": week }))?;
            *pushed = Some(target);
        }
        Ok(())
    }();
    if let Err(error) = result {
        eprintln!("The backend didn't take the settings: {error}");
    }
}
