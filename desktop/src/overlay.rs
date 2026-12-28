//! The HUD window: a transparent strip at the top of a screen, above fullscreen apps, that lets clicks through.

use tauri::{AppHandle, Monitor, WebviewUrl, WebviewWindow, WebviewWindowBuilder};

const LABEL: &str = "hud";
const HEIGHT: f64 = 78.0;

/// Enough for the standings of the largest leagues
const MAX_EXTRA_HEIGHT: u32 = 800;

pub struct Screen {
    /// Saved in the settings, so it should stay the same for the same screen
    pub name: String,
    pub monitor: Monitor,
    /// Height of the camera notch in points, 0 without one
    pub notch: f64,
}

impl Screen {
    pub fn label(&self) -> String {
        let size = self.monitor.size();
        format!("{} ({} × {})", self.name, size.width, size.height)
    }
}

pub fn screens(app: &AppHandle) -> Vec<Screen> {
    let details = screen_details(app);
    let mut screens: Vec<Screen> = Vec::new();
    for (index, monitor) in app.available_monitors().unwrap_or_default().into_iter().enumerate() {
        let position = monitor.position().to_logical::<f64>(monitor.scale_factor());
        let details = details.iter().find(|s| (s.x - position.x).abs() < 1.0 && (s.y - position.y).abs() < 1.0);
        let name = details.map_or_else(|| format!("Display {}", index + 1), |details| details.name.clone());
        let notch = details.map_or(0.0, |details| details.notch);
        // Two screens of the same model
        let same = screens.iter().filter(|s| s.name == name || s.name.starts_with(&format!("{name} #"))).count();
        let name = if same > 0 { format!("{name} #{}", same + 1) } else { name };
        screens.push(Screen { name, monitor, notch });
    }
    screens
}

/// What Tauri doesn't know about a screen, and its position to find it
struct ScreenDetails {
    x: f64,
    y: f64,
    name: String,
    notch: f64,
}

/// Tauri only knows numbers instead of names on macOS
#[cfg(target_os = "macos")]
fn screen_details(app: &AppHandle) -> Vec<ScreenDetails> {
    use objc2::{runtime::NSObjectProtocol, sel};
    use objc2_app_kit::NSScreen;
    use objc2_foundation::MainThreadMarker;

    let (sender, receiver) = std::sync::mpsc::channel();
    // Runs at once when this is the main thread
    let _ = app.run_on_main_thread(move || {
        let Some(main_thread) = MainThreadMarker::new() else { return };
        let screens = NSScreen::screens(main_thread);
        let main_height = screens.firstObject().map_or(0.0, |screen| screen.frame().size.height);
        let details = screens.iter().map(|screen| {
            let frame = screen.frame();
            // Only exists since macOS 12, which is older than every Mac with a notch
            let has_insets = screen.respondsToSelector(sel!(safeAreaInsets));
            ScreenDetails {
                x: frame.origin.x,
                y: main_height - frame.origin.y - frame.size.height,
                name: screen.localizedName().to_string(),
                notch: if has_insets { screen.safeAreaInsets().top } else { 0.0 },
            }
        });
        let _ = sender.send(details.collect());
    });
    receiver.recv().unwrap_or_default()
}

/// Windows calls its screens "\\\\.\\DISPLAY1", the number in the list says as much
#[cfg(not(target_os = "macos"))]
fn screen_details(_: &AppHandle) -> Vec<ScreenDetails> {
    Vec::new()
}

#[cfg(target_os = "macos")]
objc2::define_class!(
    /// Only a panel can be above other apps in fullscreen while this app has a Dock icon
    // SAFETY: NSPanel has no special rules for subclasses, and this one adds no state
    #[unsafe(super(objc2_app_kit::NSPanel))]
    #[thread_kind = objc2::MainThreadOnly]
    #[name = "HUDOverlayPanel"]
    struct OverlayPanel;

    impl OverlayPanel {
        #[unsafe(method(canBecomeKeyWindow))]
        fn can_become_key_window(&self) -> bool {
            false
        }

        #[unsafe(method(canBecomeMainWindow))]
        fn can_become_main_window(&self) -> bool {
            false
        }
    }
);

