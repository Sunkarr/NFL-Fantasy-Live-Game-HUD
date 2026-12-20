//! Starts the Python backend, or uses one that is already running.

use std::{
    env, fs,
    io::{self, Read, Write},
    net::{SocketAddr, TcpStream},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    thread,
    time::{Duration, Instant},
};

/// The first start downloads the player list
const START_TIMEOUT: Duration = Duration::from_secs(60);

/// PORT is only meant for development, so that the prototype can run next to the Mac app
pub fn port() -> u16 {
    env::var("PORT").ok().and_then(|p| p.parse().ok()).unwrap_or(8080)
}

pub fn url(path: &str) -> String {
    format!("http://127.0.0.1:{}{path}", port())
}

pub fn is_healthy() -> bool {
    let request = || -> io::Result<String> {
        let timeout = Duration::from_secs(1);
        let mut stream = TcpStream::connect_timeout(&SocketAddr::from(([127, 0, 0, 1], port())), timeout)?;
        stream.set_read_timeout(Some(timeout))?;
        stream.write_all(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")?;
        let mut response = String::new();
        stream.read_to_string(&mut response)?;
        Ok(response)
    };
    request().is_ok_and(|r| r.starts_with("HTTP/1.1 200") && r.contains("\"engine\":\"running\""))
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
    let log = fs::File::create(data_dir.join("backend.log"))?;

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
            return Err("backend exited, see backend.log");
        }
        if is_healthy() {
            return Ok(());
        }
        thread::sleep(Duration::from_millis(200));
    }
    Err("backend did not answer in time, see backend.log")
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
