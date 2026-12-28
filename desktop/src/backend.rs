//! Starts the Python backend, or uses one that is already running.

use std::{
    env, fs,
    io::{self, Read, Write},
    net::{SocketAddr, TcpListener, TcpStream},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::atomic::{AtomicU16, Ordering::Relaxed},
    thread,
    time::{Duration, Instant},
};

pub const LOG: &str = "backend.log";

/// The first start downloads the player list
const START_TIMEOUT: Duration = Duration::from_secs(60);

pub const DEFAULT_PORT: u16 = 8080;

/// The port from the settings, as of the last start
static PORT: AtomicU16 = AtomicU16::new(DEFAULT_PORT);

pub fn set_port(port: u16) {
    PORT.store(port, Relaxed);
}

/// The variable PORT is only meant for development, to run next to the installed app. It wins over the settings.
pub fn port() -> u16 {
    env::var("PORT").ok().and_then(|p| p.parse().ok()).unwrap_or_else(|| PORT.load(Relaxed))
}

/// Another program can use the port already, which the log would only show as a crash of the backend
pub fn check_port() -> Result<(), String> {
    TcpListener::bind(("127.0.0.1", port()))
        .map(drop)
        .map_err(|_| format!("Port {} isn't available. Choose another one in the Advanced tab.", port()))
}

pub fn url(path: &str) -> String {
    format!("http://127.0.0.1:{}{path}", port())
}

fn request(method: &str, path: &str, body: &str, timeout: Duration) -> io::Result<String> {
    let mut stream = TcpStream::connect_timeout(&SocketAddr::from(([127, 0, 0, 1], port())), Duration::from_secs(1))?;
    stream.set_read_timeout(Some(timeout))?;
    write!(
        stream,
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\
         Content-Type: application/json\r\nContent-Length: {}\r\n\r\n{body}",
        body.len()
    )?;
    let mut response = String::new();
    stream.read_to_string(&mut response)?;
    if response.starts_with("HTTP/1.1 200") {
        Ok(response)
    } else {
        Err(io::Error::other(response.lines().next().unwrap_or("no answer").to_owned()))
    }
}

pub fn is_healthy() -> bool {
    request("GET", "/health", "", Duration::from_secs(1)).is_ok_and(|r| r.contains("\"engine\":\"running\""))
}

/// Some settings make the backend load the league again before it answers
pub fn post(path: &str, body: &serde_json::Value) -> io::Result<()> {
    request("POST", path, &body.to_string(), Duration::from_secs(60)).map(drop)
}

/// Python and the directory with main.py: in the Mac app, next to the executable on Windows, or in the repository
fn locate() -> io::Result<(PathBuf, PathBuf)> {
    let (bundled, venv) = if cfg!(windows) {
        ("python/python.exe", ".venv/Scripts/python.exe")
    } else {
        ("python/bin/python3", ".venv/bin/python")
    };
    let exe = env::current_exe()?;
    let exe_dir = exe.parent().unwrap_or(Path::new("."));
    let resources = if cfg!(target_os = "macos") { exe_dir.join("../Resources") } else { exe_dir.to_path_buf() };
    let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    [(resources.join(bundled), resources.join("backend")), (repo.join(venv), repo)]
        .into_iter()
        .find(|(python, dir)| python.exists() && dir.join("main.py").exists())
        .ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "no Python runtime with the backend found"))
}

pub fn start(data_dir: &Path) -> io::Result<Child> {
    let (python, dir) = locate()?;
    fs::create_dir_all(data_dir)?;
    let log = fs::File::create(data_dir.join(LOG))?;

    let mut command = Command::new(python);
    command
        // -E -s: ignore Python settings and packages of the user, -B: write no bytecode, utf8: the log has emojis
        .args(["-E", "-s", "-B", "-u", "-X", "utf8", "main.py"])
        .current_dir(dir)
        .env("HOST", "127.0.0.1")
        .env("PORT", port().to_string())
        .env("HUD_DATA_DIR", data_dir)
        // The backend stops when its stdin closes, so it can't outlive the app
        .env("HUD_EXIT_WITH_PARENT", "1")
        .stdin(Stdio::piped())
        .stdout(log.try_clone()?)
        .stderr(log);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    command.spawn()
}

/// `exited` tells whether the started process is gone, so that a crash is reported right away
pub fn wait_until_healthy(mut exited: impl FnMut() -> bool) -> Result<(), &'static str> {
    let start = Instant::now();
    while start.elapsed() < START_TIMEOUT {
        if exited() {
            return Err("The backend has stopped. View Logs shows why.");
        }
        if is_healthy() {
            return Ok(());
        }
        thread::sleep(Duration::from_millis(200));
    }
    Err("The backend doesn't answer. View Logs shows why.")
}

pub fn stop(mut child: Child) {
    drop(child.stdin.take());
    let deadline = Instant::now() + Duration::from_secs(4);
    while Instant::now() < deadline {
        if !matches!(child.try_wait(), Ok(None)) {
            return;
        }
        thread::sleep(Duration::from_millis(50));
    }
    let _ = child.kill();
    let _ = child.wait();
}
