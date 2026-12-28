//! The saved settings. The game week isn't one of them: a week picked once would hide the live games next time.

use std::{fs, io, io::Write, path::Path};

use serde::{Deserialize, Serialize};

use crate::backend::DEFAULT_PORT;

const FILE: &str = "settings.json";

#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct Settings {
    pub platform: String,
    pub league_id: String,
    /// Kept per platform, so switching the platform doesn't forget the other league's ID
    pub sleeper_league_id: String,
    pub espn_league_id: String,
    /// Cookies of the ESPN login, only needed for private leagues. Empty: those from .env, if there are any
    pub espn_s2: String,
    pub espn_swid: String,
    pub mode: String,
    pub speed: String,
    pub screen: Option<String>,
    /// Only matters on screens that have a notch
    pub below_notch: bool,
    pub top_players_only: bool,
    pub highlights_enabled: bool,
    pub sound_enabled: bool,
    pub sound_theme: String,
    pub injuries_enabled: bool,
    pub injury_sound_enabled: bool,
    pub injury_sound_theme: String,
    /// Points a player must gain at once for a big play
    pub highlight_threshold: f64,
    /// The live standings after each slot of games
    pub standings_enabled: bool,
    pub port: u16,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            platform: "sleeper".into(),
            league_id: "1390344846723543040".into(),
            sleeper_league_id: String::new(),
            espn_league_id: String::new(),
            espn_s2: String::new(),
            espn_swid: String::new(),
            mode: "auto".into(),
            speed: "normal".into(),
            screen: None,
            below_notch: true,
            top_players_only: false,
            highlights_enabled: true,
            sound_enabled: true,
            sound_theme: "fox_horn".into(),
            injuries_enabled: true,
            injury_sound_enabled: true,
            injury_sound_theme: "whistle_blow".into(),
            highlight_threshold: 5.0,
            standings_enabled: true,
            port: DEFAULT_PORT,
        }
    }
}

impl Settings {
    pub fn load(data_dir: &Path) -> Self {
        let settings = match fs::read_to_string(data_dir.join(FILE)) {
            Ok(json) => serde_json::from_str(&json).unwrap_or_else(|error| {
                eprintln!("The settings can't be read, using the defaults: {error}");
                Self::default()
            }),
            #[cfg(target_os = "macos")]
            Err(_) => Self::from_swift_app(),
            #[cfg(not(target_os = "macos"))]
            Err(_) => Self::default(),
        };
        settings.with_league_ids()
    }

    /// The defaults, but with the same league and login
    pub fn reset(&self) -> Self {
        Self {
            platform: self.platform.clone(),
            league_id: self.league_id.clone(),
            sleeper_league_id: self.sleeper_league_id.clone(),
            espn_league_id: self.espn_league_id.clone(),
            espn_s2: self.espn_s2.clone(),
            espn_swid: self.espn_swid.clone(),
            ..Self::default()
        }
    }

    /// The backend only takes the port when it starts, and can't go back to the cookies from .env
    pub fn needs_restart(&self, old: &Self) -> bool {
        let removed = |new: &str, old: &str| new.is_empty() && !old.is_empty();
        self.port != old.port || removed(&self.espn_s2, &old.espn_s2) || removed(&self.espn_swid, &old.espn_swid)
    }

    /// The ID the active platform uses.
    pub fn active_league_id(&self) -> &str {
        if self.platform == "espn" {
            &self.espn_league_id
        } else {
            &self.sleeper_league_id
        }
    }

    /// Keeps `league_id` and the two per-platform IDs consistent, and migrates older settings
    /// that only had `league_id`. The per-platform ID of the active platform is the source of truth.
    fn with_league_ids(mut self) -> Self {
        if self.active_league_id().is_empty() {
            let id = self.league_id.clone();
            if self.platform == "espn" {
                self.espn_league_id = id;
            } else {
                self.sleeper_league_id = id;
            }
        }
        self.league_id = self.active_league_id().to_string();
        self
    }

    pub fn save(&self, data_dir: &Path) -> io::Result<()> {
        fs::create_dir_all(data_dir)?;
        // Replaced in one step, so that a crash can't leave half a file
        let temporary = data_dir.join("settings.json.tmp");
        let mut options = fs::OpenOptions::new();
        options.write(true).create(true).truncate(true);
        // Only for this user, because of the ESPN cookies. The keychain would ask for the password after every update,
        // as the app has no Apple signature. On Windows the folder is already private.
        #[cfg(unix)]
        std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
        options.open(&temporary)?.write_all(serde_json::to_string_pretty(self)?.as_bytes())?;
        fs::rename(temporary, data_dir.join(FILE))
    }

