//! Which school the app talks to, and what the window may open.
//!
//! The desktop app is a shell around the school's own web app (ADR-0023). Its one rule is
//! that the window only ever shows the school origin the person chose, or the app's own
//! local pages. Any other web link opens in the system browser, and anything that is not a
//! web link (file:, javascript:, data:, custom schemes) is refused.

use url::{Host, Url};

/// Why an address typed on the setup screen was not accepted.
#[derive(Debug, PartialEq, Eq)]
pub enum OriginError {
    Empty,
    NotAUrl,
    /// Only https, or http to this computer (for a school server running locally).
    InsecureScheme,
    /// user:password@host would put a secret in settings and logs.
    HasCredentials,
    NoHost,
}

impl std::fmt::Display for OriginError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        let text = match self {
            OriginError::Empty => "empty",
            OriginError::NotAUrl => "not_a_url",
            OriginError::InsecureScheme => "insecure_scheme",
            OriginError::HasCredentials => "has_credentials",
            OriginError::NoHost => "no_host",
        };
        f.write_str(text)
    }
}

fn is_loopback(host: &Host<&str>) -> bool {
    match host {
        Host::Domain(d) => d.eq_ignore_ascii_case("localhost"),
        Host::Ipv4(ip) => ip.is_loopback(),
        Host::Ipv6(ip) => ip.is_loopback(),
    }
}

/// Turns what the person typed into the school's origin, such as `https://school.example`.
/// A missing scheme means https. The path, query and fragment are dropped, because the app
/// always starts at the school's home page.
pub fn normalize_server(input: &str) -> Result<Url, OriginError> {
    let trimmed = input.trim();
    if trimmed.is_empty() {
        return Err(OriginError::Empty);
    }
    let with_scheme = if trimmed.contains("://") {
        trimmed.to_string()
    } else {
        format!("https://{trimmed}")
    };
    let parsed = Url::parse(&with_scheme).map_err(|_| OriginError::NotAUrl)?;
    if !matches!(parsed.scheme(), "https" | "http") {
        return Err(OriginError::InsecureScheme);
    }
    if !parsed.username().is_empty() || parsed.password().is_some() {
        return Err(OriginError::HasCredentials);
    }
    let host = parsed.host().ok_or(OriginError::NoHost)?;
    if parsed.scheme() == "http" && !is_loopback(&host) {
        return Err(OriginError::InsecureScheme);
    }
    let origin = parsed.origin().ascii_serialization();
    Url::parse(&format!("{origin}/")).map_err(|_| OriginError::NotAUrl)
}

/// What the window does with an address it is asked to show.
#[derive(Debug, PartialEq, Eq)]
pub enum Navigation {
    /// The school itself, or the app's own pages: show it here.
    Allow,
    /// Some other web page: open it in the system browser instead.
    External,
    /// Not a web page at all: do nothing.
    Block,
}

/// The app's own bundled pages. Tauri serves them as `tauri://localhost` on macOS and Linux
/// and as `http(s)://tauri.localhost` on Windows.
fn is_app_page(url: &Url) -> bool {
    match url.scheme() {
        "tauri" => url.host_str() == Some("localhost"),
        "http" | "https" => url.host_str() == Some("tauri.localhost"),
        _ => false,
    }
}

pub fn decide(target: &Url, school: Option<&Url>) -> Navigation {
    if is_app_page(target) {
        return Navigation::Allow;
    }
    match target.scheme() {
        "http" | "https" => {
            // user:password@ in a link is a phishing trick, whatever the host.
            if !target.username().is_empty() || target.password().is_some() {
                return Navigation::Block;
            }
            if let Some(school) = school {
                if target.origin() == school.origin() {
                    return Navigation::Allow;
                }
            }
            Navigation::External
        }
        "mailto" | "tel" => Navigation::External,
        // about:blank is what a webview loads while it starts; it shows nothing.
        "about" if target.as_str() == "about:blank" => Navigation::Allow,
        _ => Navigation::Block,
    }
}

