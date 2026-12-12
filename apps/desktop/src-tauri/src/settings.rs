//! The one thing the desktop app remembers itself: which school it opens.
//!
//! The sign-in lives in the webview's own cookie store, inside the platform's per-user app
//! data folder, exactly as it does in a browser profile. This file holds no secret.

use serde::{Deserialize, Serialize};
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use url::Url;

use crate::origin::normalize_server;

#[derive(Debug, Default, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Settings {
    /// The school's origin, always normalised (https, no path).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub server: Option<String>,
}

impl Settings {
    /// The saved school, if it still passes today's rules. A hand-edited or older file with an
    /// address the app would now refuse counts as no school, so the setup screen shows.
    pub fn school(&self) -> Option<Url> {
        self.server
            .as_deref()
            .and_then(|s| normalize_server(s).ok())
    }
}

pub fn path_in(dir: &Path) -> PathBuf {
    dir.join("settings.json")
}

/// A missing or unreadable file means "not set up yet", never a crash.
pub fn load(dir: &Path) -> Settings {
    fs::read_to_string(path_in(dir))
        .ok()
        .and_then(|text| serde_json::from_str(&text).ok())
        .unwrap_or_default()
}

/// Writes through a temporary file and a rename, so a crash mid-write never leaves half a file.
pub fn save(dir: &Path, settings: &Settings) -> std::io::Result<()> {
    fs::create_dir_all(dir)?;
    let target = path_in(dir);
    let tmp = dir.join("settings.json.tmp");
    {
        let mut file = fs::File::create(&tmp)?;
        file.write_all(serde_json::to_string_pretty(settings)?.as_bytes())?;
        file.sync_all()?;
    }
    fs::rename(tmp, target)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn round_trips_and_starts_empty() {
        let dir = tempfile::tempdir().unwrap();
        assert_eq!(load(dir.path()), Settings::default());
        let s = Settings {
            server: Some("https://school.example/".into()),
        };
        save(dir.path(), &s).unwrap();
        assert_eq!(load(dir.path()), s);
        assert_eq!(s.school().unwrap().as_str(), "https://school.example/");
        assert!(!dir.path().join("settings.json.tmp").exists());
    }

    #[test]
    fn a_broken_or_unsafe_file_means_not_set_up() {
        let dir = tempfile::tempdir().unwrap();
        fs::write(path_in(dir.path()), "{not json").unwrap();
        assert_eq!(load(dir.path()), Settings::default());
        fs::write(path_in(dir.path()), r#"{"server":"http://school.example"}"#).unwrap();
        assert_eq!(load(dir.path()).school(), None);
    }
}
