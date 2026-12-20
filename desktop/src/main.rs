//! Prototype of the HUD as one app for macOS and Windows. See README.md in this folder.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod backend;
mod overlay;

use std::{
    process::Child,
    sync::{
        atomic::{AtomicBool, AtomicUsize, Ordering::Relaxed},
        Mutex,
    },
    thread,
    time::Duration,
};

use tauri::{
    menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem, Submenu},
    tray::TrayIconBuilder,
    AppHandle, Manager, Monitor, RunEvent, WebviewUrl, WebviewWindow, WebviewWindowBuilder, Wry,
};

const TRAY: &str = "tray";
const CONTROL_CENTER: &str = "admin";

#[derive(Default)]
struct Hud {
    window: Mutex<Option<WebviewWindow>>,
    /// Only set if this app started the backend
    backend: Mutex<Option<Child>>,
    status: Mutex<String>,
    screens: Mutex<Vec<String>>,
    screen: AtomicUsize,
    hidden: AtomicBool,
    hovered: AtomicBool,
}

impl Hud {
    fn window(&self) -> Option<WebviewWindow> {
        self.window.lock().unwrap().clone()
    }

    fn backend_exited(&self) -> bool {
        let mut backend = self.backend.lock().unwrap();
        backend.as_mut().is_some_and(|child| !matches!(child.try_wait(), Ok(None)))
    }
}