/// An address safe to write to the log: origin and path only, since a query can carry a
/// sign-in code or a student's search.
pub fn for_log(url: &Url) -> String {
    match url.scheme() {
        "http" | "https" | "tauri" => {
            format!("{}{}", url.origin().ascii_serialization(), url.path())
        }
        other => format!("{other}:…"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn u(s: &str) -> Url {
        Url::parse(s).unwrap()
    }

    #[test]
    fn adds_https_and_drops_the_path() {
        assert_eq!(
            normalize_server("  school.example/login?next=/x#top ")
                .unwrap()
                .as_str(),
            "https://school.example/"
        );
        assert_eq!(
            normalize_server("https://School.Example:8443/")
                .unwrap()
                .as_str(),
            "https://school.example:8443/"
        );
    }

    #[test]
    fn refuses_plain_http_except_to_this_computer() {
        assert_eq!(
            normalize_server("http://school.example"),
            Err(OriginError::InsecureScheme)
        );
        assert_eq!(
            normalize_server("http://localhost:3000").unwrap().as_str(),
            "http://localhost:3000/"
        );
        assert_eq!(
            normalize_server("http://127.0.0.1:3000").unwrap().as_str(),
            "http://127.0.0.1:3000/"
        );
        assert_eq!(
            normalize_server("http://[::1]:3000").unwrap().as_str(),
            "http://[::1]:3000/"
        );
        // A name that only starts like localhost is someone else's server.
        assert_eq!(
            normalize_server("http://localhost.evil.example"),
            Err(OriginError::InsecureScheme)
        );
    }

    #[test]
    fn refuses_other_schemes_credentials_and_junk() {
        assert_eq!(normalize_server(""), Err(OriginError::Empty));
        assert_eq!(normalize_server("   "), Err(OriginError::Empty));
        assert_eq!(
            normalize_server("ftp://school.example"),
            Err(OriginError::InsecureScheme)
        );
        assert_eq!(
            normalize_server("file:///etc/passwd"),
            Err(OriginError::InsecureScheme)
        );
        assert_eq!(
            normalize_server("javascript://school.example/%0aalert(1)"),
            Err(OriginError::InsecureScheme)
        );
        assert_eq!(
            normalize_server("https://admin:pw@school.example"),
            Err(OriginError::HasCredentials)
        );
        assert_eq!(normalize_server("https://"), Err(OriginError::NotAUrl));
        assert_eq!(
            normalize_server("https://exa mple.com"),
            Err(OriginError::NotAUrl)
        );
    }

    #[test]
    fn shows_only_the_school_and_the_app_pages() {
        let school = u("https://school.example/");
        let s = Some(&school);
        assert_eq!(
            decide(&u("https://school.example/t/abc/exams"), s),
            Navigation::Allow
        );
        assert_eq!(
            decide(&u("tauri://localhost/index.html"), s),
            Navigation::Allow
        );
        assert_eq!(
            decide(&u("https://tauri.localhost/index.html"), s),
            Navigation::Allow
        );
        assert_eq!(decide(&u("about:blank"), s), Navigation::Allow);
        // Same host, other port or scheme: another origin.
        assert_eq!(
            decide(&u("https://school.example:444/"), s),
            Navigation::External
        );
        assert_eq!(
            decide(&u("http://school.example/"), s),
            Navigation::External
        );
        // Subdomains and look-alikes are other sites.
        assert_eq!(
            decide(&u("https://evil.school.example/"), s),
            Navigation::External
        );
        assert_eq!(
            decide(&u("https://school.example.evil.test/"), s),
            Navigation::External
        );
        assert_eq!(
            decide(&u("https://docs.example.org/help"), s),
            Navigation::External
        );
        assert_eq!(
            decide(&u("mailto:office@school.example"), s),
            Navigation::External
        );
    }

    #[test]
    fn blocks_everything_that_is_not_a_web_page() {
        let school = u("https://school.example/");
        let s = Some(&school);
        for bad in [
            "file:///etc/passwd",
            "javascript:alert(1)",
            "data:text/html,<script>alert(1)</script>",
            "about:srcdoc",
            "vbscript:x",
            "ms-settings:privacy",
            "tauri://evil/index.html",
            "https://user:pw@school.example.evil.test/",
            "https://user:pw@school.example/",
        ] {
            assert_eq!(decide(&u(bad), s), Navigation::Block, "{bad}");
        }
    }

    #[test]
    fn before_setup_only_app_pages_stay_in_the_window() {
        assert_eq!(decide(&u("tauri://localhost/"), None), Navigation::Allow);
        assert_eq!(
            decide(&u("https://school.example/"), None),
            Navigation::External
        );
    }

    #[test]
    fn log_lines_never_carry_a_query() {
        assert_eq!(
            for_log(&u("https://school.example/login?code=123456#x")),
            "https://school.example/login"
        );
        assert_eq!(for_log(&u("data:text/html,secret")), "data:…");
    }
}