/// The page asks for more height with its title, for example "NFL Fantasy Live Game HUD [+354]". It is only that
/// high while it shows the standings: a large transparent window makes the stream below it stutter.
pub fn extra_height(title: &str) -> u32 {
    let extra = title.rsplit_once(" [+").and_then(|(_, rest)| rest.strip_suffix(']')?.parse().ok());
    extra.unwrap_or(0).min(MAX_EXTRA_HEIGHT)
}

/// Call it from a background thread: creating a window inside an event handler can deadlock on Windows
pub fn create(app: &AppHandle, url: &str, monitor: &Monitor, notch: f64) -> tauri::Result<WebviewWindow> {
    let url = WebviewUrl::External(url.parse().expect("the overlay URL is valid"));
    let builder = WebviewWindowBuilder::new(app, LABEL, url);
    let handle = app.clone();
    let builder = builder.on_document_title_changed(move |_, title| {
        let (app, extra) = (handle.clone(), extra_height(&title));
        // Not here: resizing a window inside an event handler can deadlock on Windows
        std::thread::spawn(move || crate::set_extra_height(&app, extra));
    });
    // The page fills whatever place() adds to the height with the black bars, also after a reload.
    // place() replaces this with the exact height.
    #[cfg(target_os = "macos")]
    let builder = builder.initialization_script(format!(
        "document.documentElement.style.setProperty('--notch-height', 'max(0px, 100vh - {HEIGHT}px)');"
    ));
    let window = builder
        .title("NFL Fantasy HUD")
        .decorations(false)
        .transparent(true)
        .shadow(false)
        .resizable(false)
        .focused(false)
        .focusable(false)
        .always_on_top(true)
        .visible_on_all_workspaces(true)
        .skip_taskbar(true)
        .visible(false)
        .build()?;
    window.set_ignore_cursor_events(true)?;
    #[cfg(target_os = "macos")]
    make_panel(&window)?;
    window.show()?;
    place(&window, monitor, notch, 0)?;
    Ok(window)
}

/// Tauri can only create plain windows, so the class of the finished window is changed
#[cfg(target_os = "macos")]
fn make_panel(window: &WebviewWindow) -> tauri::Result<()> {
    use objc2::{ffi::object_setClass, runtime::AnyObject, ClassType};
    use objc2_app_kit::NSWindowStyleMask;

    let target = window.clone();
    window.run_on_main_thread(move || {
        let Some(ns_window) = ns_window(&target) else { return };
        let object: &AnyObject = ns_window;
        if OverlayPanel::class().instance_size() > object.class().instance_size() {
            eprintln!("The HUD window can't become a panel, it won't be above fullscreen apps");
            return;
        }
        // SAFETY: both classes are subclasses of NSWindow and the new one doesn't need more memory.
        // The window exists until the app ends, and nothing uses Tauri's own window class after this.
        // Not AnyObject::set_class: in debug builds it panics unless both classes have exactly the same size.
        unsafe { object_setClass(std::ptr::from_ref(object).cast_mut(), OverlayPanel::class()) };
        ns_window.setStyleMask(ns_window.styleMask() | NSWindowStyleMask::NonactivatingPanel);
        ns_window.setHidesOnDeactivate(false);
        // Cmd+H hides the settings, but not the HUD
        ns_window.setCanHide(false);
    })
}

/// Puts the HUD at the top of the screen and above fullscreen apps. `notch` is the height of the black bars
/// above it, beside the notch, or 0. `extra` is the space below it for the standings.
#[cfg(target_os = "macos")]
pub fn place(window: &WebviewWindow, monitor: &Monitor, notch: f64, extra: u32) -> tauri::Result<()> {
    use objc2_app_kit::{NSScreen, NSScreenSaverWindowLevel, NSWindowCollectionBehavior as Behavior};
    use objc2_foundation::{MainThreadMarker, NSPoint, NSRect, NSSize};

    let scale = monitor.scale_factor();
    let position = monitor.position().to_logical::<f64>(scale);
    let width = monitor.size().to_logical::<f64>(scale).width;
    let height = HEIGHT + notch + f64::from(extra);
    if extra > 0 {
        // Otherwise the bars would grow with the window
        window.eval(format!("document.documentElement.style.setProperty('--notch-height', '{notch}px');"))?;
    }
    let target = window.clone();
    window.run_on_main_thread(move || {
        let (Some(ns_window), Some(main_thread)) = (ns_window(&target), MainThreadMarker::new()) else { return };
        ns_window.setLevel(NSScreenSaverWindowLevel);
        ns_window.setCollectionBehavior(
            Behavior::CanJoinAllSpaces | Behavior::FullScreenAuxiliary | Behavior::Stationary | Behavior::IgnoresCycle,
        );
        // Tauri counts down from the top of the main screen, which is the first one, AppKit up from its bottom
        let Some(main_screen) = NSScreen::screens(main_thread).firstObject() else { return };
        let y = main_screen.frame().size.height - position.y - height;
        let frame = NSRect::new(NSPoint::new(position.x, y), NSSize::new(width, height));
        // Ordering a hidden window to the front would show it
        if ns_window.isVisible() {
            ns_window.orderFrontRegardless();
        }
        // Last, because macOS moves the window below the menu bar while its level is still a normal one
        ns_window.setFrame_display(frame, true);
    })
}