fn main() {
    let app = tauri::Builder::default()
        .manage(Hud::default())
        .setup(|app| {
            // A regular app with a Dock icon can't put a plain window above other apps in fullscreen
            #[cfg(target_os = "macos")]
            app.set_activation_policy(tauri::ActivationPolicy::Accessory);

            let handle = app.handle().clone();
            if let Some(screen) = std::env::var("HUD_SCREEN").ok().and_then(|screen| screen.parse().ok()) {
                app.state::<Hud>().screen.store(screen, Relaxed);
            }
            TrayIconBuilder::with_id(TRAY)
                .icon(app.default_window_icon().expect("the icon is in tauri.conf.json").clone())
                .tooltip("NFL Fantasy HUD")
                .on_menu_event(|app, event| on_menu(app, event.id().as_ref()))
                .build(app)?;
            set_status(&handle, "Starting…");
            thread::spawn(move || {
                match start(&handle) {
                    Ok(()) => {
                        set_status(&handle, "Running");
                        // The tray icon can be hidden, so there must be another way to control and quit the app
                        open_control_center(&handle);
                    }
                    Err(error) => {
                        eprintln!("{error}");
                        set_status(&handle, &format!("Error: {error}"));
                    }
                }
                watch(&handle);
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("the app could not start");

    app.run(|app, event| match event {
        // Closing the control center must not end the app
        RunEvent::ExitRequested { code: None, api, .. } => api.prevent_exit(),
        // Opening the app again while it runs
        #[cfg(target_os = "macos")]
        RunEvent::Reopen { .. } if app.state::<Hud>().window().is_some() => open_control_center(app),
        RunEvent::Exit => {
            let child = app.state::<Hud>().backend.lock().unwrap().take();
            if let Some(child) = child {
                backend::stop(child);
            }
        }
        _ => {}
    });
}

fn start(app: &AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    let hud = app.state::<Hud>();
    if !backend::is_healthy() {
        let child = backend::start(&app.path().app_data_dir()?)?;
        *hud.backend.lock().unwrap() = Some(child);
        backend::wait_until_healthy(|| hud.backend_exited())?;
    }
    let monitor = selected_monitor(app)?.ok_or("no screen found")?;
    let window = overlay::create(app, &backend::url("/overlay"), &monitor)?;
    *hud.window.lock().unwrap() = Some(window);
    Ok(())
}

/// Fades the HUD under the mouse and reacts to screens that are connected or removed
fn watch(app: &AppHandle) {
    let hud = app.state::<Hud>();
    for tick in (0..25).cycle() {
        thread::sleep(Duration::from_millis(80));
        if tick == 0 {
            let screens = screen_names(app);
            let changed = *hud.screens.lock().unwrap() != screens;
            if changed {
                update_menu(app);
                move_to_selected_screen(app);
            }
        }
        let Some(window) = hud.window() else { continue };
        if hud.hidden.load(Relaxed) {
            continue;
        }
        let app = app.clone();
        let _ = window.clone().run_on_main_thread(move || {
            let hovered = overlay::is_hovered(&window);
            if app.state::<Hud>().hovered.swap(hovered, Relaxed) != hovered {
                let _ = overlay::set_faded(&window, hovered);
            }
        });
    }
}

fn selected_monitor(app: &AppHandle) -> tauri::Result<Option<Monitor>> {
    let mut monitors = app.available_monitors()?;
    if monitors.is_empty() {
        return Ok(None);
    }
    let selected = app.state::<Hud>().screen.load(Relaxed);
    Ok(Some(monitors.swap_remove(if selected < monitors.len() { selected } else { 0 })))
}

fn screen_names(app: &AppHandle) -> Vec<String> {
    let describe = |(index, monitor): (usize, &Monitor)| {
        let (size, position) = (monitor.size(), monitor.position());
        let name = monitor.name().map_or("Screen", |name| name.trim_start_matches(r"\\.\"));
        // The position is part of the name, so that moving a screen also counts as a change
        format!("{}: {name} ({} × {} at {}, {})", index + 1, size.width, size.height, position.x, position.y)
    };
    app.available_monitors().unwrap_or_default().iter().enumerate().map(describe).collect()
}

fn move_to_selected_screen(app: &AppHandle) {
    if let (Some(window), Ok(Some(monitor))) = (app.state::<Hud>().window(), selected_monitor(app)) {
        let _ = overlay::place(&window, &monitor);
    }
}

fn set_status(app: &AppHandle, status: &str) {
    *app.state::<Hud>().status.lock().unwrap() = status.into();
    update_menu(app);
}

fn update_menu(app: &AppHandle) {
    if let Err(error) = build_menu(app).and_then(|menu| match app.tray_by_id(TRAY) {
        Some(tray) => tray.set_menu(Some(menu)),
        None => Ok(()),
    }) {
        eprintln!("Menu: {error}");
    }
}

fn build_menu(app: &AppHandle) -> tauri::Result<Menu<Wry>> {
    let hud = app.state::<Hud>();
    let names = screen_names(app);
    *hud.screens.lock().unwrap() = names.clone();
    let status = hud.status.lock().unwrap().clone();
    let ready = hud.window().is_some();

    let screens = Submenu::new(app, "Screen", true)?;
    let selected = hud.screen.load(Relaxed);
    let selected = if selected < names.len() { selected } else { 0 };
    for (index, name) in names.iter().enumerate() {
        let id = format!("screen-{index}");
        screens.append(&CheckMenuItem::with_id(app, id, name, true, index == selected, None::<&str>)?)?;
    }
    let toggle = if hud.hidden.load(Relaxed) { "Show HUD" } else { "Hide HUD" };
    Menu::with_items(
        app,
        &[
            &MenuItem::new(app, status, false, None::<&str>)?,
            &PredefinedMenuItem::separator(app)?,
            &MenuItem::with_id(app, "toggle", toggle, ready, None::<&str>)?,
            &screens,
            &MenuItem::with_id(app, CONTROL_CENTER, "Control Center…", ready, None::<&str>)?,
            &PredefinedMenuItem::separator(app)?,
            &MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?,
        ],
    )
}

fn on_menu(app: &AppHandle, id: &str) {
    let hud = app.state::<Hud>();
    match id {
        "quit" => app.exit(0),
        "toggle" => {
            if let Some(window) = hud.window() {
                let hide = !hud.hidden.fetch_xor(true, Relaxed);
                if hide {
                    let _ = window.hide();
                } else {
                    let _ = window.show();
                    move_to_selected_screen(app);
                }
                update_menu(app);
            }
        }
        CONTROL_CENTER => open_control_center(app),
        _ => {
            if let Some(index) = id.strip_prefix("screen-").and_then(|index| index.parse().ok()) {
                hud.screen.store(index, Relaxed);
                move_to_selected_screen(app);
                update_menu(app);
            }
        }
    }
}

fn open_control_center(app: &AppHandle) {
    let app = app.clone();
    // Not in the event handler: creating a window there can deadlock on Windows
    thread::spawn(move || {
        let result = match app.get_webview_window(CONTROL_CENTER) {
            Some(window) => window.set_focus(),
            None => {
                let url = backend::url("/admin").parse().expect("the URL is valid");
                WebviewWindowBuilder::new(&app, CONTROL_CENTER, WebviewUrl::External(url))
                    .title("NFL Fantasy HUD Control Center")
                    .inner_size(1100.0, 800.0)
                    .build()
                    .and_then(|window| window.set_focus())
            }
        };
        if let Err(error) = result {
            eprintln!("Control center: {error}");
        }
    });
}
