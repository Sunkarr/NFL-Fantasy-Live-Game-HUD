//! Installs updates. The settings page finds them and shows what is new, see ui/settings.js.

use std::sync::atomic::{AtomicBool, Ordering::Relaxed};

use tauri::{ipc::Channel, AppHandle};
use tauri_plugin_updater::UpdaterExt;

use crate::settings_window::VERSION;

/// Downloads the newest release, checks its signature, replaces the app and restarts it
#[tauri::command]
pub async fn install_update(app: AppHandle, progress: Channel<u64>) -> Result<(), String> {
    static INSTALLING: AtomicBool = AtomicBool::new(false);
    // The window can be closed and opened again during the download
    if INSTALLING.swap(true, Relaxed) {
        return Err("the update is already being installed".into());
    }
    let result = install(&app, progress).await;
    INSTALLING.store(false, Relaxed);
    if let Err(error) = result {
        eprintln!("Update: {error}");
        // Windows stops the backend before it starts the installer
        #[cfg(windows)]
        if !crate::backend::is_healthy() {
            crate::restart_backend(&app);
        }
        return Err(error.to_string());
    }
    app.request_restart(); // Also stops the backend
    Ok(())
}

/// On Windows this doesn't return: the app ends, and the installer starts the new one
async fn install(app: &AppHandle, progress: Channel<u64>) -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
    let updater = app
        .updater_builder()
        // The version Tauri would compare is always 0.0.0 on macOS, see Cargo.toml
        .version_comparator(|_, release| VERSION.trim().parse().is_ok_and(|version| release.version > version));
    // The installer can't replace the files of a running backend
    #[cfg(windows)]
    let updater = {
        let app = app.clone();
        updater.on_before_exit(move || {
            crate::stop_backend(&app);
            app.cleanup_before_exit();
        })
    };
    let update = updater.build()?.check().await?.ok_or("there is no newer version")?;

    let (mut received, mut shown) = (0, 0);
    let on_chunk = |chunk: usize, total: Option<u64>| {
        received += chunk as u64;
        let percent = total.filter(|total| *total > 0).map_or(0, |total| received * 100 / total);
        if percent > shown {
            shown = percent;
            let _ = progress.send(percent);
        }
    };
    #[cfg(target_os = "macos")]
    {
        let bytes = update.download(on_chunk, || {}).await?; // Checks the signature
        let in_place = crate::bundle::current().and_then(|bundle| crate::bundle::replace_contents(&bundle, &bytes));
        if let Err(error) = in_place {
            // E.g. when only an administrator may change the app: the plugin asks for the password
            eprintln!("Update: replacing the app as a whole, because its contents can't be replaced ({error})");
            update.install(&bytes)?;
        }
    }
    #[cfg(not(target_os = "macos"))]
    update.download_and_install(on_chunk, || {}).await?;
    Ok(())
}