#[cfg(not(target_os = "macos"))]
pub fn place(window: &WebviewWindow, monitor: &Monitor, _notch: f64, extra: u32) -> tauri::Result<()> {
    let height = ((HEIGHT + f64::from(extra)) * monitor.scale_factor()).round() as u32;
    // The first move can change the scale factor of the window, which makes Windows resize it
    window.set_position(*monitor.position())?;
    window.set_size(tauri::PhysicalSize::new(monitor.size().width, height))?;
    window.set_position(*monitor.position())?;
    window.set_always_on_top(true)
}

/// Must be called on the main thread
#[cfg(target_os = "macos")]
fn ns_window(window: &WebviewWindow) -> Option<&objc2_app_kit::NSWindow> {
    let pointer = window.ns_window().ok()?.cast::<objc2_app_kit::NSWindow>();
    // SAFETY: Tauri returns the NSWindow of this window, which lives as long as the window
    unsafe { pointer.as_ref() }
}

/// Whether the mouse is over the bar, without the `extra` space below it. Must be called on the main thread.
#[cfg(target_os = "macos")]
pub fn is_hovered(window: &WebviewWindow, extra: u32) -> bool {
    let Some(ns_window) = ns_window(window) else { return false };
    let mouse = objc2_app_kit::NSEvent::mouseLocation();
    let frame = ns_window.frame();
    (frame.origin.x..frame.origin.x + frame.size.width).contains(&mouse.x)
        // The top edge belongs to the HUD: the mouse stops exactly there
        && mouse.y >= frame.origin.y + f64::from(extra)
        && mouse.y <= frame.origin.y + frame.size.height
}

#[cfg(not(target_os = "macos"))]
pub fn is_hovered(window: &WebviewWindow, extra: u32) -> bool {
    let (Ok(mouse), Ok(position), Ok(size), Ok(scale)) =
        (window.cursor_position(), window.outer_position(), window.outer_size(), window.scale_factor())
    else {
        return false;
    };
    let (x, y) = (mouse.x - f64::from(position.x), mouse.y - f64::from(position.y));
    (0.0..f64::from(size.width)).contains(&x) && (0.0..f64::from(size.height) - f64::from(extra) * scale).contains(&y)
}

/// The window lets clicks through and so gets no mouse events: the page is told when to fade
pub fn set_faded(window: &WebviewWindow, faded: bool) -> tauri::Result<()> {
    // The bars beside the notch disappear completely, so that the menu bar looks normal
    let (opacity, bars) = if faded { ("0.08", "0") } else { ("1", "1") };
    window.eval(format!(
        "document.body.style.transition = 'opacity 0.22s ease-in-out'; document.body.style.opacity = '{opacity}'; \
         document.documentElement.style.setProperty('--notch-bars-opacity', '{bars}');"
    ))
}

#[cfg(test)]
mod tests {
    use super::extra_height;

    #[test]
    fn reads_the_extra_height_from_the_title() {
        assert_eq!(extra_height("NFL Fantasy Live Game HUD [+354]"), 354);
        assert_eq!(extra_height("NFL Fantasy Live Game HUD"), 0);
        assert_eq!(extra_height("HUD [+x]"), 0);
        assert_eq!(extra_height("HUD [+99999]"), 800);
    }
}
