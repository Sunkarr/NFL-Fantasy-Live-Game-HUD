//! The saved settings. The game week isn't one of them: a week picked once would hide the live games next time.

use std::{fs, io, path::Path};

use serde::{Deserialize, Serialize};

const FILE: &str = "settings.json";

#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct Settings {
    pub platform: String,
    pub league_id: String,
    pub mode: String,
    pub speed: String,
    pub screen: Option<String>,
    pub highlights_enabled: bool,
    pub sound_enabled: bool,
    pub sound_theme: String,
    pub injuries_enabled: bool,
    pub injury_sound_enabled: bool,
    pub injury_sound_theme: String,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            platform: "sleeper".into(),
            league_id: "1390344846723543040".into(),
            mode: "auto".into(),
            speed: "normal".into(),
            screen: None,
            highlights_enabled: true,
            sound_enabled: true,
            sound_theme: "fox_horn".into(),
            injuries_enabled: true,
            injury_sound_enabled: true,
            injury_sound_theme: "whistle_blow".into(),
        }
    }
}

impl Settings {
    pub fn load(data_dir: &Path) -> Self {
        match fs::read_to_string(data_dir.join(FILE)) {
            Ok(json) => serde_json::from_str(&json).unwrap_or_else(|error| {
                eprintln!("The settings can't be read, using the defaults: {error}");
                Self::default()
            }),
            #[cfg(target_os = "macos")]
            Err(_) => Self::from_swift_app(),
            #[cfg(not(target_os = "macos"))]
            Err(_) => Self::default(),
        }
    }

    pub fn save(&self, data_dir: &Path) -> io::Result<()> {
        fs::create_dir_all(data_dir)?;
        // Replaced in one step, so that a crash can't leave half a file
        let temporary = data_dir.join("settings.json.tmp");
        fs::write(&temporary, serde_json::to_string_pretty(self)?)?;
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
            mode: text("mode").unwrap_or(default.mode),
            speed: text("speed").unwrap_or(default.speed),
            screen: text("screenName"),
            highlights_enabled: flag("highlightsEnabled"),
            sound_enabled: flag("soundEnabled"),
            sound_theme: text("soundTheme").unwrap_or(default.sound_theme),
            injuries_enabled: flag("injuriesEnabled"),
            injury_sound_enabled: flag("injurySoundEnabled"),
            injury_sound_theme: text("injurySoundTheme").unwrap_or(default.injury_sound_theme),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn survives_saving_and_unknown_or_missing_fields() {
        let dir = std::env::temp_dir().join(format!("hud-settings-{}", std::process::id()));
        let settings = Settings { league_id: "42".into(), sound_enabled: false, ..Settings::default() };
        settings.save(&dir).unwrap();
        assert!(Settings::load(&dir) == settings);

        fs::write(dir.join(FILE), r#"{"platform": "espn", "fromTheFuture": 1}"#).unwrap();
        let loaded = Settings::load(&dir);
        assert!(loaded.platform == "espn" && loaded.highlights_enabled);

        fs::write(dir.join(FILE), "broken").unwrap();
        assert!(Settings::load(&dir) == Settings::default());
        fs::remove_dir_all(dir).unwrap();
    }
}
