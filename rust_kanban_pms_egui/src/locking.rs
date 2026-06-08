use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

use serde::{Deserialize, Serialize};
use time::OffsetDateTime;

#[derive(Debug, Clone)]
pub struct LockHandle {
    pub lock_path: PathBuf,
    pub token: String,
    pub pid: u32,
    pub acquired_at: f64,
}

#[derive(Debug, Clone, Default)]
pub struct LockInfo {
    pub lock_path: PathBuf,
    pub exists: bool,
    pub pid: u32,
    pub host: String,
    pub acquired_at: Option<f64>,
    pub is_active: bool,
    pub is_stale: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
struct LockPayload {
    #[serde(default)]
    token: String,
    #[serde(default)]
    pid: u32,
    #[serde(default)]
    host: String,
    #[serde(default)]
    acquired_at: f64,
}

pub const DEFAULT_LOCK_STALE_AFTER: Duration = Duration::from_secs(24 * 60 * 60);

pub fn category_lock_path(category_path: &Path) -> PathBuf {
    category_path.join(".kanban.lock")
}

pub fn inspect_category_lock(category_path: &Path, stale_after: Duration) -> LockInfo {
    let lock_path = category_lock_path(category_path);
    if !lock_path.exists() {
        return LockInfo {
            lock_path,
            ..Default::default()
        };
    }
    let payload = read_lock(&lock_path).unwrap_or_default();
    let acquired_at = if payload.acquired_at > 0.0 {
        Some(payload.acquired_at)
    } else {
        None
    };
    let is_stale = acquired_at
        .map(|timestamp| now_epoch_seconds() - timestamp > stale_after.as_secs_f64())
        .unwrap_or(false);
    let is_active = payload.pid > 0 && !is_stale && is_process_running(payload.pid);
    LockInfo {
        lock_path,
        exists: true,
        pid: payload.pid,
        host: payload.host,
        acquired_at,
        is_active,
        is_stale,
    }
}

pub fn acquire_category_lock(category_path: &Path, stale_after: Duration) -> Option<LockHandle> {
    fs::create_dir_all(category_path).ok()?;
    let lock_path = category_lock_path(category_path);
    let now = now_epoch_seconds();
    if lock_path.exists() {
        let info = inspect_category_lock(category_path, stale_after);
        if info.is_active {
            return None;
        }
        let stale_suffix = format!(".stale.{}", OffsetDateTime::now_utc().unix_timestamp());
        let stale_path = lock_path.with_extension(format!("lock{}", stale_suffix));
        let _ = fs::rename(&lock_path, stale_path);
    }

    let token = format!(
        "{}-{}",
        std::process::id(),
        OffsetDateTime::now_utc().unix_timestamp_nanos()
    );
    let payload = LockPayload {
        token: token.clone(),
        pid: std::process::id(),
        host: hostname(),
        acquired_at: now,
    };
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&lock_path)
        .ok()?;
    let body = serde_json::to_vec_pretty(&payload).ok()?;
    if file.write_all(&body).is_err() {
        let _ = fs::remove_file(&lock_path);
        return None;
    }
    Some(LockHandle {
        lock_path,
        token,
        pid: payload.pid,
        acquired_at: now,
    })
}

pub fn release_category_lock(handle: &LockHandle) {
    if !handle.lock_path.exists() {
        return;
    }
    let payload = read_lock(&handle.lock_path).unwrap_or_default();
    if !payload.token.is_empty() && payload.token != handle.token {
        return;
    }
    let _ = fs::remove_file(&handle.lock_path);
}

pub fn force_remove_category_lock(category_path: &Path) -> bool {
    let lock_path = category_lock_path(category_path);
    if !lock_path.exists() {
        return false;
    }
    fs::remove_file(lock_path).is_ok()
}

fn read_lock(lock_path: &Path) -> Option<LockPayload> {
    let raw = fs::read_to_string(lock_path).ok()?;
    serde_json::from_str(&raw).ok()
}

fn now_epoch_seconds() -> f64 {
    OffsetDateTime::now_utc().unix_timestamp_nanos() as f64 / 1_000_000_000.0
}

fn hostname() -> String {
    std::env::var("COMPUTERNAME")
        .or_else(|_| std::env::var("HOSTNAME"))
        .unwrap_or_default()
}

#[cfg(windows)]
fn is_process_running(pid: u32) -> bool {
    if pid == 0 {
        return false;
    }
    let Ok(output) = Command::new("tasklist")
        .args(["/FI", &format!("PID eq {}", pid), "/NH"])
        .output()
    else {
        return false;
    };
    let stdout = String::from_utf8_lossy(&output.stdout).to_lowercase();
    !stdout.contains("no tasks are running")
        && (stdout.contains(&format!(" {}", pid)) || stdout.contains(&pid.to_string()))
}

#[cfg(unix)]
fn is_process_running(pid: u32) -> bool {
    if pid == 0 {
        return false;
    }
    Command::new("kill")
        .args(["-0", &pid.to_string()])
        .status()
        .map(|status| status.success())
        .unwrap_or(false)
}

#[cfg(not(any(windows, unix)))]
fn is_process_running(_pid: u32) -> bool {
    false
}