    /// The Swift app had the same bundle identifier and kept its settings in the user defaults
    #[cfg(target_os = "macos")]
    fn from_swift_app() -> Self {
        use objc2_foundation::{NSString, NSUserDefaults};

        let saved = NSUserDefaults::standardUserDefaults();
        let text = |key: &str| saved.stringForKey(&NSString::from_str(key)).map(|value| value.to_string());
        let flag = |key: &str| {
            let key = NSString::from_str(key);
            saved.objectForKey(&key).is_none() || saved.boolForKey(&key)
        };
        let default = Self::default();
        Self {
            platform: text("platform").unwrap_or(default.platform),
            league_id: text("leagueID").unwrap_or(default.league_id),
            // The Swift app kept only one league ID; with_league_ids() seeds the active platform from it
            sleeper_league_id: default.sleeper_league_id,
            espn_league_id: default.espn_league_id,
            mode: text("mode").unwrap_or(default.mode),
            speed: text("speed").unwrap_or(default.speed),
            screen: text("screenName"),
            below_notch: default.below_notch,
            top_players_only: default.top_players_only,
            highlights_enabled: flag("highlightsEnabled"),
            sound_enabled: flag("soundEnabled"),
            sound_theme: text("soundTheme").unwrap_or(default.sound_theme),
            injuries_enabled: flag("injuriesEnabled"),
            injury_sound_enabled: flag("injurySoundEnabled"),
            injury_sound_theme: text("injurySoundTheme").unwrap_or(default.injury_sound_theme),
            ..default
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn survives_saving_and_unknown_or_missing_fields() {
        let dir = std::env::temp_dir().join(format!("hud-settings-{}", std::process::id()));
        let settings = Settings {
            league_id: "42".into(),
            sleeper_league_id: "42".into(),
            sound_enabled: false,
            ..Settings::default()
        };
        settings.save(&dir).unwrap();
        assert!(Settings::load(&dir) == settings);

        fs::write(dir.join(FILE), r#"{"platform": "espn", "fromTheFuture": 1}"#).unwrap();
        let loaded = Settings::load(&dir);
        assert!(loaded.platform == "espn" && loaded.highlights_enabled);

        fs::write(dir.join(FILE), "broken").unwrap();
        assert!(Settings::load(&dir) == Settings::default().with_league_ids());
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn reset_keeps_the_league_and_the_login() {
        let settings = Settings {
            platform: "espn".into(),
            espn_league_id: "7".into(),
            espn_s2: "cookie".into(),
            port: 9000,
            sound_enabled: false,
            ..Settings::default()
        };
        let reset = settings.reset();
        assert!(reset.platform == "espn" && reset.espn_league_id == "7" && reset.espn_s2 == "cookie");
        assert!(reset.port == DEFAULT_PORT && reset.sound_enabled);
    }

    #[test]
    fn restarts_only_for_the_port_and_removed_cookies() {
        let plain = Settings::default();
        let with_cookie = Settings { espn_s2: "cookie".into(), ..Settings::default() };
        assert!(Settings { port: 9000, ..Settings::default() }.needs_restart(&plain));
        assert!(plain.needs_restart(&with_cookie));
        assert!(!with_cookie.needs_restart(&plain));
        assert!(!Settings { speed: "fast".into(), ..Settings::default() }.needs_restart(&plain));
    }

    #[cfg(unix)]
    #[test]
    fn only_the_user_can_read_the_file() {
        use std::os::unix::fs::PermissionsExt;
        let dir = std::env::temp_dir().join(format!("hud-settings-mode-{}", std::process::id()));
        Settings::default().save(&dir).unwrap();
        assert_eq!(fs::metadata(dir.join(FILE)).unwrap().permissions().mode() & 0o777, 0o600);
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn keeps_a_league_id_per_platform() {
        let dir = std::env::temp_dir().join(format!("hud-settings-ids-{}", std::process::id()));

        // Older settings only had league_id: it seeds the active platform's ID.
        fs::create_dir_all(&dir).unwrap();
        fs::write(dir.join(FILE), r#"{"platform": "espn", "leagueId": "1162468"}"#).unwrap();
        let loaded = Settings::load(&dir);
        assert!(loaded.espn_league_id == "1162468" && loaded.active_league_id() == "1162468");

        // Both IDs are kept, and league_id follows the active platform.
        let settings = Settings {
            platform: "espn".into(),
            sleeper_league_id: "999".into(),
            espn_league_id: "1162468".into(),
            ..Settings::default()
        }
        .with_league_ids();
        settings.save(&dir).unwrap();
        let loaded = Settings::load(&dir);
        assert!(loaded.sleeper_league_id == "999");
        assert!(loaded.espn_league_id == "1162468");
        assert!(loaded.league_id == "1162468");

        fs::remove_dir_all(dir).unwrap();
    }
}
