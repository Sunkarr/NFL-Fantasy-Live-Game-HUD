//! Installs an update on macOS by replacing what is inside the app bundle, not the bundle itself.
//!
//! The updater plugin swaps the whole `NFL Fantasy HUD.app` folder for a new one. The Dock remembers a pinned
//! app by its folder, not by its path, so after every update the pin pointed to the removed folder and the
//! running app showed up as a second icon. Here the folder stays and only its `Contents` are exchanged.

use std::{
    fs, io,
    path::{Path, PathBuf},
    process::Command,
};

/// The .app folder of the running app: the binary is at `X.app/Contents/MacOS/X`
pub fn current() -> io::Result<PathBuf> {
    let exe = std::env::current_exe()?.canonicalize()?;
    exe.ancestors()
        .nth(3)
        .filter(|bundle| bundle.extension().is_some_and(|extension| extension == "app"))
        .map(Path::to_path_buf)
        .ok_or_else(|| io::Error::other("the app doesn't run from an app bundle"))
}

/// Replaces the `Contents` of `bundle` with those of the app in `archive`, a .tar.gz with the .app at its top,
/// as scripts/package_update.sh makes it. When this fails, `bundle` is as it was.
pub fn replace_contents(bundle: &Path, archive: &[u8]) -> io::Result<()> {
    // In the bundle, because it is on the same volume, which renames need, and writable if the bundle is
    let staging = bundle.join(".update");
    let _ = fs::remove_dir_all(&staging);
    fs::create_dir(&staging)?;
    let result = swap_in(bundle, archive, &staging);
    // Files next to Contents would break the bundle's signature
    let _ = fs::remove_dir_all(&staging);
    // Makes Finder and Launch Services read the new Info.plist
    let _ = Command::new("touch").arg(bundle).status();
    result
}

fn swap_in(bundle: &Path, archive: &[u8], staging: &Path) -> io::Result<()> {
    let tarball = staging.join("update.tar.gz");
    fs::write(&tarball, archive)?;
    let status = Command::new("/usr/bin/tar")
        .arg("-xzf")
        .arg(&tarball)
        .arg("-C")
        .arg(staging)
        .args(["--strip-components", "1"])
        .status()?;
    if !status.success() {
        return Err(io::Error::other(format!("the update could not be unpacked ({status})")));
    }
    let new = staging.join("Contents");
    if !new.join("Info.plist").is_file() {
        return Err(io::Error::other("the update has no Contents/Info.plist"));
    }
    // The running app keeps its open files, also when they are moved
    let contents = bundle.join("Contents");
    let old = staging.join("Contents.old");
    fs::rename(&contents, &old)?;
    if let Err(error) = fs::rename(&new, &contents) {
        let _ = fs::rename(&old, &contents);
        return Err(error);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::MetadataExt;

    #[test]
    fn replaces_the_contents_and_keeps_the_bundle_folder() {
        let root = std::env::temp_dir().join(format!("hud-bundle-test-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let app = root.join("Applications/NFL Fantasy HUD.app");
        fs::create_dir_all(app.join("Contents/MacOS")).unwrap();
        fs::write(app.join("Contents/Info.plist"), "old").unwrap();
        fs::write(app.join("Contents/MacOS/NFL Fantasy HUD"), "old").unwrap();
        let folder = fs::metadata(&app).unwrap().ino();

        let built = root.join("build/NFL Fantasy HUD.app/Contents/MacOS");
        fs::create_dir_all(&built).unwrap();
        fs::write(built.join("../Info.plist"), "new").unwrap();
        fs::write(built.join("NFL Fantasy HUD"), "new").unwrap();
        let archive = root.join("NFL-Fantasy-HUD.app.tar.gz");
        let packed = Command::new("/usr/bin/tar")
            .arg("-czf")
            .arg(&archive)
            .arg("-C")
            .arg(root.join("build"))
            .arg("NFL Fantasy HUD.app")
            .status()
            .unwrap();
        assert!(packed.success());

        replace_contents(&app, &fs::read(&archive).unwrap()).unwrap();
        assert_eq!(fs::read_to_string(app.join("Contents/Info.plist")).unwrap(), "new");
        assert_eq!(fs::read_to_string(app.join("Contents/MacOS/NFL Fantasy HUD")).unwrap(), "new");
        assert_eq!(fs::metadata(&app).unwrap().ino(), folder, "the Dock knows the app by this folder");
        assert!(!app.join(".update").exists());

        assert!(replace_contents(&app, b"not an archive").is_err());
        assert_eq!(fs::read_to_string(app.join("Contents/Info.plist")).unwrap(), "new");
        assert!(!app.join(".update").exists());
        fs::remove_dir_all(&root).unwrap();
    }
}
