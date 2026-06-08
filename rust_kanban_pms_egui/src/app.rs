use std::cell::RefCell;
use std::cmp::Reverse;
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::OnceLock;
use std::thread;
use std::time::{Duration, Instant};

use anyhow::{anyhow, Result};
use arboard::Clipboard;
use eframe::egui::{
    self, Color32, FontFamily, FontId, Id, Key, KeyboardShortcut, Modifiers, RichText, ScrollArea,
    Stroke, TextEdit, TextStyle,
};
use egui_extras::install_image_loaders;
use image::RgbaImage;
use regex::Regex;
use rfd::FileDialog;
use time::{Date, Month, OffsetDateTime};

use crate::import_export::{
    export_board_to_file, export_category_to_file, import_boards_from_file,
};
use crate::locking::{
    acquire_category_lock, force_remove_category_lock, inspect_category_lock,
    release_category_lock, LockHandle, LockInfo, DEFAULT_LOCK_STALE_AFTER,
};
use crate::model::{
    generate_board_id, generate_column_id, generate_task_id, now_iso, unique_board_name, Board,
    Column, Task, WorkspaceState, ARCHIVED_CATEGORY_NAME,
};
use crate::storage::{
    asset_root_for_workspace, create_backup, load_settings, load_workspace, normalize_settings,
    resolve_store_paths, save_category, save_settings, CategoryBoardSortPreference,
    RustAppSettings, StorePaths, BOARD_SORT_MODE_IN_PROGRESS, BOARD_SORT_MODE_MANUAL,
    BOARD_SORT_MODE_SELECTED_COLUMN, BOARD_SORT_MODE_TODO,
};
use crate::theme::{
    apply_theme, badge_frame, blend_colors, board_frame, menu_row_frame, panel_frame,
    sidebar_frame, surface_frame, task_action_frame, task_card_frame, task_content_frame,
    title_bar_frame, toolbar_row_frame, COLUMN_ACCENTS, MATTE_THEME, STYLE_PRESET_NAMES,
    THEME_NAMES,
};

const SEARCH_FIELD_ID: &str = "toolbar_search";
const UNDO_DELETE_WINDOW: Duration = Duration::from_secs(12);
const DEFAULT_AUTO_SAVE_DEBOUNCE: Duration = Duration::from_millis(250);
const IMAGE_ACTION_BUTTON_WIDTH: f32 = 52.0;
const DEFAULT_BOARD_ESTIMATED_HEIGHT: f32 = 280.0;
const BOARD_CARD_VERTICAL_SPACING: f32 = 8.0;
const BOARD_VIEWPORT_OVERSCAN: usize = 2;

#[derive(Debug, Clone)]
pub struct RuntimeConfig {
    pub app_dir_override: Option<PathBuf>,
    pub workspace_override: Option<PathBuf>,
    pub backup_dir_override: Option<PathBuf>,
}

#[derive(Debug, Clone)]
pub struct BenchmarkConfig {
    pub category: String,
    pub board_name: String,
    pub output_path: PathBuf,
}

#[derive(Debug, Clone)]
struct BenchmarkState {
    started_at: Instant,
    config: BenchmarkConfig,
    window_shown_ms: Option<u128>,
    board_ready_ms: Option<u128>,
    complete: bool,
}

#[derive(Debug, Clone, Copy, Default)]
struct BoardSummary {
    total: usize,
    done: usize,
    blocked: usize,
}

#[derive(Debug, Clone, Default)]
struct BoardRenderOutcome {
    updated_board: Option<Board>,
    duplicate: bool,
    delete: bool,
    archive_toggle: bool,
    move_target: Option<String>,
    move_up: bool,
    move_down: bool,
    save_template: bool,
    rendered_height: f32,
}

#[derive(Debug, Clone)]
struct TaskDragPayload {
    board_id: String,
    source_column_id: String,
    task_id: String,
}

#[derive(Debug, Clone, Default)]
struct UiTimingStats {
    samples: u64,
    total_us: u128,
    max_us: u128,
}

impl UiTimingStats {
    fn record(&mut self, started_at: Instant) {
        let elapsed = started_at.elapsed().as_micros();
        self.samples += 1;
        self.total_us += elapsed;
        self.max_us = self.max_us.max(elapsed);
    }

    fn average_ms(&self) -> f64 {
        if self.samples == 0 {
            0.0
        } else {
            (self.total_us as f64 / self.samples as f64) / 1000.0
        }
    }

    fn max_ms(&self) -> f64 {
        self.max_us as f64 / 1000.0
    }
}

#[derive(Debug, Clone, Default)]
struct UiLoopProfile {
    workspace_load_ms: Option<u128>,
    update: UiTimingStats,
    background_jobs: UiTimingStats,
    categories_panel: UiTimingStats,
    board_workspace: UiTimingStats,
    save_dispatch_count: u64,
    save_success_count: u64,
    save_failure_count: u64,
    load_failure_count: u64,
}

#[derive(Debug, Clone, PartialEq)]
struct AppliedAppearanceState {
    theme_name: String,
    style_preset: String,
    menu_scale: f32,
}

#[derive(Debug, Clone)]
enum MarkdownRenderBlock {
    Spacer,
    CodeBlock(String),
    Image { alt_text: String, uri: String },
    Heading { level: u8, text: String },
    Checkbox { checked: bool, text: String },
    Bullet(String),
    Quote(String),
    Paragraph(String),
}

#[derive(Debug, Clone, Default)]
struct TaskRenderCache {
    text: String,
    tags: Vec<String>,
    priority: String,
    due: String,
    searchable_text: String,
    due_date: Option<Date>,
    due_label: Option<String>,
    markdown_blocks: Vec<MarkdownRenderBlock>,
}

impl TaskRenderCache {
    fn matches_task(&self, task: &Task) -> bool {
        self.text == task.text
            && self.tags == task.tags
            && self.priority == task.priority
            && self.due == task.due
    }

    fn rebuild(task: &Task, workspace_root: &Path) -> Self {
        let due_text = task.due.trim().to_string();
        let due_date = KanbanRustApp::parse_due_date(&due_text);
        let due_label = due_date.map(|date| {
            format!(
                "{:02} {} {}",
                date.day(),
                KanbanRustApp::month_short(date.month()),
                date.year()
            )
        });
        Self {
            text: task.text.clone(),
            tags: task.tags.clone(),
            priority: task.priority.clone(),
            due: task.due.clone(),
            searchable_text: KanbanRustApp::build_task_searchable_text(task),
            due_date,
            due_label,
            markdown_blocks: KanbanRustApp::parse_markdown_render_blocks(
                workspace_root,
                &task.text,
            ),
        }
    }
}

#[derive(Debug, Clone)]
struct FilterState {
    query: String,
    query_active: bool,
    priority_filter: String,
    due_filter: String,
    show_archived_tasks: bool,
    today: Date,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct BoardFilterSignature {
    query: String,
    priority_filter: String,
    due_filter: String,
    show_archived_tasks: bool,
    data_revision: u64,
}

#[derive(Debug, Clone, Default)]
struct CachedBoardFilter {
    signature: Option<BoardFilterSignature>,
    matches: bool,
    board_title_matches: bool,
    column_query_matches: BTreeSet<usize>,
    visible_column_indices: Vec<usize>,
    visible_task_ids: BTreeSet<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct BoardOrderSignature {
    filter: BoardFilterSignature,
    sort_mode: String,
    selected_column_name: String,
}

#[derive(Debug, Clone, Default)]
struct CachedBoardOrder {
    signature: Option<BoardOrderSignature>,
    board_indices: Vec<usize>,
}

#[derive(Debug)]
struct WorkspaceLoadState {
    generation: u64,
    started_at: Instant,
    receiver: Receiver<WorkspaceLoadResult>,
}

#[derive(Debug)]
struct WorkspaceLoadResult {
    generation: u64,
    workspace: std::result::Result<WorkspaceState, String>,
}

#[derive(Debug, Clone)]
struct CategoryPersistSnapshot {
    name: String,
    boards: Vec<Board>,
}

#[derive(Debug, Clone)]
struct PersistRequest {
    workspace_generation: u64,
    revision: u64,
    workspace_root: PathBuf,
    store_paths: StorePaths,
    settings: RustAppSettings,
    categories: Vec<CategoryPersistSnapshot>,
}

#[derive(Debug)]
struct PersistResult {
    workspace_generation: u64,
    revision: u64,
    result: std::result::Result<(), String>,
}

#[derive(Debug)]
struct SaveWorker {
    sender: Sender<PersistRequest>,
    receiver: Receiver<PersistResult>,
}

#[derive(Debug)]
struct PendingSave {
    due_at: Instant,
    categories: BTreeSet<String>,
}

#[derive(Debug, Clone)]
enum PendingConfirmation {
    DeleteCategory {
        category_name: String,
    },
    DeleteBoard {
        board_id: String,
        board_name: String,
    },
}

#[derive(Debug, Clone)]
struct DeletedTaskUndo {
    category_name: String,
    board_id: String,
    column_id: String,
    task: Task,
    index: usize,
    expires_at: Instant,
    message: String,
}

pub struct KanbanRustApp {
    runtime: RuntimeConfig,
    store_paths: StorePaths,
    settings: RustAppSettings,
    workspace: WorkspaceState,
    workspace_load: Option<WorkspaceLoadState>,
    next_workspace_load_generation: u64,
    pending_import: Option<(PathBuf, String)>,
    save_worker: SaveWorker,
    pending_save: Option<PendingSave>,
    active_workspace_generation: u64,
    latest_save_revision: u64,
    status_message: String,
    status_error: bool,
    save_status: String,
    backup_status: String,
    selected_category: String,
    selected_board_id: String,
    new_category_name: String,
    new_board_name: String,
    new_column_name: String,
    show_settings_window: bool,
    show_lock_window: bool,
    lock_window_category: String,
    search_query: String,
    priority_filter: String,
    due_filter: String,
    show_archived_tasks: bool,
    collapsed_boards: BTreeSet<String>,
    expanded_tasks: BTreeSet<String>,
    board_move_targets: BTreeMap<String, String>,
    task_render_cache: RefCell<BTreeMap<String, TaskRenderCache>>,
    board_filter_cache: RefCell<BTreeMap<String, CachedBoardFilter>>,
    board_summary_cache: RefCell<BTreeMap<String, (u64, BoardSummary)>>,
    board_order_cache: RefCell<BTreeMap<String, CachedBoardOrder>>,
    board_height_cache: BTreeMap<String, f32>,
    applied_appearance: Option<AppliedAppearanceState>,
    workspace_data_revision: u64,
    save_failed: bool,
    pending_confirmation: Option<PendingConfirmation>,
    deleted_task_undo: Option<DeletedTaskUndo>,
    last_auto_backup_at: Instant,
    ui_profile: UiLoopProfile,
    benchmark: Option<BenchmarkState>,
}

impl KanbanRustApp {
    pub fn new(
        cc: &eframe::CreationContext<'_>,
        runtime: RuntimeConfig,
        import_file: Option<PathBuf>,
        import_target_category: Option<String>,
        benchmark: Option<BenchmarkConfig>,
    ) -> Self {
        install_image_loaders(&cc.egui_ctx);
        let store_paths = resolve_store_paths(runtime.app_dir_override.clone());
        let mut settings = load_settings(&store_paths).unwrap_or_default();
        if let Some(workspace_override) = runtime.workspace_override.clone() {
            settings.workspace_dir = workspace_override.to_string_lossy().to_string();
        }
        if let Some(backup_override) = runtime.backup_dir_override.clone() {
            settings.backup_dir = backup_override.to_string_lossy().to_string();
        }
        normalize_settings(&mut settings);
        let mut app = Self {
            runtime,
            store_paths,
            selected_category: settings.selected_category.clone(),
            selected_board_id: settings.selected_board_id.clone(),
            settings,
            workspace: WorkspaceState::default(),
            workspace_load: None,
            next_workspace_load_generation: 0,
            pending_import: None,
            save_worker: Self::spawn_save_worker(),
            pending_save: None,
            active_workspace_generation: 0,
            latest_save_revision: 0,
            status_message: String::from("Idle"),
            status_error: false,
            save_status: String::from("Idle"),
            backup_status: String::from("Backup pending"),
            new_category_name: String::new(),
            new_board_name: String::new(),
            new_column_name: String::from("New Column"),
            show_settings_window: false,
            show_lock_window: false,
            lock_window_category: String::new(),
            search_query: String::new(),
            priority_filter: String::new(),
            due_filter: String::new(),
            show_archived_tasks: false,
            collapsed_boards: BTreeSet::new(),
            expanded_tasks: BTreeSet::new(),
            board_move_targets: BTreeMap::new(),
            task_render_cache: RefCell::new(BTreeMap::new()),
            board_filter_cache: RefCell::new(BTreeMap::new()),
            board_summary_cache: RefCell::new(BTreeMap::new()),
            board_order_cache: RefCell::new(BTreeMap::new()),
            board_height_cache: BTreeMap::new(),
            applied_appearance: None,
            workspace_data_revision: 0,
            save_failed: false,
            pending_confirmation: None,
            deleted_task_undo: None,
            last_auto_backup_at: Instant::now(),
            ui_profile: UiLoopProfile::default(),
            benchmark: benchmark.map(|config| BenchmarkState {
                started_at: Instant::now(),
                config,
                window_shown_ms: None,
                board_ready_ms: None,
                complete: false,
            }),
        };
        app.sync_appearance_if_needed(&cc.egui_ctx);
        if let Some(file_path) = import_file {
            let target_category =
                import_target_category.unwrap_or_else(|| app.selected_category.clone());
            app.pending_import = Some((file_path, target_category));
        }
        app.start_workspace_load("Loading workspace...");
        app
    }

    fn workspace_root(&self) -> PathBuf {
        PathBuf::from(&self.settings.workspace_dir)
    }

    fn backup_root(&self) -> PathBuf {
        PathBuf::from(&self.settings.backup_dir)
    }

    fn category_path(&self, category_name: &str) -> PathBuf {
        self.workspace_root().join(category_name.trim())
    }

    fn category_lock_info(&self, category_name: &str) -> LockInfo {
        inspect_category_lock(&self.category_path(category_name), DEFAULT_LOCK_STALE_AFTER)
    }

    fn selected_category_lock_info(&self) -> LockInfo {
        self.category_lock_info(&self.selected_category)
    }

    fn selected_category_read_only(&self) -> bool {
        let info = self.selected_category_lock_info();
        info.exists && info.is_active
    }

    fn open_lock_window_for(&mut self, category_name: impl Into<String>) {
        self.lock_window_category = category_name.into();
        self.show_lock_window = true;
    }

    fn format_lock_timestamp(timestamp: Option<f64>) -> String {
        let Some(value) = timestamp else {
            return String::from("Unknown");
        };
        let Ok(datetime) =
            OffsetDateTime::from_unix_timestamp_nanos((value * 1_000_000_000.0) as i128)
        else {
            return String::from("Unknown");
        };
        datetime
            .format(&time::macros::format_description!(
                "[year]-[month]-[day] [hour]:[minute]:[second] UTC"
            ))
            .unwrap_or_else(|_| String::from("Unknown"))
    }

    fn describe_lock_assessment(lock_info: &LockInfo) -> &'static str {
        if !lock_info.exists {
            "No lock file present"
        } else if lock_info.is_active {
            "Active lock owner is still running"
        } else if lock_info.is_stale {
            "Lock is stale"
        } else if lock_info.pid > 0 {
            "Recorded lock owner is not running"
        } else {
            "Lock metadata is incomplete"
        }
    }

    fn lock_details_text(&self, category_name: &str, lock_info: &LockInfo) -> String {
        [
            format!("Category: {}", category_name),
            format!(
                "Category path: {}",
                self.category_path(category_name).display()
            ),
            format!("Lock path: {}", lock_info.lock_path.display()),
            format!(
                "Owner PID: {}",
                if lock_info.pid > 0 {
                    lock_info.pid.to_string()
                } else {
                    String::from("Unknown")
                }
            ),
            format!(
                "Owner host: {}",
                if lock_info.host.trim().is_empty() {
                    String::from("Unknown")
                } else {
                    lock_info.host.clone()
                }
            ),
            format!(
                "Acquired at: {}",
                Self::format_lock_timestamp(lock_info.acquired_at)
            ),
            format!("Assessment: {}", Self::describe_lock_assessment(lock_info)),
        ]
        .join("\n")
    }

    fn try_acquire_lock_from_ui(&mut self, category_name: &str) {
        let category_path = self.category_path(category_name);
        let Some(handle) = acquire_category_lock(&category_path, DEFAULT_LOCK_STALE_AFTER) else {
            self.note_saved("Read-only lock active");
            self.set_status(
                format!("Lock is still active for category \"{}\"", category_name),
                true,
            );
            return;
        };
        release_category_lock(&handle);
        self.note_saved("Lock available");
        self.set_status(format!("Category \"{}\" is writable", category_name), false);
    }

    fn force_unlock_from_ui(&mut self, category_name: &str) {
        let category_path = self.category_path(category_name);
        if force_remove_category_lock(&category_path) {
            self.note_saved("Lock removed");
            self.set_status(
                format!("Removed lock file for category \"{}\"", category_name),
                false,
            );
        } else {
            self.note_saved("Lock remove failed");
            self.set_status(
                format!(
                    "No removable lock file found for category \"{}\"",
                    category_name
                ),
                true,
            );
        }
    }

    fn current_applied_appearance(&self) -> AppliedAppearanceState {
        AppliedAppearanceState {
            theme_name: self.settings.theme_name.clone(),
            style_preset: self.settings.style_preset.clone(),
            menu_scale: self.settings.menu_scale,
        }
    }

    fn sync_appearance_if_needed(&mut self, ctx: &egui::Context) {
        let appearance = self.current_applied_appearance();
        if self.applied_appearance.as_ref() == Some(&appearance) {
            return;
        }
        apply_theme(ctx, &appearance.theme_name, &appearance.style_preset);
        ctx.set_zoom_factor(appearance.menu_scale);
        self.applied_appearance = Some(appearance);
    }

    fn apply_appearance_settings(&mut self, ctx: &egui::Context) {
        normalize_settings(&mut self.settings);
        self.applied_appearance = None;
        self.sync_appearance_if_needed(ctx);
        self.queue_settings_save(false);
    }

    fn format_appearance_label(value: &str) -> String {
        let mut parts = Vec::new();
        for segment in value.split('_') {
            if segment.is_empty() {
                continue;
            }
            let mut chars = segment.chars();
            let Some(first) = chars.next() else {
                continue;
            };
            parts.push(format!(
                "{}{}",
                first.to_ascii_uppercase(),
                chars.as_str().to_ascii_lowercase()
            ));
        }
        if parts.is_empty() {
            String::from("Default")
        } else {
            parts.join(" ")
        }
    }

    fn ensure_categories_writable(
        &mut self,
        category_names: impl IntoIterator<Item = String>,
        action_name: &str,
    ) -> bool {
        for category_name in category_names {
            let info = self.category_lock_info(&category_name);
            if info.exists && info.is_active {
                self.note_saved("Read-only lock active");
                self.set_status(
                    format!(
                        "Target category \"{}\" is read-only and blocks {}",
                        category_name, action_name
                    ),
                    true,
                );
                self.open_lock_window_for(category_name);
                return false;
            }
        }
        true
    }

    fn ensure_selected_category_writable(&mut self, action_name: &str) -> bool {
        self.ensure_categories_writable(vec![self.selected_category.clone()], action_name)
    }

    fn supported_image_file(path: &Path) -> bool {
        path.extension()
            .and_then(|value| value.to_str())
            .map(|value| {
                matches!(
                    value.to_ascii_lowercase().as_str(),
                    "png" | "jpg" | "jpeg" | "gif" | "bmp" | "webp"
                )
            })
            .unwrap_or(false)
    }

    fn managed_asset_markdown_path(asset_name: &str) -> String {
        format!("../_assets/{}", asset_name)
    }

    fn copy_image_to_workspace_asset(&self, source_path: &Path) -> Result<String> {
        let asset_root = asset_root_for_workspace(&self.workspace_root());
        fs::create_dir_all(&asset_root)?;
        let extension = source_path
            .extension()
            .and_then(|value| value.to_str())
            .map(|value| format!(".{}", value.to_ascii_lowercase()))
            .unwrap_or_else(|| String::from(".png"));
        let asset_name = format!(
            "asset-{}{}",
            generate_task_id().replace("task-", ""),
            extension
        );
        let target = asset_root.join(&asset_name);
        fs::copy(source_path, &target)?;
        Ok(Self::managed_asset_markdown_path(&asset_name))
    }

    fn paste_image_to_workspace_asset(&self) -> Result<String> {
        let mut clipboard = Clipboard::new().map_err(|err| anyhow!(err.to_string()))?;
        let image = clipboard
            .get_image()
            .map_err(|err| anyhow!(err.to_string()))?;
        let asset_root = asset_root_for_workspace(&self.workspace_root());
        fs::create_dir_all(&asset_root)?;
        let asset_name = format!("asset-{}.png", generate_task_id().replace("task-", ""));
        let target = asset_root.join(&asset_name);
        let rgba = RgbaImage::from_raw(
            image.width as u32,
            image.height as u32,
            image.bytes.into_owned(),
        )
        .ok_or_else(|| anyhow!("clipboard image format was invalid"))?;
        rgba.save(&target)?;
        Ok(Self::managed_asset_markdown_path(&asset_name))
    }

    fn append_markdown_image(task: &mut Task, markdown_path: &str, alt_text: &str) {
        let mut snippet = format!("![{}]({})", alt_text.trim(), markdown_path.trim());
        if !task.text.trim().is_empty() {
            if !task.text.ends_with('\n') {
                task.text.push('\n');
            }
            snippet.push('\n');
        }
        task.text.push_str(&snippet);
        task.updated_at = now_iso();
    }

    fn clean_markdown_path(value: &str) -> String {
        let trimmed = value.trim();
        if trimmed.starts_with('<') && trimmed.ends_with('>') && trimmed.len() > 2 {
            return trimmed[1..trimmed.len() - 1].trim().to_string();
        }
        if trimmed.starts_with('"') && trimmed.ends_with('"') && trimmed.len() > 2 {
            return trimmed[1..trimmed.len() - 1].trim().to_string();
        }
        trimmed.to_string()
    }

    fn markdown_image_regex() -> &'static Regex {
        static REGEX: OnceLock<Regex> = OnceLock::new();
        REGEX.get_or_init(|| {
            Regex::new(r"!\[(?P<alt>[^\]]*)]\((?P<path>[^)]+)\)")
                .expect("valid markdown image regex")
        })
    }

    fn resolve_markdown_image_path(workspace_root: &Path, markdown_path: &str) -> Option<PathBuf> {
        let cleaned = Self::clean_markdown_path(markdown_path);
        let normalized = cleaned.replace('\\', "/");
        if normalized.starts_with("../_assets/") {
            let file_name = Path::new(&normalized).file_name()?;
            let resolved = workspace_root.join("_assets").join(file_name);
            return resolved.is_file().then_some(resolved);
        }
        let candidate = PathBuf::from(&cleaned);
        if candidate.is_file() {
            return Some(candidate);
        }
        let workspace_candidate = workspace_root.join(cleaned);
        workspace_candidate.is_file().then_some(workspace_candidate)
    }

    fn ensure_selection(&mut self) {
        if self.workspace.categories.is_empty() {
            return;
        }
        if !self
            .workspace
            .categories
            .iter()
            .any(|category| category.name.eq_ignore_ascii_case(&self.selected_category))
        {
            self.selected_category = self.workspace.categories[0].name.clone();
        }
        if let Some(category) = self.selected_category_ref() {
            if !category
                .boards
                .iter()
                .any(|board| board.board_id == self.selected_board_id)
            {
                self.selected_board_id = category
                    .boards
                    .first()
                    .map(|board| board.board_id.clone())
                    .unwrap_or_default();
            }
        }
    }

    fn selected_category_ref(&self) -> Option<&crate::model::CategoryState> {
        self.workspace
            .categories
            .iter()
            .find(|category| category.name.eq_ignore_ascii_case(&self.selected_category))
    }

    fn selected_category_index(&self) -> Option<usize> {
        self.workspace
            .categories
            .iter()
            .position(|category| category.name.eq_ignore_ascii_case(&self.selected_category))
    }

    fn selected_category_mut(&mut self) -> Option<&mut crate::model::CategoryState> {
        self.workspace
            .categories
            .iter_mut()
            .find(|category| category.name.eq_ignore_ascii_case(&self.selected_category))
    }

    fn selected_board_ref(&self) -> Option<&Board> {
        self.selected_category_ref().and_then(|category| {
            category
                .boards
                .iter()
                .find(|board| board.board_id == self.selected_board_id)
        })
    }

    fn spawn_save_worker() -> SaveWorker {
        let (request_tx, request_rx) = mpsc::channel::<PersistRequest>();
        let (result_tx, result_rx) = mpsc::channel::<PersistResult>();
        thread::spawn(move || {
            while let Ok(mut request) = request_rx.recv() {
                while let Ok(newer) = request_rx.try_recv() {
                    request = newer;
                }
                let result = Self::persist_request(&request).map_err(|err| err.to_string());
                let _ = result_tx.send(PersistResult {
                    workspace_generation: request.workspace_generation,
                    revision: request.revision,
                    result,
                });
            }
        });
        SaveWorker {
            sender: request_tx,
            receiver: result_rx,
        }
    }

    fn persist_request(request: &PersistRequest) -> Result<()> {
        fs::create_dir_all(&request.workspace_root)?;
        let mut lock_handles = Vec::<LockHandle>::new();
        for category in &request.categories {
            let category_path = request.workspace_root.join(&category.name);
            let handle = acquire_category_lock(&category_path, DEFAULT_LOCK_STALE_AFTER)
                .ok_or_else(|| anyhow!("Target category \"{}\" is read-only", category.name))?;
            lock_handles.push(handle);
        }
        let persist_result = (|| -> Result<()> {
            for category in &request.categories {
                save_category(&request.workspace_root, &category.name, &category.boards)?;
            }
            save_settings(&request.store_paths, &request.settings)?;
            Ok(())
        })();
        for handle in &lock_handles {
            release_category_lock(handle);
        }
        persist_result
    }

    fn start_workspace_load(&mut self, status_message: &str) {
        self.next_workspace_load_generation += 1;
        let generation = self.next_workspace_load_generation;
        self.active_workspace_generation = generation;
        self.pending_save = None;
        self.workspace = WorkspaceState::default();
        self.selected_category.clear();
        self.selected_board_id.clear();
        self.collapsed_boards.clear();
        self.expanded_tasks.clear();
        self.board_move_targets.clear();
        self.task_render_cache.borrow_mut().clear();
        self.board_order_cache.borrow_mut().clear();
        self.board_height_cache.clear();
        let settings = self.settings.clone();
        let (sender, receiver) = mpsc::channel::<WorkspaceLoadResult>();
        thread::spawn(move || {
            let workspace = load_workspace(&settings).map_err(|err| err.to_string());
            let _ = sender.send(WorkspaceLoadResult {
                generation,
                workspace,
            });
        });
        self.workspace_load = Some(WorkspaceLoadState {
            generation,
            started_at: Instant::now(),
            receiver,
        });
        self.set_status(status_message, false);
        self.note_saved("Reloading");
    }

    fn current_settings_snapshot(&self) -> RustAppSettings {
        let mut settings = self.settings.clone();
        settings.categories = self.workspace.category_names();
        settings.selected_category = self.selected_category.clone();
        settings.selected_board_id = self.selected_board_id.clone();
        settings
    }

    fn queue_settings_save(&mut self, immediate: bool) {
        if let Err(err) = self.schedule_save_for_categories(Vec::<String>::new(), immediate) {
            self.save_failed = true;
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
        }
    }

    fn build_persist_request(&self, revision: u64) -> PersistRequest {
        let categories = self
            .workspace
            .categories
            .iter()
            .map(|category| CategoryPersistSnapshot {
                name: category.name.clone(),
                boards: category.boards.clone(),
            })
            .collect();
        PersistRequest {
            workspace_generation: self.active_workspace_generation,
            revision,
            workspace_root: self.workspace_root(),
            store_paths: self.store_paths.clone(),
            settings: self.current_settings_snapshot(),
            categories,
        }
    }

    fn persist_all_now(&mut self) -> Result<()> {
        self.pending_save = None;
        self.latest_save_revision += 1;
        let request = self.build_persist_request(self.latest_save_revision);
        Self::persist_request(&request)?;
        self.save_failed = false;
        self.note_saved("Saved");
        Ok(())
    }

    fn template_root(&self) -> PathBuf {
        self.workspace_root().join("_templates")
    }

    fn safe_template_name(name: &str) -> String {
        let mut value = String::new();
        for character in name.trim().chars() {
            if character.is_ascii_alphanumeric() {
                value.push(character.to_ascii_lowercase());
            } else if (character.is_ascii_whitespace() || matches!(character, '-' | '_'))
                && !value.ends_with('_')
            {
                value.push('_');
            }
        }
        value = value.trim_matches('_').to_string();
        if value.is_empty() {
            String::from("board_template")
        } else {
            value
        }
    }

    fn save_selected_board_as_template(&mut self) {
        let Some(board) = self.selected_board_ref().cloned() else {
            self.set_status("No board selected", true);
            return;
        };
        let template_root = self.template_root();
        if let Err(err) = fs::create_dir_all(&template_root) {
            self.set_status(err.to_string(), true);
            return;
        }
        let target = template_root.join(format!(
            "{}.json",
            Self::safe_template_name(&board.board_name)
        ));
        if let Err(err) = export_board_to_file(&board, &target, &self.workspace_root()) {
            self.note_saved("Template save failed");
            self.set_status(err.to_string(), true);
            return;
        }
        self.note_saved("Template saved");
        self.set_status(format!("Template saved to {}", target.display()), false);
    }

    fn create_board_from_template(&mut self) {
        if !self.ensure_selected_category_writable("board creation") {
            return;
        }
        let template_root = self.template_root();
        if !template_root.is_dir() {
            self.set_status("No templates available yet", true);
            return;
        }
        let Some(template_path) = FileDialog::new()
            .set_directory(&template_root)
            .add_filter("json", &["json"])
            .pick_file()
        else {
            return;
        };
        let imported = match import_boards_from_file(&template_path, &self.workspace_root()) {
            Ok(boards) => boards,
            Err(err) => {
                self.note_saved("Template import failed");
                self.set_status(err.to_string(), true);
                return;
            }
        };
        if imported.is_empty() {
            self.set_status("Template did not contain any boards", true);
            return;
        }
        let mut imported_names = Vec::new();
        let selected_category = self.selected_category.clone();
        {
            let Some(category) = self.selected_category_mut() else {
                self.set_status("No category selected", true);
                return;
            };
            let mut existing = category.boards.clone();
            for board in imported {
                let mut cloned = board.normalized(category.boards.len());
                cloned.board_id = generate_board_id();
                cloned.board_name = unique_board_name(&existing, &cloned.board_name);
                cloned.index = category.boards.len() as i32;
                imported_names.push(cloned.board_name.clone());
                existing.push(cloned.clone());
                category.boards.push(cloned);
            }
        }
        self.mark_workspace_data_changed();
        self.workspace.sort_all();
        self.ensure_selection();
        if let Some(board_name) = imported_names.last() {
            if let Some(board) = self.selected_category_ref().and_then(|category| {
                category
                    .boards
                    .iter()
                    .find(|candidate| candidate.board_name == *board_name)
            }) {
                self.selected_board_id = board.board_id.clone();
            }
        }
        if let Err(err) = self.schedule_save_for_categories(vec![selected_category], true) {
            self.save_failed = true;
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status("Board created from template", false);
    }

    fn board_sort_preference(&self, category_name: &str) -> CategoryBoardSortPreference {
        self.settings
            .category_board_sort
            .iter()
            .find(|(key, _)| key.eq_ignore_ascii_case(category_name))
            .map(|(_, preference)| preference.clone())
            .unwrap_or_default()
    }

    fn set_board_sort_preference(
        &mut self,
        category_name: &str,
        preference: CategoryBoardSortPreference,
    ) {
        let key = self
            .settings
            .category_board_sort
            .keys()
            .find(|key| key.eq_ignore_ascii_case(category_name))
            .cloned()
            .unwrap_or_else(|| category_name.to_string());
        self.settings.category_board_sort.insert(key, preference);
        normalize_settings(&mut self.settings);
        self.queue_settings_save(false);
    }

    fn accepts_workspace_generation(result_generation: u64, active_generation: u64) -> bool {
        result_generation == active_generation
    }

    fn schedule_save_for_categories<I>(&mut self, categories: I, immediate: bool) -> Result<()>
    where
        I: IntoIterator<Item = String>,
    {
        let due_at = if immediate {
            Instant::now()
        } else {
            Instant::now() + DEFAULT_AUTO_SAVE_DEBOUNCE
        };
        let pending = self.pending_save.get_or_insert_with(|| PendingSave {
            due_at,
            categories: BTreeSet::new(),
        });
        pending.due_at = due_at;
        for category in categories {
            let trimmed = category.trim();
            if !trimmed.is_empty() {
                pending.categories.insert(trimmed.to_string());
            }
        }
        self.note_saved("Pending");
        Ok(())
    }

    fn schedule_selected_category_save(&mut self, immediate: bool) -> Result<()> {
        self.schedule_save_for_categories(vec![self.selected_category.clone()], immediate)
    }

    fn dispatch_pending_save_if_due(&mut self) -> Result<()> {
        let Some(pending) = self.pending_save.as_ref() else {
            return Ok(());
        };
        if pending.due_at > Instant::now() {
            return Ok(());
        }
        let pending = self.pending_save.take().expect("pending save exists");
        self.latest_save_revision += 1;
        let categories = pending
            .categories
            .into_iter()
            .filter_map(|category_name| {
                self.workspace
                    .categories
                    .iter()
                    .find(|category| category.name.eq_ignore_ascii_case(&category_name))
                    .map(|category| CategoryPersistSnapshot {
                        name: category.name.clone(),
                        boards: category.boards.clone(),
                    })
            })
            .collect();
        self.save_worker
            .sender
            .send(PersistRequest {
                workspace_generation: self.active_workspace_generation,
                revision: self.latest_save_revision,
                workspace_root: self.workspace_root(),
                store_paths: self.store_paths.clone(),
                settings: self.current_settings_snapshot(),
                categories,
            })
            .map_err(|err| anyhow!(err.to_string()))?;
        self.ui_profile.save_dispatch_count += 1;
        Ok(())
    }

    fn poll_background_jobs(&mut self, ctx: &egui::Context) {
        let started_at = Instant::now();

        if let Some(load) = &self.workspace_load {
            if let Ok(result) = load.receiver.try_recv() {
                let elapsed_ms = load.started_at.elapsed().as_millis();
                let generation = load.generation;
                self.workspace_load = None;
                if Self::accepts_workspace_generation(result.generation, generation) {
                    match result.workspace {
                        Ok(workspace) => {
                            self.workspace = workspace;
                            self.mark_workspace_data_changed();
                            self.ensure_selection();
                            self.prune_task_render_cache();
                            self.ui_profile.workspace_load_ms = Some(elapsed_ms);
                            if let Some(config) =
                                self.benchmark.as_ref().map(|state| state.config.clone())
                            {
                                self.selected_category = config.category.clone();
                                if let Some(category) =
                                    self.workspace.categories.iter().find(|category| {
                                        category.name.eq_ignore_ascii_case(&config.category)
                                    })
                                {
                                    if let Some(board) = category
                                        .boards
                                        .iter()
                                        .find(|board| board.board_name == config.board_name)
                                    {
                                        self.selected_board_id = board.board_id.clone();
                                    }
                                }
                                self.ensure_selection();
                            }
                            if let Some((file_path, target_category)) = self.pending_import.take() {
                                if let Err(err) =
                                    self.import_file_into_category(&file_path, &target_category)
                                {
                                    self.set_status(err.to_string(), true);
                                }
                            } else {
                                self.set_status("Workspace loaded", false);
                            }
                        }
                        Err(err) => {
                            self.ui_profile.load_failure_count += 1;
                            self.set_status(err, true);
                        }
                    }
                }
            } else {
                ctx.request_repaint_after(Duration::from_millis(16));
            }
        }

        while let Ok(result) = self.save_worker.receiver.try_recv() {
            if !Self::accepts_workspace_generation(
                result.workspace_generation,
                self.active_workspace_generation,
            ) {
                continue;
            }
            if result.revision < self.latest_save_revision {
                continue;
            }
            match result.result {
                Ok(()) => {
                    self.save_failed = false;
                    self.ui_profile.save_success_count += 1;
                    if self.pending_save.is_none() && result.revision == self.latest_save_revision {
                        self.note_saved("Saved");
                    }
                }
                Err(err) => {
                    self.save_failed = true;
                    self.ui_profile.save_failure_count += 1;
                    self.note_saved("Save failed");
                    self.set_status(err, true);
                }
            }
        }

        if let Err(err) = self.dispatch_pending_save_if_due() {
            self.save_failed = true;
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
        } else if let Some(pending) = &self.pending_save {
            let delay = pending
                .due_at
                .saturating_duration_since(Instant::now())
                .min(DEFAULT_AUTO_SAVE_DEBOUNCE);
            ctx.request_repaint_after(delay);
        }

        if let Some(undo) = &self.deleted_task_undo {
            if undo.expires_at <= Instant::now() {
                self.deleted_task_undo = None;
            } else {
                ctx.request_repaint_after(
                    undo.expires_at.saturating_duration_since(Instant::now()),
                );
            }
        }

        self.ui_profile.background_jobs.record(started_at);
    }

    fn prune_task_render_cache(&self) {
        let valid_ids: BTreeSet<String> = self
            .workspace
            .categories
            .iter()
            .flat_map(|category| category.boards.iter())
            .flat_map(|board| board.columns.iter())
            .flat_map(|column| column.tasks.iter())
            .map(|task| task.task_id.clone())
            .collect();
        self.task_render_cache
            .borrow_mut()
            .retain(|task_id, _| valid_ids.contains(task_id));
    }

    fn prune_board_height_cache(&mut self) {
        let valid_ids: BTreeSet<String> = self
            .workspace
            .categories
            .iter()
            .flat_map(|category| category.boards.iter())
            .map(|board| board.board_id.clone())
            .collect();
        self.board_height_cache
            .retain(|board_id, _| valid_ids.contains(board_id));
    }

    fn set_status(&mut self, message: impl Into<String>, failed: bool) {
        self.status_message = message.into();
        self.status_error = failed;
    }

    fn note_saved(&mut self, label: impl Into<String>) {
        self.save_status = label.into();
    }

    fn note_backup(&mut self, label: impl Into<String>) {
        self.backup_status = label.into();
    }

    fn board_is_collapsed(&self, board_id: &str) -> bool {
        self.collapsed_boards.contains(board_id)
    }

    fn set_board_collapsed(&mut self, board_id: &str, collapsed: bool) {
        if collapsed {
            self.collapsed_boards.insert(board_id.to_string());
        } else {
            self.collapsed_boards.remove(board_id);
        }
    }

    fn task_editor_expanded(&self, task_id: &str) -> bool {
        self.expanded_tasks.contains(task_id)
    }

    fn set_task_editor_expanded(&mut self, task_id: &str, expanded: bool) {
        if expanded {
            self.expanded_tasks.clear();
            self.expanded_tasks.insert(task_id.to_string());
        } else {
            self.expanded_tasks.remove(task_id);
        }
    }

    fn is_workspace_loading(&self) -> bool {
        self.workspace_load.is_some()
    }

    fn filters_active(&self) -> bool {
        !self.search_query.trim().is_empty()
            || !self.priority_filter.is_empty()
            || !self.due_filter.is_empty()
            || self.show_archived_tasks
    }

    fn current_filter_state(&self) -> FilterState {
        let query = self.search_query.trim().to_lowercase();
        FilterState {
            query_active: !query.is_empty(),
            query,
            priority_filter: self.priority_filter.trim().to_lowercase(),
            due_filter: self.due_filter.trim().to_lowercase(),
            show_archived_tasks: self.show_archived_tasks,
            today: OffsetDateTime::now_utc().date(),
        }
    }

    fn current_category_column_names(&self, category_index: usize) -> Vec<String> {
        let mut seen = BTreeSet::new();
        let mut names = Vec::new();
        for board in &self.workspace.categories[category_index].boards {
            for column in &board.columns {
                let name = column.column_name.trim();
                if name.is_empty() {
                    continue;
                }
                let key = name.to_lowercase();
                if seen.insert(key) {
                    names.push(name.to_string());
                }
            }
        }
        names.sort();
        names
    }

    fn board_sort_mode_label(mode: &str) -> &'static str {
        match mode {
            BOARD_SORT_MODE_TODO => "Todo",
            BOARD_SORT_MODE_IN_PROGRESS => "In Progress",
            BOARD_SORT_MODE_SELECTED_COLUMN => "Selected Column",
            _ => "Manual",
        }
    }

    fn board_sort_metric(board: &Board, preference: &CategoryBoardSortPreference) -> usize {
        board
            .columns
            .iter()
            .filter(|column| {
                let normalized_name = column.column_name.trim().to_lowercase();
                let normalized_type = column.column_type.trim().to_lowercase();
                match preference.mode.as_str() {
                    BOARD_SORT_MODE_TODO => {
                        normalized_type == "todo" || normalized_name.contains("todo")
                    }
                    BOARD_SORT_MODE_IN_PROGRESS => {
                        normalized_type == "in progress"
                            || normalized_name.contains("in progress")
                            || normalized_name.contains("doing")
                    }
                    BOARD_SORT_MODE_SELECTED_COLUMN => {
                        !preference.selected_column_name.trim().is_empty()
                            && normalized_name
                                == preference.selected_column_name.trim().to_lowercase()
                    }
                    _ => false,
                }
            })
            .map(|column| column.tasks.len())
            .sum()
    }

    fn ordered_visible_board_indices(
        &self,
        category_index: usize,
        filter: &FilterState,
    ) -> Vec<usize> {
        let category = &self.workspace.categories[category_index];
        let sort_preference = self.board_sort_preference(&category.name);
        let signature = BoardOrderSignature {
            filter: self.board_filter_signature(filter),
            sort_mode: sort_preference.mode.clone(),
            selected_column_name: sort_preference.selected_column_name.clone(),
        };
        if let Some(cached) = self.board_order_cache.borrow().get(&category.name) {
            if cached.signature.as_ref() == Some(&signature) {
                return cached.board_indices.clone();
            }
        }
        let mut boards: Vec<(usize, &Board)> = category
            .boards
            .iter()
            .enumerate()
            .filter(|(_, board)| self.cached_board_filter(board, filter).matches)
            .collect();
        if sort_preference.mode == BOARD_SORT_MODE_MANUAL {
            boards.sort_by_cached_key(|(_, board)| {
                (!board.pinned, board.index, board.board_name.to_lowercase())
            });
        } else {
            boards.sort_by_cached_key(|(_, board)| {
                (
                    !board.pinned,
                    Reverse(Self::board_sort_metric(board, &sort_preference)),
                    board.index,
                    board.board_name.to_lowercase(),
                )
            });
        }
        let board_indices = boards
            .into_iter()
            .map(|(index, _)| index)
            .collect::<Vec<_>>();
        self.board_order_cache.borrow_mut().insert(
            category.name.clone(),
            CachedBoardOrder {
                signature: Some(signature),
                board_indices: board_indices.clone(),
            },
        );
        board_indices
    }

    fn can_move_board_in_selected_category(&self, board_id: &str, offset: isize) -> bool {
        let Some(category) = self.selected_category_ref() else {
            return false;
        };
        let Some(current_board) = category
            .boards
            .iter()
            .find(|board| board.board_id == board_id)
        else {
            return false;
        };
        let pin_group: Vec<&Board> = category
            .boards
            .iter()
            .filter(|board| board.pinned == current_board.pinned)
            .collect();
        let mut ordered = pin_group;
        ordered.sort_by(|left, right| left.index.cmp(&right.index));
        let Some(current_index) = ordered.iter().position(|board| board.board_id == board_id)
        else {
            return false;
        };
        let target_index = current_index as isize + offset;
        target_index >= 0 && (target_index as usize) < ordered.len()
    }

    fn move_selected_board_in_pin_group(&mut self, offset: isize) {
        let Some(category_index) = self.selected_category_index() else {
            self.set_status("No category selected", true);
            return;
        };
        let Some(current_board) = self.workspace.categories[category_index]
            .boards
            .iter()
            .find(|board| board.board_id == self.selected_board_id)
            .cloned()
        else {
            self.set_status("No board selected", true);
            return;
        };
        let mut pin_group_indices: Vec<usize> = self.workspace.categories[category_index]
            .boards
            .iter()
            .enumerate()
            .filter(|(_, board)| board.pinned == current_board.pinned)
            .map(|(index, _)| index)
            .collect();
        pin_group_indices
            .sort_by_key(|index| self.workspace.categories[category_index].boards[*index].index);
        let Some(current_position) = pin_group_indices.iter().position(|index| {
            self.workspace.categories[category_index].boards[*index].board_id
                == self.selected_board_id
        }) else {
            self.set_status("Board ordering could not be resolved", true);
            return;
        };
        let target_position = current_position as isize + offset;
        if target_position < 0 || (target_position as usize) >= pin_group_indices.len() {
            return;
        }
        let left_index = pin_group_indices[current_position];
        let right_index = pin_group_indices[target_position as usize];
        let left_order = self.workspace.categories[category_index].boards[left_index].index;
        let right_order = self.workspace.categories[category_index].boards[right_index].index;
        self.workspace.categories[category_index].boards[left_index].index = right_order;
        self.workspace.categories[category_index].boards[right_index].index = left_order;
        self.mark_workspace_data_changed();
        self.workspace.sort_all();
        if let Err(err) = self.schedule_selected_category_save(true) {
            self.save_failed = true;
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status("Board order updated", false);
    }

    fn toggle_sidebar(&mut self) {
        self.settings.show_sidebar = !self.settings.show_sidebar;
        self.queue_settings_save(false);
    }

    fn add_card_to_primary_column(&mut self) {
        if !self.ensure_selected_category_writable("card creation") {
            return;
        }
        let board_id = self.selected_board_id.clone();
        let mut added = false;
        {
            let Some(category) = self.selected_category_mut() else {
                self.set_status("No category selected", true);
                return;
            };
            let Some(board) = category
                .boards
                .iter_mut()
                .find(|board| board.board_id == board_id)
            else {
                self.set_status("No board selected", true);
                return;
            };
            if board.columns.is_empty() {
                Self::add_column_to_board(board, "New Column");
            }
            if let Some(column) = board.columns.first_mut() {
                column.tasks.push(Task {
                    task_id: generate_task_id(),
                    text: String::from("New Task"),
                    created_at: now_iso(),
                    updated_at: now_iso(),
                    position: column.tasks.len() as i32,
                    ..Default::default()
                });
                added = true;
            }
        }
        if !added {
            self.set_status("No board selected", true);
            return;
        }
        self.mark_workspace_data_changed();
        if let Err(err) = self.schedule_selected_category_save(true) {
            self.save_failed = true;
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status("Card added", false);
    }

    fn undo_last_deleted_task(&mut self) {
        let Some(undo) = self.deleted_task_undo.take() else {
            self.set_status("Nothing to undo", true);
            return;
        };
        self.selected_category = undo.category_name.clone();
        {
            let Some(category) = self
                .workspace
                .categories
                .iter_mut()
                .find(|category| category.name.eq_ignore_ascii_case(&undo.category_name))
            else {
                self.set_status("Undo failed: category not found", true);
                return;
            };
            let Some(board) = category
                .boards
                .iter_mut()
                .find(|board| board.board_id == undo.board_id)
            else {
                self.set_status("Undo failed: board not found", true);
                return;
            };
            let Some(column) = board
                .columns
                .iter_mut()
                .find(|column| column.column_id == undo.column_id)
            else {
                self.set_status("Undo failed: column not found", true);
                return;
            };
            let insert_at = undo.index.min(column.tasks.len());
            column.tasks.insert(insert_at, undo.task);
        }
        self.ensure_selection();
        self.mark_workspace_data_changed();
        if let Err(err) = self.schedule_selected_category_save(true) {
            self.save_failed = true;
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status("Deleted card restored", false);
    }

    fn request_delete_selected_category(&mut self) {
        if self
            .selected_category
            .eq_ignore_ascii_case(ARCHIVED_CATEGORY_NAME)
        {
            self.set_status("Archived category is reserved", true);
            return;
        }
        self.pending_confirmation = Some(PendingConfirmation::DeleteCategory {
            category_name: self.selected_category.clone(),
        });
    }

    fn request_delete_selected_board(&mut self) {
        let Some(board) = self.selected_board_ref() else {
            self.set_status("No board selected", true);
            return;
        };
        self.pending_confirmation = Some(PendingConfirmation::DeleteBoard {
            board_id: board.board_id.clone(),
            board_name: board.board_name.clone(),
        });
    }

    fn confirm_pending_action(&mut self) {
        let Some(pending) = self.pending_confirmation.take() else {
            return;
        };
        match pending {
            PendingConfirmation::DeleteCategory { category_name } => {
                self.selected_category = category_name;
                self.ensure_selection();
                self.delete_selected_category();
            }
            PendingConfirmation::DeleteBoard { board_id, .. } => {
                self.selected_board_id = board_id;
                self.delete_selected_board();
            }
        }
    }

    fn maybe_run_scheduled_backup(&mut self, ctx: &egui::Context) {
        let interval = Duration::from_secs(
            (self.settings.backup_interval_minutes.max(1) as u64).saturating_mul(60),
        );
        let elapsed = self.last_auto_backup_at.elapsed();
        if elapsed >= interval && !self.is_workspace_loading() {
            self.last_auto_backup_at = Instant::now();
            self.backup_workspace_now();
        } else {
            ctx.request_repaint_after(interval.saturating_sub(elapsed));
        }
    }

    fn handle_shortcuts(&mut self, ctx: &egui::Context) {
        let ctrl = Modifiers {
            ctrl: true,
            ..Default::default()
        };
        let ctrl_shift = Modifiers {
            ctrl: true,
            shift: true,
            ..Default::default()
        };
        if ctx.input_mut(|input| input.consume_shortcut(&KeyboardShortcut::new(ctrl, Key::N))) {
            self.add_board();
        }
        if ctx.input_mut(|input| input.consume_shortcut(&KeyboardShortcut::new(ctrl, Key::S))) {
            match self.persist_all_now() {
                Ok(()) => self.set_status("All changes saved", false),
                Err(err) => {
                    self.save_failed = true;
                    self.note_saved("Save failed");
                    self.set_status(err.to_string(), true);
                }
            }
        }
        if ctx.input_mut(|input| input.consume_shortcut(&KeyboardShortcut::new(ctrl_shift, Key::I)))
        {
            if let Some(file_path) = FileDialog::new().add_filter("json", &["json"]).pick_file() {
                let target_category = self.selected_category.clone();
                if let Err(err) = self.import_file_into_category(&file_path, &target_category) {
                    self.set_status(err.to_string(), true);
                }
            }
        }
        if ctx.input_mut(|input| input.consume_shortcut(&KeyboardShortcut::new(ctrl_shift, Key::E)))
        {
            self.export_selected_category();
        }
        if ctx.input_mut(|input| input.consume_shortcut(&KeyboardShortcut::new(ctrl, Key::B))) {
            self.toggle_sidebar();
        }
        if ctx.input_mut(|input| input.consume_shortcut(&KeyboardShortcut::new(ctrl, Key::Comma))) {
            self.show_settings_window = true;
        }
        if ctx.input_mut(|input| input.consume_shortcut(&KeyboardShortcut::new(ctrl, Key::F))) {
            ctx.memory_mut(|memory| memory.request_focus(Id::new(SEARCH_FIELD_ID)));
        }
        if ctx.input_mut(|input| input.consume_shortcut(&KeyboardShortcut::new(ctrl, Key::Z))) {
            self.undo_last_deleted_task();
        }
        if ctx.input_mut(|input| input.consume_shortcut(&KeyboardShortcut::new(ctrl_shift, Key::N)))
        {
            self.add_card_to_primary_column();
        }
    }

    fn mark_workspace_data_changed(&mut self) {
        self.workspace_data_revision += 1;
        self.board_filter_cache.borrow_mut().clear();
        self.board_summary_cache.borrow_mut().clear();
        self.board_order_cache.borrow_mut().clear();
        self.prune_board_height_cache();
    }

    fn board_filter_signature(&self, filter: &FilterState) -> BoardFilterSignature {
        BoardFilterSignature {
            query: filter.query.clone(),
            priority_filter: filter.priority_filter.clone(),
            due_filter: filter.due_filter.clone(),
            show_archived_tasks: filter.show_archived_tasks,
            data_revision: self.workspace_data_revision,
        }
    }

    fn expand_all_boards(&mut self) {
        self.collapsed_boards.clear();
    }

    fn collapse_all_boards(&mut self) {
        let board_ids: Vec<String> = self
            .selected_category_ref()
            .map(|category| {
                category
                    .boards
                    .iter()
                    .map(|board| board.board_id.clone())
                    .collect()
            })
            .unwrap_or_default();
        self.collapsed_boards = board_ids.into_iter().collect();
    }

    fn with_task_cache<R>(&self, task: &Task, compute: impl FnOnce(&TaskRenderCache) -> R) -> R {
        let workspace_root = self.workspace_root();
        let mut cache = self.task_render_cache.borrow_mut();
        let entry = cache
            .entry(task.task_id.clone())
            .or_insert_with(|| TaskRenderCache::rebuild(task, &workspace_root));
        if !entry.matches_task(task) {
            *entry = TaskRenderCache::rebuild(task, &workspace_root);
        }
        compute(entry)
    }

    fn build_task_searchable_text(task: &Task) -> String {
        let mut searchable = task.text.to_lowercase();
        for tag in &task.tags {
            searchable.push('\n');
            searchable.push_str(&tag.to_lowercase());
        }
        if !task.priority.trim().is_empty() {
            searchable.push('\n');
            searchable.push_str(&task.priority.to_lowercase());
        }
        if !task.due.trim().is_empty() {
            searchable.push('\n');
            searchable.push_str(&task.due.to_lowercase());
        }
        searchable
    }

    fn task_due_date_cached(&self, task: &Task) -> Option<Date> {
        self.with_task_cache(task, |cache| cache.due_date)
    }

    fn task_due_info_cached(&self, task: &Task, today: Date) -> Option<(String, Color32)> {
        self.with_task_cache(task, |cache| {
            if cache.due.trim().is_empty() {
                return None;
            }
            if let Some(date) = cache.due_date {
                let accent = if date < today {
                    MATTE_THEME.danger
                } else if date == today {
                    blend_colors(MATTE_THEME.danger, COLUMN_ACCENTS[2], 0.40)
                } else if date <= today.next_day().unwrap_or(today) {
                    COLUMN_ACCENTS[2]
                } else if date <= today.checked_add(time::Duration::days(7)).unwrap_or(today) {
                    COLUMN_ACCENTS[0]
                } else {
                    MATTE_THEME.text_secondary
                };
                return cache
                    .due_label
                    .as_ref()
                    .map(|label| (label.clone(), accent));
            }
            Some((cache.due.trim().to_string(), MATTE_THEME.danger))
        })
    }

    fn task_matches_meta_filters(&self, task: &Task, filter: &FilterState) -> bool {
        if task.archived && !filter.show_archived_tasks {
            return false;
        }
        let priority = task.priority.trim().to_lowercase();
        if !filter.priority_filter.is_empty() && priority != filter.priority_filter {
            return false;
        }
        self.due_filter_matches(task, filter)
    }

    fn task_matches_filters(&self, task: &Task, filter: &FilterState) -> bool {
        if !self.task_matches_meta_filters(task, filter) {
            return false;
        }
        if !filter.query_active {
            return true;
        }
        self.with_task_cache(task, |cache| cache.searchable_text.contains(&filter.query))
    }

    fn due_filter_matches(&self, task: &Task, filter: &FilterState) -> bool {
        let normalized = task.due.trim();
        if filter.due_filter.is_empty() {
            return true;
        }
        if filter.due_filter == "none" {
            return normalized.is_empty();
        }
        if normalized.is_empty() {
            return false;
        }
        let Some(due_date) = self.task_due_date_cached(task) else {
            return false;
        };
        match filter.due_filter.as_str() {
            "today" => due_date == filter.today,
            "overdue" => due_date < filter.today,
            "upcoming" => due_date > filter.today,
            _ => true,
        }
    }

    fn parse_due_date(value: &str) -> Option<Date> {
        let trimmed = value.trim();
        if trimmed.is_empty() {
            return None;
        }
        if let Some(date) = Self::parse_iso_date(trimmed) {
            return Some(date);
        }
        if let Some(date) = Self::parse_numeric_date(trimmed) {
            return Some(date);
        }
        let parts: Vec<&str> = trimmed.split_whitespace().collect();
        if parts.len() == 3 {
            let day = parts[0].parse::<u8>().ok()?;
            let month = Self::parse_month(parts[1])?;
            let year = parts[2].parse::<i32>().ok()?;
            if let Ok(date) = Date::from_calendar_date(year, month, day) {
                return Some(date);
            }
        }
        None
    }

    fn parse_numeric_date(value: &str) -> Option<Date> {
        let pieces: Vec<&str> = value
            .split(|character| character == '/' || character == '-')
            .collect();
        if pieces.len() != 3 || pieces[2].len() != 4 {
            return None;
        }
        let first = pieces[0].parse::<u8>().ok()?;
        let second = pieces[1].parse::<u8>().ok()?;
        let year = pieces[2].parse::<i32>().ok()?;
        Self::build_numeric_date(year, second, first)
            .or_else(|| Self::build_numeric_date(year, first, second))
    }

    fn build_numeric_date(year: i32, month: u8, day: u8) -> Option<Date> {
        let month = match month {
            1 => Month::January,
            2 => Month::February,
            3 => Month::March,
            4 => Month::April,
            5 => Month::May,
            6 => Month::June,
            7 => Month::July,
            8 => Month::August,
            9 => Month::September,
            10 => Month::October,
            11 => Month::November,
            12 => Month::December,
            _ => return None,
        };
        Date::from_calendar_date(year, month, day).ok()
    }

    fn parse_iso_date(value: &str) -> Option<Date> {
        let prefix = value.get(0..10)?;
        let pieces: Vec<&str> = prefix.split('-').collect();
        if pieces.len() != 3 {
            return None;
        }
        let year = pieces[0].parse::<i32>().ok()?;
        let month_number = pieces[1].parse::<u8>().ok()?;
        let day = pieces[2].parse::<u8>().ok()?;
        let month = match month_number {
            1 => Month::January,
            2 => Month::February,
            3 => Month::March,
            4 => Month::April,
            5 => Month::May,
            6 => Month::June,
            7 => Month::July,
            8 => Month::August,
            9 => Month::September,
            10 => Month::October,
            11 => Month::November,
            12 => Month::December,
            _ => return None,
        };
        Date::from_calendar_date(year, month, day).ok()
    }

    fn parse_month(value: &str) -> Option<Month> {
        match value.to_lowercase().as_str() {
            "jan" | "january" => Some(Month::January),
            "feb" | "february" => Some(Month::February),
            "mar" | "march" => Some(Month::March),
            "apr" | "april" => Some(Month::April),
            "may" => Some(Month::May),
            "jun" | "june" => Some(Month::June),
            "jul" | "july" => Some(Month::July),
            "aug" | "august" => Some(Month::August),
            "sep" | "sept" | "september" => Some(Month::September),
            "oct" | "october" => Some(Month::October),
            "nov" | "november" => Some(Month::November),
            "dec" | "december" => Some(Month::December),
            _ => None,
        }
    }

    fn board_summary(board: &Board) -> BoardSummary {
        let mut summary = BoardSummary::default();
        for column in &board.columns {
            let normalized_name = column.column_name.to_lowercase();
            let normalized_type = column.column_type.trim().to_lowercase();
            let task_count = column.tasks.len();
            summary.total += task_count;
            if matches!(normalized_type.as_str(), "done" | "complete")
                || normalized_name.contains("done")
                || normalized_name.contains("complete")
            {
                summary.done += task_count;
            }
            if normalized_type == "blocked" || normalized_name.contains("blocked") {
                summary.blocked += task_count;
            }
        }
        summary
    }

    fn cached_board_summary(&self, board: &Board) -> BoardSummary {
        if let Some((revision, summary)) = self.board_summary_cache.borrow().get(&board.board_id) {
            if *revision == self.workspace_data_revision {
                return *summary;
            }
        }
        let summary = Self::board_summary(board);
        self.board_summary_cache.borrow_mut().insert(
            board.board_id.clone(),
            (self.workspace_data_revision, summary),
        );
        summary
    }

    fn cached_board_filter(&self, board: &Board, filter: &FilterState) -> CachedBoardFilter {
        let signature = self.board_filter_signature(filter);
        if let Some(cached) = self.board_filter_cache.borrow().get(&board.board_id) {
            if cached.signature.as_ref() == Some(&signature) {
                return cached.clone();
            }
        }

        let mut cached = CachedBoardFilter {
            signature: Some(signature),
            matches: true,
            board_title_matches: false,
            column_query_matches: BTreeSet::new(),
            visible_column_indices: (0..board.columns.len()).collect(),
            visible_task_ids: board
                .columns
                .iter()
                .flat_map(|column| column.tasks.iter())
                .map(|task| task.task_id.clone())
                .collect(),
        };
        if self.filters_active() {
            cached.board_title_matches =
                filter.query_active && board.board_name.to_lowercase().contains(&filter.query);
            cached.visible_column_indices.clear();
            cached.visible_task_ids.clear();
            let mut column_title_matches = false;
            let mut meta_match = false;
            let mut task_match = false;
            for (column_index, column) in board.columns.iter().enumerate() {
                let column_name_matches = filter.query_active
                    && column.column_name.to_lowercase().contains(&filter.query);
                if column_name_matches {
                    cached.column_query_matches.insert(column_index);
                    column_title_matches = true;
                }
                let mut visible_task_count = 0usize;
                for task in &column.tasks {
                    let visible = if cached.board_title_matches || column_name_matches {
                        self.task_matches_meta_filters(task, filter)
                    } else {
                        self.task_matches_filters(task, filter)
                    };
                    if self.task_matches_meta_filters(task, filter) {
                        meta_match = true;
                    }
                    if self.task_matches_filters(task, filter) {
                        task_match = true;
                    }
                    if visible {
                        cached.visible_task_ids.insert(task.task_id.clone());
                        visible_task_count += 1;
                    }
                }
                if !(self.filters_active()
                    && visible_task_count == 0
                    && !(cached.board_title_matches || column_name_matches))
                {
                    cached.visible_column_indices.push(column_index);
                }
            }
            cached.matches = if filter.query_active {
                task_match
                    || ((cached.board_title_matches || column_title_matches)
                        && (meta_match || board.columns.is_empty()))
            } else {
                meta_match || board.columns.is_empty()
            };
        }
        self.board_filter_cache
            .borrow_mut()
            .insert(board.board_id.clone(), cached.clone());
        cached
    }

    fn column_accent(column: &Column, index: usize) -> Color32 {
        if let Some(color) = Self::parse_hex_color(&column.accent_color) {
            color
        } else {
            COLUMN_ACCENTS[index % COLUMN_ACCENTS.len()]
        }
    }

    fn parse_hex_color(value: &str) -> Option<Color32> {
        let trimmed = value.trim();
        if trimmed.len() != 7 || !trimmed.starts_with('#') {
            return None;
        }
        let bytes = trimmed.as_bytes();
        let parse_pair = |left: u8, right: u8| -> Option<u8> {
            let value = |raw: u8| -> Option<u8> {
                match raw {
                    b'0'..=b'9' => Some(raw - b'0'),
                    b'a'..=b'f' => Some(raw - b'a' + 10),
                    b'A'..=b'F' => Some(raw - b'A' + 10),
                    _ => None,
                }
            };
            Some((value(left)? << 4) | value(right)?)
        };
        Some(Color32::from_rgb(
            parse_pair(bytes[1], bytes[2])?,
            parse_pair(bytes[3], bytes[4])?,
            parse_pair(bytes[5], bytes[6])?,
        ))
    }

    fn priority_color(priority: &str) -> Color32 {
        match priority.trim().to_lowercase().as_str() {
            "urgent" => Color32::from_rgb(176, 46, 46),
            "high" => MATTE_THEME.danger,
            "medium" => COLUMN_ACCENTS[2],
            "low" => MATTE_THEME.success,
            _ => MATTE_THEME.text_secondary,
        }
    }

    fn render_badge(ui: &mut egui::Ui, label: impl Into<String>, accent: Color32) {
        badge_frame(accent).show(ui, |ui| {
            ui.label(
                RichText::new(label.into())
                    .size(10.5)
                    .color(MATTE_THEME.text_primary)
                    .monospace()
                    .strong(),
            );
        });
    }

    fn render_task_field_label(ui: &mut egui::Ui, label: &str) {
        ui.label(
            RichText::new(label)
                .size(10.5)
                .color(MATTE_THEME.text_muted)
                .strong(),
        );
    }

    fn with_scaled_card_ui<R>(
        ui: &mut egui::Ui,
        scale: f32,
        add_contents: impl FnOnce(&mut egui::Ui) -> R,
    ) -> R {
        ui.scope(|ui| {
            let style = ui.style_mut();
            style.text_styles.insert(
                TextStyle::Body,
                FontId::new(13.0 * scale, FontFamily::Proportional),
            );
            style.text_styles.insert(
                TextStyle::Button,
                FontId::new(12.0 * scale, FontFamily::Proportional),
            );
            style.text_styles.insert(
                TextStyle::Monospace,
                FontId::new(12.0 * scale, FontFamily::Monospace),
            );
            style.text_styles.insert(
                TextStyle::Small,
                FontId::new(11.0 * scale, FontFamily::Proportional),
            );
            style.text_styles.insert(
                TextStyle::Heading,
                FontId::new(15.0 * scale, FontFamily::Proportional),
            );
            add_contents(ui)
        })
        .inner
    }

    fn move_task_to_index(
        board: &mut Board,
        task_id: &str,
        target_column_id: &str,
        target_index: usize,
    ) -> bool {
        let Some((source_column_index, source_task_index)) = board
            .columns
            .iter()
            .enumerate()
            .find_map(|(column_index, column)| {
                column
                    .tasks
                    .iter()
                    .position(|task| task.task_id == task_id)
                    .map(|task_index| (column_index, task_index))
            })
        else {
            return false;
        };
        let Some(target_column_index) = board
            .columns
            .iter()
            .position(|column| column.column_id == target_column_id)
        else {
            return false;
        };
        let mut insert_at = target_index.min(board.columns[target_column_index].tasks.len());
        if source_column_index == target_column_index && source_task_index < insert_at {
            insert_at = insert_at.saturating_sub(1);
        }
        if source_column_index == target_column_index && source_task_index == insert_at {
            return false;
        }
        let task = board.columns[source_column_index]
            .tasks
            .remove(source_task_index);
        board.columns[target_column_index]
            .tasks
            .insert(insert_at, task);
        true
    }

    fn adaptive_column_width(viewport_width: f32, column_count: usize, spacing: f32) -> f32 {
        const MIN_COLUMN_WIDTH: f32 = 300.0;
        const MAX_EXPANSION_COLUMN_COUNT: f32 = 3.0;

        if column_count == 0 {
            return MIN_COLUMN_WIDTH;
        }

        let usable_width =
            (viewport_width - ((column_count.saturating_sub(1) as f32) * spacing)).max(0.0);
        let expansion_cap_width = usable_width / MAX_EXPANSION_COLUMN_COUNT.max(1.0);
        let preferred_width = (usable_width / (column_count as f32)).max(MIN_COLUMN_WIDTH);
        preferred_width
            .min(expansion_cap_width.max(MIN_COLUMN_WIDTH))
            .round()
    }

    #[allow(dead_code)]
    fn render_markdown_preview_inline(
        ui: &mut egui::Ui,
        workspace_root: &Path,
        text: &str,
        max_width: f32,
        text_color: Color32,
        secondary_color: Color32,
    ) {
        let mut in_code_block = false;
        let mut code_lines = Vec::<String>::new();
        let flush_code_block = |ui: &mut egui::Ui, lines: &mut Vec<String>| {
            if lines.is_empty() {
                return;
            }
            task_content_frame().show(ui, |ui| {
                let code = lines.join("\n");
                ui.add_sized(
                    [max_width, 0.0],
                    egui::Label::new(RichText::new(code).monospace().size(11.5).color(text_color))
                        .wrap(),
                );
            });
            ui.add_space(4.0);
            lines.clear();
        };

        for raw_line in text.lines() {
            let line = raw_line.trim_end();
            let trimmed = line.trim();
            if trimmed.starts_with("```") {
                if in_code_block {
                    flush_code_block(ui, &mut code_lines);
                    in_code_block = false;
                } else {
                    in_code_block = true;
                }
                continue;
            }
            if in_code_block {
                code_lines.push(line.to_string());
                continue;
            }
            if trimmed.is_empty() {
                ui.add_space(3.0);
                continue;
            }
            if let Some(captures) = Self::markdown_image_regex().captures(trimmed) {
                let alt_text = captures
                    .name("alt")
                    .map(|value| value.as_str().trim())
                    .unwrap_or("Image");
                let Some(path_match) = captures.name("path") else {
                    continue;
                };
                if let Some(image_path) =
                    Self::resolve_markdown_image_path(workspace_root, path_match.as_str())
                {
                    let uri = format!(
                        "file://{}",
                        image_path.display().to_string().replace('\\', "/")
                    );
                    ui.add(
                        egui::Image::from_uri(uri)
                            .max_width(max_width)
                            .maintain_aspect_ratio(true),
                    );
                    if !alt_text.is_empty() {
                        ui.label(
                            RichText::new(alt_text)
                                .size(11.0)
                                .color(secondary_color)
                                .italics(),
                        );
                    }
                    ui.add_space(4.0);
                    continue;
                }
            }
            if let Some(rest) = trimmed.strip_prefix("### ") {
                ui.add_sized(
                    [max_width, 0.0],
                    egui::Label::new(RichText::new(rest).size(13.0).strong().color(text_color))
                        .wrap(),
                );
                continue;
            }
            if let Some(rest) = trimmed.strip_prefix("## ") {
                ui.add_sized(
                    [max_width, 0.0],
                    egui::Label::new(RichText::new(rest).size(14.0).strong().color(text_color))
                        .wrap(),
                );
                continue;
            }
            if let Some(rest) = trimmed.strip_prefix("# ") {
                ui.add_sized(
                    [max_width, 0.0],
                    egui::Label::new(RichText::new(rest).size(15.0).strong().color(text_color))
                        .wrap(),
                );
                continue;
            }
            if let Some(rest) = trimmed
                .strip_prefix("- [ ] ")
                .or_else(|| trimmed.strip_prefix("* [ ] "))
            {
                ui.horizontal_top(|ui| {
                    ui.label(RichText::new("[ ]").monospace().color(secondary_color));
                    ui.add_sized(
                        [max_width - 30.0, 0.0],
                        egui::Label::new(RichText::new(rest).color(text_color)).wrap(),
                    );
                });
                continue;
            }
            if let Some(rest) = trimmed
                .strip_prefix("- [x] ")
                .or_else(|| trimmed.strip_prefix("* [x] "))
            {
                ui.horizontal_top(|ui| {
                    ui.label(RichText::new("[x]").monospace().color(secondary_color));
                    ui.add_sized(
                        [max_width - 30.0, 0.0],
                        egui::Label::new(RichText::new(rest).color(text_color)).wrap(),
                    );
                });
                continue;
            }
            if let Some(rest) = trimmed
                .strip_prefix("- ")
                .or_else(|| trimmed.strip_prefix("* "))
            {
                ui.horizontal_top(|ui| {
                    ui.label(RichText::new("•").color(secondary_color));
                    ui.add_sized(
                        [max_width - 18.0, 0.0],
                        egui::Label::new(RichText::new(rest).color(text_color)).wrap(),
                    );
                });
                continue;
            }
            if let Some(rest) = trimmed.strip_prefix("> ") {
                ui.add_sized(
                    [max_width, 0.0],
                    egui::Label::new(RichText::new(rest).italics().color(secondary_color)).wrap(),
                );
                continue;
            }
            ui.add_sized(
                [max_width, 0.0],
                egui::Label::new(RichText::new(trimmed).color(text_color)).wrap(),
            );
        }
        if in_code_block {
            flush_code_block(ui, &mut code_lines);
        }
    }

    fn parse_markdown_render_blocks(workspace_root: &Path, text: &str) -> Vec<MarkdownRenderBlock> {
        let mut blocks = Vec::new();
        let mut in_code_block = false;
        let mut code_lines = Vec::<String>::new();
        let flush_code_block = |blocks: &mut Vec<MarkdownRenderBlock>, lines: &mut Vec<String>| {
            if lines.is_empty() {
                return;
            }
            blocks.push(MarkdownRenderBlock::CodeBlock(lines.join("\n")));
            lines.clear();
        };

        for raw_line in text.lines() {
            let line = raw_line.trim_end();
            let trimmed = line.trim();
            if trimmed.starts_with("```") {
                if in_code_block {
                    flush_code_block(&mut blocks, &mut code_lines);
                    in_code_block = false;
                } else {
                    in_code_block = true;
                }
                continue;
            }
            if in_code_block {
                code_lines.push(line.to_string());
                continue;
            }
            if trimmed.is_empty() {
                blocks.push(MarkdownRenderBlock::Spacer);
                continue;
            }
            if let Some(captures) = Self::markdown_image_regex().captures(trimmed) {
                let alt_text = captures
                    .name("alt")
                    .map(|value| value.as_str().trim())
                    .unwrap_or("Image");
                if let Some(path_match) = captures.name("path") {
                    if let Some(image_path) =
                        Self::resolve_markdown_image_path(workspace_root, path_match.as_str())
                    {
                        let uri = format!(
                            "file://{}",
                            image_path.display().to_string().replace('\\', "/")
                        );
                        blocks.push(MarkdownRenderBlock::Image {
                            alt_text: alt_text.to_string(),
                            uri,
                        });
                        continue;
                    }
                }
            }
            if let Some(rest) = trimmed.strip_prefix("### ") {
                blocks.push(MarkdownRenderBlock::Heading {
                    level: 3,
                    text: rest.to_string(),
                });
                continue;
            }
            if let Some(rest) = trimmed.strip_prefix("## ") {
                blocks.push(MarkdownRenderBlock::Heading {
                    level: 2,
                    text: rest.to_string(),
                });
                continue;
            }
            if let Some(rest) = trimmed.strip_prefix("# ") {
                blocks.push(MarkdownRenderBlock::Heading {
                    level: 1,
                    text: rest.to_string(),
                });
                continue;
            }
            if let Some(rest) = trimmed
                .strip_prefix("- [ ] ")
                .or_else(|| trimmed.strip_prefix("* [ ] "))
            {
                blocks.push(MarkdownRenderBlock::Checkbox {
                    checked: false,
                    text: rest.to_string(),
                });
                continue;
            }
            if let Some(rest) = trimmed
                .strip_prefix("- [x] ")
                .or_else(|| trimmed.strip_prefix("* [x] "))
            {
                blocks.push(MarkdownRenderBlock::Checkbox {
                    checked: true,
                    text: rest.to_string(),
                });
                continue;
            }
            if let Some(rest) = trimmed
                .strip_prefix("- ")
                .or_else(|| trimmed.strip_prefix("* "))
            {
                blocks.push(MarkdownRenderBlock::Bullet(rest.to_string()));
                continue;
            }
            if let Some(rest) = trimmed.strip_prefix("> ") {
                blocks.push(MarkdownRenderBlock::Quote(rest.to_string()));
                continue;
            }
            blocks.push(MarkdownRenderBlock::Paragraph(trimmed.to_string()));
        }
        if in_code_block {
            flush_code_block(&mut blocks, &mut code_lines);
        }
        blocks
    }

    fn render_markdown_preview(
        ui: &mut egui::Ui,
        blocks: &[MarkdownRenderBlock],
        max_width: f32,
        text_color: Color32,
        secondary_color: Color32,
    ) {
        for block in blocks {
            match block {
                MarkdownRenderBlock::Spacer => {
                    ui.add_space(3.0);
                }
                MarkdownRenderBlock::CodeBlock(code) => {
                    task_content_frame().show(ui, |ui| {
                        ui.add_sized(
                            [max_width, 0.0],
                            egui::Label::new(
                                RichText::new(code).monospace().size(11.5).color(text_color),
                            )
                            .wrap(),
                        );
                    });
                    ui.add_space(4.0);
                }
                MarkdownRenderBlock::Image { alt_text, uri } => {
                    ui.add(
                        egui::Image::from_uri(uri.as_str())
                            .max_width(max_width)
                            .maintain_aspect_ratio(true),
                    );
                    if !alt_text.is_empty() {
                        ui.label(
                            RichText::new(alt_text)
                                .size(11.0)
                                .color(secondary_color)
                                .italics(),
                        );
                    }
                    ui.add_space(4.0);
                }
                MarkdownRenderBlock::Heading { level, text } => {
                    let size = match level {
                        1 => 15.0,
                        2 => 14.0,
                        _ => 13.0,
                    };
                    ui.add_sized(
                        [max_width, 0.0],
                        egui::Label::new(RichText::new(text).size(size).strong().color(text_color))
                            .wrap(),
                    );
                }
                MarkdownRenderBlock::Checkbox { checked, text } => {
                    ui.horizontal_top(|ui| {
                        let label = if *checked { "[x]" } else { "[ ]" };
                        ui.label(RichText::new(label).monospace().color(secondary_color));
                        ui.add_sized(
                            [max_width - 30.0, 0.0],
                            egui::Label::new(RichText::new(text).color(text_color)).wrap(),
                        );
                    });
                }
                MarkdownRenderBlock::Bullet(text) => {
                    ui.horizontal_top(|ui| {
                        ui.label(RichText::new("-").color(secondary_color));
                        ui.add_sized(
                            [max_width - 18.0, 0.0],
                            egui::Label::new(RichText::new(text).color(text_color)).wrap(),
                        );
                    });
                }
                MarkdownRenderBlock::Quote(text) => {
                    ui.add_sized(
                        [max_width, 0.0],
                        egui::Label::new(RichText::new(text).italics().color(secondary_color))
                            .wrap(),
                    );
                }
                MarkdownRenderBlock::Paragraph(text) => {
                    ui.add_sized(
                        [max_width, 0.0],
                        egui::Label::new(RichText::new(text).color(text_color)).wrap(),
                    );
                }
            }
        }
    }

    fn render_task_markdown_preview(
        &self,
        ui: &mut egui::Ui,
        task: &Task,
        max_width: f32,
        text_color: Color32,
        secondary_color: Color32,
    ) {
        self.with_task_cache(task, |cache| {
            Self::render_markdown_preview(
                ui,
                &cache.markdown_blocks,
                max_width,
                text_color,
                secondary_color,
            );
        });
    }

    #[cfg(test)]
    fn task_preview_lines(text: &str) -> Vec<String> {
        const MAX_PREVIEW_LINES: usize = 4;
        let mut preview = Vec::new();
        for raw_line in text.lines() {
            let line = Self::normalize_preview_line(raw_line);
            if !line.is_empty() {
                preview.push(line);
                if preview.len() >= MAX_PREVIEW_LINES {
                    break;
                }
            }
        }
        preview
    }

    #[cfg(test)]
    fn normalize_preview_line(line: &str) -> String {
        const MAX_PREVIEW_CHARS: usize = 120;
        let mut value = line.trim().to_string();
        for prefix in ["- [ ] ", "- [x] ", "- ", "* ", "> "] {
            if value.starts_with(prefix) {
                value = value[prefix.len()..].trim().to_string();
                break;
            }
        }
        while value.starts_with('#') {
            value = value[1..].trim_start().to_string();
        }
        value = value.replace("**", "").replace("__", "").replace('`', "");
        let char_count = value.chars().count();
        if char_count > MAX_PREVIEW_CHARS {
            let mut truncated = value.chars().take(MAX_PREVIEW_CHARS).collect::<String>();
            truncated.push_str("...");
            truncated
        } else {
            value
        }
    }

    fn month_short(month: Month) -> &'static str {
        match month {
            Month::January => "Jan",
            Month::February => "Feb",
            Month::March => "Mar",
            Month::April => "Apr",
            Month::May => "May",
            Month::June => "Jun",
            Month::July => "Jul",
            Month::August => "Aug",
            Month::September => "Sep",
            Month::October => "Oct",
            Month::November => "Nov",
            Month::December => "Dec",
        }
    }

    fn add_category(&mut self) {
        let name = self.new_category_name.trim().to_string();
        if name.is_empty() {
            self.set_status("Category name cannot be empty", true);
            return;
        }
        if self
            .workspace
            .categories
            .iter()
            .any(|category| category.name.eq_ignore_ascii_case(&name))
        {
            self.set_status("Category already exists", true);
            return;
        }
        self.workspace.categories.push(crate::model::CategoryState {
            name: name.clone(),
            boards: Vec::new(),
        });
        self.mark_workspace_data_changed();
        self.selected_category = name.clone();
        self.new_category_name.clear();
        if let Err(err) = self.schedule_save_for_categories(vec![name], true) {
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status("Category created", false);
    }

    fn delete_selected_category(&mut self) {
        if !self.ensure_selected_category_writable("category deletion") {
            return;
        }
        if self
            .selected_category
            .eq_ignore_ascii_case(ARCHIVED_CATEGORY_NAME)
        {
            self.set_status("Archived category is reserved", true);
            return;
        }
        if self.workspace.categories.len() <= 2 {
            self.set_status("Keep at least one non-archived category", true);
            return;
        }
        let target_name = self.selected_category.clone();
        self.workspace
            .categories
            .retain(|category| !category.name.eq_ignore_ascii_case(&target_name));
        self.mark_workspace_data_changed();
        let target_dir = self.workspace_root().join(&target_name);
        if target_dir.exists() {
            let _ = fs::remove_dir_all(&target_dir);
        }
        self.ensure_selection();
        if let Err(err) = self.schedule_save_for_categories(Vec::<String>::new(), true) {
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status("Category deleted", false);
    }

    fn add_board(&mut self) {
        if !self.ensure_selected_category_writable("board creation") {
            return;
        }
        let preferred = if self.new_board_name.trim().is_empty() {
            String::from("New Board")
        } else {
            self.new_board_name.trim().to_string()
        };
        let new_board_id;
        {
            let Some(category) = self.selected_category_mut() else {
                self.set_status("No category selected", true);
                return;
            };
            let board_name = unique_board_name(&category.boards, &preferred);
            let mut board = Board::empty_named(&board_name);
            new_board_id = generate_board_id();
            board.board_id = new_board_id.clone();
            board.index = category.boards.len() as i32;
            category.boards.push(board);
        }
        self.mark_workspace_data_changed();
        self.selected_board_id = new_board_id;
        self.new_board_name.clear();
        if let Err(err) = self.schedule_selected_category_save(true) {
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status("Board created", false);
    }

    fn replace_selected_board(&mut self, board: Board) {
        let board_id = board.board_id.clone();
        if let Some(category) = self.selected_category_mut() {
            if let Some(existing) = category
                .boards
                .iter_mut()
                .find(|candidate| candidate.board_id == board_id)
            {
                *existing = board;
            }
        }
        self.mark_workspace_data_changed();
    }

    fn add_column_to_board(board: &mut Board, column_name: &str) {
        let normalized_name = if column_name.trim().is_empty() {
            "New Column".to_string()
        } else {
            column_name.trim().to_string()
        };
        board.columns.push(Column {
            column_id: generate_column_id(),
            column_name: normalized_name,
            position: board.columns.len() as i32,
            ..Default::default()
        });
    }

    fn apply_task_transfer(
        board: &mut Board,
        source_column: usize,
        task_id: &str,
        column_offset: i32,
    ) {
        if column_offset == 0 {
            return;
        }
        let destination = source_column as i32 + column_offset;
        if destination < 0 || destination as usize >= board.columns.len() {
            return;
        }
        let Some(task_index) = board.columns[source_column]
            .tasks
            .iter()
            .position(|task| task.task_id == task_id)
        else {
            return;
        };
        let task = board.columns[source_column].tasks.remove(task_index);
        board.columns[destination as usize].tasks.push(task);
    }

    fn duplicate_selected_board(&mut self) {
        if !self.ensure_selected_category_writable("board duplication") {
            return;
        }
        let Some(board) = self.selected_board_ref().cloned() else {
            self.set_status("No board selected", true);
            return;
        };
        let duplicate = {
            let Some(category) = self.selected_category_mut() else {
                return;
            };
            let mut duplicate = board;
            duplicate.board_id = generate_board_id();
            duplicate.board_name =
                unique_board_name(&category.boards, &format!("{} Copy", duplicate.board_name));
            duplicate.index = category.boards.len() as i32;
            category.boards.push(duplicate.clone());
            duplicate
        };
        self.mark_workspace_data_changed();
        self.selected_board_id = duplicate.board_id.clone();
        if let Err(err) = self.schedule_selected_category_save(true) {
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status("Board duplicated", false);
    }

    fn delete_selected_board(&mut self) {
        if !self.ensure_selected_category_writable("board deletion") {
            return;
        }
        let board_id = self.selected_board_id.clone();
        {
            let Some(category) = self.selected_category_mut() else {
                return;
            };
            category.boards.retain(|board| board.board_id != board_id);
        }
        self.mark_workspace_data_changed();
        self.prune_task_render_cache();
        self.ensure_selection();
        if let Err(err) = self.schedule_selected_category_save(true) {
            self.note_saved("Save failed");
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status("Board deleted", false);
    }

    fn archive_or_restore_selected_board(&mut self) {
        let selected_category = self.selected_category.clone();
        let Some(board) = self.selected_board_ref().cloned() else {
            return;
        };
        let target_category = if board.archived {
            if board.archived_from_category.trim().is_empty() {
                String::from("Later")
            } else {
                board.archived_from_category.clone()
            }
        } else {
            ARCHIVED_CATEGORY_NAME.to_string()
        };
        if let Err(err) = self.move_board_between_categories(
            &board.board_id,
            &selected_category,
            &target_category,
            !board.archived,
        ) {
            self.set_status(err.to_string(), true);
            return;
        }
        self.selected_category = target_category;
        self.ensure_selection();
        self.set_status(
            if board.archived {
                "Board restored"
            } else {
                "Board archived"
            },
            false,
        );
    }

    fn move_selected_board_to_category(&mut self, target_category: &str) {
        let source_category = self.selected_category.clone();
        let board_id = self.selected_board_id.clone();
        if target_category.eq_ignore_ascii_case(&source_category) {
            self.set_status("Board is already in that category", true);
            return;
        }
        if let Err(err) =
            self.move_board_between_categories(&board_id, &source_category, target_category, false)
        {
            self.set_status(err.to_string(), true);
            return;
        }
        self.selected_category = target_category.to_string();
        self.ensure_selection();
        self.set_status("Board moved", false);
    }

    fn move_board_between_categories(
        &mut self,
        board_id: &str,
        source_category: &str,
        target_category: &str,
        archive: bool,
    ) -> Result<()> {
        if !self.ensure_categories_writable(
            vec![source_category.to_string(), target_category.to_string()],
            "board move",
        ) {
            return Err(anyhow!("read-only lock blocks board move"));
        }
        let source_index = self
            .workspace
            .categories
            .iter()
            .position(|category| category.name.eq_ignore_ascii_case(source_category))
            .ok_or_else(|| anyhow!("source category not found"))?;
        let target_index = self.workspace.ensure_category(target_category);
        let mut board = {
            let source = &mut self.workspace.categories[source_index];
            let board_index = source
                .boards
                .iter()
                .position(|board| board.board_id == board_id)
                .ok_or_else(|| anyhow!("board not found"))?;
            source.boards.remove(board_index)
        };
        if archive {
            board.archived = true;
            board.archived_at = now_iso();
            board.archived_from_category = source_category.to_string();
        } else if source_category.eq_ignore_ascii_case(ARCHIVED_CATEGORY_NAME) {
            board.archived = false;
            board.archived_at.clear();
        }
        board.index = self.workspace.categories[target_index].boards.len() as i32;
        self.workspace.categories[target_index].boards.push(board);
        self.mark_workspace_data_changed();
        self.workspace.sort_all();
        self.schedule_save_for_categories(
            vec![
                source_category.to_string(),
                self.workspace.categories[target_index].name.clone(),
            ],
            true,
        )?;
        Ok(())
    }

    fn import_file_into_category(&mut self, file_path: &Path, target_category: &str) -> Result<()> {
        if !self.ensure_categories_writable(vec![target_category.to_string()], "import") {
            return Err(anyhow!("read-only lock blocks import"));
        }
        let imported = import_boards_from_file(file_path, &self.workspace_root())?;
        let category_index = self.workspace.ensure_category(target_category);
        let existing = self.workspace.categories[category_index].boards.clone();
        let mut boards = self.workspace.categories[category_index].boards.clone();
        for board in imported {
            let mut cloned = board.clone();
            cloned.board_id = generate_board_id();
            cloned.board_name = unique_board_name(&existing, &board.board_name);
            boards.push(cloned);
        }
        self.workspace.categories[category_index].boards = boards;
        self.mark_workspace_data_changed();
        self.workspace.sort_all();
        self.selected_category = self.workspace.categories[category_index].name.clone();
        self.ensure_selection();
        self.schedule_save_for_categories(
            vec![self.workspace.categories[category_index].name.clone()],
            true,
        )?;
        self.set_status("Import complete", false);
        Ok(())
    }

    fn export_selected_category(&mut self) {
        let Some(category) = self.selected_category_ref() else {
            return;
        };
        let Some(path) = FileDialog::new()
            .add_filter("json", &["json"])
            .set_file_name(format!("{}_boards.json", category.name))
            .save_file()
        else {
            return;
        };
        if let Err(err) = export_category_to_file(
            &category.boards,
            &category.name,
            &path,
            &self.workspace_root(),
        ) {
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status(format!("Category exported to {}", path.display()), false);
    }

    fn export_selected_board(&mut self) {
        let Some(board) = self.selected_board_ref() else {
            return;
        };
        let Some(path) = FileDialog::new()
            .add_filter("json", &["json"])
            .set_file_name(format!("{}.json", board.board_name.replace(' ', "_")))
            .save_file()
        else {
            return;
        };
        if let Err(err) = export_board_to_file(board, &path, &self.workspace_root()) {
            self.set_status(err.to_string(), true);
            return;
        }
        self.set_status(format!("Board exported to {}", path.display()), false);
    }

    fn backup_workspace_now(&mut self) {
        if let Err(err) = self.persist_all_now() {
            self.save_failed = true;
            self.note_saved("Save failed");
            self.note_backup("Backup failed");
            self.set_status(err.to_string(), true);
            return;
        }
        match create_backup(&self.workspace_root(), &self.backup_root()) {
            Ok(path) => {
                self.last_auto_backup_at = Instant::now();
                self.note_backup(format!(
                    "Backup {}",
                    path.file_name()
                        .and_then(|item| item.to_str())
                        .unwrap_or("created")
                ));
                self.set_status(format!("Backup created at {}", path.display()), false);
            }
            Err(err) => {
                self.note_backup("Backup failed");
                self.set_status(err.to_string(), true);
            }
        }
    }

    fn apply_settings_path_change(&mut self) {
        normalize_settings(&mut self.settings);
        self.store_paths = resolve_store_paths(self.runtime.app_dir_override.clone());
        if let Err(err) = save_settings(&self.store_paths, &self.settings) {
            self.set_status(err.to_string(), true);
            return;
        }
        self.start_workspace_load("Refreshing workspace...");
        self.note_saved("Settings applied");
    }

    fn render_title_bar(&mut self, ctx: &egui::Context) {
        egui::TopBottomPanel::top("title_bar")
            .frame(title_bar_frame())
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.label(
                        RichText::new("[]")
                            .size(11.0)
                            .color(MATTE_THEME.text_secondary),
                    );
                    ui.add_space(4.0);
                    ui.label(
                        RichText::new("KANBAN PMS")
                            .size(21.0)
                            .color(MATTE_THEME.text_primary)
                            .strong(),
                    );
                    ui.add_space(8.0);
                    ui.label(
                        RichText::new(self.selected_category.to_uppercase())
                            .size(11.0)
                            .color(MATTE_THEME.text_secondary)
                            .strong(),
                    );
                });
            });
    }

    fn render_menu_row(&mut self, ctx: &egui::Context) {
        egui::TopBottomPanel::top("menu_row")
            .frame(menu_row_frame())
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.add_enabled_ui(!self.is_workspace_loading(), |ui| {
                        ui.menu_button("File", |ui| {
                            if ui.button("Save All").clicked() {
                                match self.persist_all_now() {
                                    Ok(()) => self.set_status("All changes saved", false),
                                    Err(err) => {
                                        self.save_failed = true;
                                        self.note_saved("Save failed");
                                        self.set_status(err.to_string(), true);
                                    }
                                }
                                ui.close();
                            }
                            if ui.button("Import JSON...").clicked() {
                                if let Some(file_path) =
                                    FileDialog::new().add_filter("json", &["json"]).pick_file()
                                {
                                    let target_category = self.selected_category.clone();
                                    if let Err(err) =
                                        self.import_file_into_category(&file_path, &target_category)
                                    {
                                        self.set_status(err.to_string(), true);
                                    }
                                }
                                ui.close();
                            }
                            if ui.button("Export Category").clicked() {
                                self.export_selected_category();
                                ui.close();
                            }
                            if ui.button("Export Selected Board").clicked() {
                                self.export_selected_board();
                                ui.close();
                            }
                            if ui.button("Save Selected Board as Template").clicked() {
                                self.save_selected_board_as_template();
                                ui.close();
                            }
                            if ui.button("Create Board from Template").clicked() {
                                self.create_board_from_template();
                                ui.close();
                            }
                            if ui.button("Backup Now").clicked() {
                                self.backup_workspace_now();
                                ui.close();
                            }
                        });
                        ui.menu_button("Category", |ui| {
                            ui.add(
                                TextEdit::singleline(&mut self.new_category_name)
                                    .desired_width(180.0)
                                    .hint_text("New category"),
                            );
                            if ui.button("Add Category").clicked() {
                                if self.new_category_name.trim().is_empty() {
                                    self.new_category_name = String::from("New Category");
                                }
                                self.add_category();
                                ui.close();
                            }
                            if ui.button("Delete Current Category").clicked() {
                                self.request_delete_selected_category();
                                ui.close();
                            }
                        });
                        ui.menu_button("View", |ui| {
                            if ui
                                .checkbox(&mut self.show_archived_tasks, "Show Archived Cards")
                                .clicked()
                            {
                                ui.close();
                            }
                            if ui.button("Expand All Boards").clicked() {
                                self.expand_all_boards();
                                ui.close();
                            }
                            if ui.button("Collapse All Boards").clicked() {
                                self.collapse_all_boards();
                                ui.close();
                            }
                            if ui
                                .checkbox(&mut self.settings.show_sidebar, "Show Sidebar")
                                .changed()
                            {
                                self.queue_settings_save(false);
                                ui.close();
                            }
                        });
                        ui.menu_button("Style", |ui| {
                            if ui.button("Workspace Settings").clicked() {
                                self.show_settings_window = true;
                                ui.close();
                            }
                            ui.separator();
                            ui.label(
                                RichText::new("Theme")
                                    .size(10.5)
                                    .color(MATTE_THEME.text_muted)
                                    .strong(),
                            );
                            for theme_name in THEME_NAMES {
                                if ui
                                    .selectable_value(
                                        &mut self.settings.theme_name,
                                        theme_name.to_string(),
                                        Self::format_appearance_label(theme_name),
                                    )
                                    .changed()
                                {
                                    self.apply_appearance_settings(ctx);
                                }
                            }
                            ui.separator();
                            ui.label(
                                RichText::new("Layout Preset")
                                    .size(10.5)
                                    .color(MATTE_THEME.text_muted)
                                    .strong(),
                            );
                            for preset_name in STYLE_PRESET_NAMES {
                                let label = if preset_name.eq_ignore_ascii_case("default") {
                                    String::from("Default")
                                } else {
                                    Self::format_appearance_label(preset_name)
                                };
                                if ui
                                    .selectable_value(
                                        &mut self.settings.style_preset,
                                        preset_name.to_string(),
                                        label,
                                    )
                                    .changed()
                                {
                                    self.apply_appearance_settings(ctx);
                                }
                            }
                            ui.separator();
                            if ui.button("Change Workspace").clicked() {
                                if let Some(path) = FileDialog::new().pick_folder() {
                                    self.settings.workspace_dir = path.display().to_string();
                                    self.apply_settings_path_change();
                                }
                                ui.close();
                            }
                            if ui.button("Clear Filters").clicked() {
                                self.search_query.clear();
                                self.priority_filter.clear();
                                self.due_filter.clear();
                                self.show_archived_tasks = false;
                                ui.close();
                            }
                        });
                    });
                    ui.add_space(10.0);
                    ui.label(
                        RichText::new(format!(
                            "Workspace: {}{}",
                            self.settings.workspace_dir,
                            if self.is_workspace_loading() {
                                " (loading)"
                            } else {
                                ""
                            }
                        ))
                        .size(11.0)
                        .color(MATTE_THEME.text_secondary),
                    );
                });
            });
    }

    fn render_toolbar_row(&mut self, ctx: &egui::Context) {
        let lock_info = self.selected_category_lock_info();
        let read_only = self.selected_category_read_only();
        egui::TopBottomPanel::top("toolbar_row")
            .frame(toolbar_row_frame())
            .show(ctx, |ui| {
                ui.add_enabled_ui(!self.is_workspace_loading(), |ui| {
                    ui.horizontal_wrapped(|ui| {
                        ui.add_sized(
                            [420.0, 28.0],
                            TextEdit::singleline(&mut self.search_query)
                                .id_salt(SEARCH_FIELD_ID)
                                .hint_text("Search boards, columns, cards"),
                        );
                        if ui
                            .add_enabled(
                                !read_only,
                                egui::Button::new(RichText::new("+").size(16.0))
                                    .fill(MATTE_THEME.surface_bg)
                                    .stroke(Stroke::new(1.0, MATTE_THEME.border)),
                            )
                            .clicked()
                        {
                            self.add_board();
                        }
                        if ui
                            .add(
                                egui::Button::new(RichText::new("Expand").size(11.5))
                                    .fill(MATTE_THEME.surface_bg)
                                    .stroke(Stroke::new(1.0, MATTE_THEME.border)),
                            )
                            .clicked()
                        {
                            self.expand_all_boards();
                        }
                        if ui
                            .add(
                                egui::Button::new(RichText::new("Collapse").size(11.5))
                                    .fill(MATTE_THEME.surface_bg)
                                    .stroke(Stroke::new(1.0, MATTE_THEME.border)),
                            )
                            .clicked()
                        {
                            self.collapse_all_boards();
                        }
                        egui::ComboBox::from_id_salt("priority_filter")
                            .selected_text(if self.priority_filter.is_empty() {
                                "Priority: All".to_string()
                            } else {
                                format!("Priority: {}", self.priority_filter)
                            })
                            .show_ui(ui, |ui| {
                                ui.selectable_value(
                                    &mut self.priority_filter,
                                    String::new(),
                                    "Priority: All",
                                );
                                ui.selectable_value(
                                    &mut self.priority_filter,
                                    String::from("urgent"),
                                    "Priority: Urgent",
                                );
                                ui.selectable_value(
                                    &mut self.priority_filter,
                                    String::from("high"),
                                    "Priority: High",
                                );
                                ui.selectable_value(
                                    &mut self.priority_filter,
                                    String::from("medium"),
                                    "Priority: Medium",
                                );
                                ui.selectable_value(
                                    &mut self.priority_filter,
                                    String::from("low"),
                                    "Priority: Low",
                                );
                            });
                        if ui
                            .add(
                                egui::Button::new(
                                    RichText::new(if self.settings.show_sidebar {
                                        "Hide Sidebar"
                                    } else {
                                        "Show Sidebar"
                                    })
                                    .size(11.5),
                                )
                                .fill(MATTE_THEME.surface_bg)
                                .stroke(Stroke::new(1.0, MATTE_THEME.border)),
                            )
                            .clicked()
                        {
                            self.toggle_sidebar();
                        }
                        egui::ComboBox::from_id_salt("due_filter")
                            .selected_text(if self.due_filter.is_empty() {
                                "Due: All".to_string()
                            } else {
                                format!("Due: {}", self.due_filter)
                            })
                            .show_ui(ui, |ui| {
                                ui.selectable_value(
                                    &mut self.due_filter,
                                    String::new(),
                                    "Due: All",
                                );
                                ui.selectable_value(
                                    &mut self.due_filter,
                                    String::from("overdue"),
                                    "Due: Overdue",
                                );
                                ui.selectable_value(
                                    &mut self.due_filter,
                                    String::from("today"),
                                    "Due: Today",
                                );
                                ui.selectable_value(
                                    &mut self.due_filter,
                                    String::from("upcoming"),
                                    "Due: Upcoming",
                                );
                                ui.selectable_value(
                                    &mut self.due_filter,
                                    String::from("none"),
                                    "Due: None",
                                );
                            });
                        if self.save_failed
                            && ui
                                .add(
                                    egui::Button::new(
                                        RichText::new("Retry Save")
                                            .size(11.0)
                                            .color(MATTE_THEME.danger),
                                    )
                                    .fill(MATTE_THEME.surface_bg)
                                    .stroke(Stroke::new(1.0, MATTE_THEME.danger)),
                                )
                                .clicked()
                        {
                            match self.persist_all_now() {
                                Ok(()) => self.set_status("All changes saved", false),
                                Err(err) => {
                                    self.save_failed = true;
                                    self.note_saved("Save failed");
                                    self.set_status(err.to_string(), true);
                                }
                            }
                        }
                        if lock_info.exists {
                            let label = if read_only {
                                "Read-only lock active"
                            } else if lock_info.is_stale {
                                "Stale lock detected"
                            } else {
                                "Lock details"
                            };
                            let color = if read_only {
                                MATTE_THEME.danger
                            } else {
                                MATTE_THEME.text_secondary
                            };
                            if ui
                                .add(
                                    egui::Button::new(RichText::new(label).size(11.0).color(color))
                                        .fill(MATTE_THEME.surface_bg)
                                        .stroke(Stroke::new(1.0, color)),
                                )
                                .clicked()
                            {
                                self.open_lock_window_for(self.selected_category.clone());
                            }
                        }
                        let undo_banner = self.deleted_task_undo.as_ref().and_then(|undo| {
                            if undo.expires_at > Instant::now() {
                                Some(undo.message.clone())
                            } else {
                                None
                            }
                        });
                        if let Some(message) = undo_banner {
                            if ui
                                .add(
                                    egui::Button::new(
                                        RichText::new(format!("{}  Undo", message))
                                            .size(11.0)
                                            .color(MATTE_THEME.text_primary),
                                    )
                                    .fill(blend_colors(
                                        MATTE_THEME.surface_bg,
                                        MATTE_THEME.success,
                                        0.20,
                                    ))
                                    .stroke(Stroke::new(1.0, MATTE_THEME.success)),
                                )
                                .clicked()
                            {
                                self.undo_last_deleted_task();
                            }
                        }
                        ui.label(
                            RichText::new(&self.save_status)
                                .size(11.0)
                                .color(MATTE_THEME.text_secondary),
                        );
                        ui.label(
                            RichText::new(&self.backup_status)
                                .size(11.0)
                                .color(MATTE_THEME.text_secondary),
                        );
                    });
                });
            });
    }

    fn render_categories_panel(&mut self, ctx: &egui::Context) {
        egui::SidePanel::left("categories")
            .resizable(true)
            .default_width(172.0)
            .min_width(152.0)
            .max_width(240.0)
            .frame(sidebar_frame())
            .show(ctx, |ui| {
                ui.label(
                    RichText::new("CATEGORIES")
                        .size(12.0)
                        .color(MATTE_THEME.text_secondary)
                        .strong(),
                );
                ui.add_space(8.0);
                ui.add_enabled_ui(!self.is_workspace_loading(), |ui| {
                    ScrollArea::vertical()
                        .auto_shrink([false, false])
                        .show(ui, |ui| {
                            let category_names: Vec<String> = self
                                .workspace
                                .categories
                                .iter()
                                .map(|item| item.name.clone())
                                .collect();
                            for category_name in category_names {
                                let selected =
                                    self.selected_category.eq_ignore_ascii_case(&category_name);
                                let fill = if selected {
                                    blend_colors(
                                        MATTE_THEME.sidebar_bg,
                                        MATTE_THEME.text_primary,
                                        0.08,
                                    )
                                } else {
                                    MATTE_THEME.sidebar_bg
                                };
                                let stroke = if selected {
                                    Stroke::new(1.0, MATTE_THEME.border_strong)
                                } else {
                                    Stroke::new(1.0, MATTE_THEME.border)
                                };
                                if ui
                                    .add(
                                        egui::Button::new(
                                            RichText::new(&category_name).size(13.0).color(
                                                if selected {
                                                    MATTE_THEME.text_primary
                                                } else {
                                                    MATTE_THEME.text_secondary
                                                },
                                            ),
                                        )
                                        .fill(fill)
                                        .stroke(stroke),
                                    )
                                    .clicked()
                                {
                                    self.selected_category = category_name.clone();
                                    self.ensure_selection();
                                }
                                ui.add_space(2.0);
                            }
                        });
                });
                ui.add_space(8.0);
                ui.separator();
                ui.add_space(6.0);
                ui.label(
                    RichText::new("ACTIONS")
                        .size(12.0)
                        .color(MATTE_THEME.text_secondary)
                        .strong(),
                );
                ui.add_space(6.0);
                ui.add(
                    TextEdit::singleline(&mut self.new_category_name)
                        .desired_width(f32::INFINITY)
                        .hint_text("New category"),
                );
                ui.add_enabled_ui(!self.is_workspace_loading(), |ui| {
                    ui.horizontal(|ui| {
                        if ui
                            .add(
                                egui::Button::new(RichText::new("+").size(18.0))
                                    .fill(MATTE_THEME.surface_bg)
                                    .stroke(Stroke::new(1.0, MATTE_THEME.border)),
                            )
                            .clicked()
                        {
                            if self.new_category_name.trim().is_empty() {
                                self.new_category_name = String::from("New Category");
                            }
                            self.add_category();
                        }
                        let delete_enabled = !self
                            .selected_category
                            .eq_ignore_ascii_case(ARCHIVED_CATEGORY_NAME);
                        if ui
                            .add_enabled(
                                delete_enabled,
                                egui::Button::new(
                                    RichText::new("Delete").color(MATTE_THEME.danger),
                                )
                                .fill(MATTE_THEME.surface_bg)
                                .stroke(Stroke::new(1.0, MATTE_THEME.danger)),
                            )
                            .clicked()
                        {
                            self.request_delete_selected_category();
                        }
                    });
                });
            });
    }

    fn render_board_workspace(&mut self, ctx: &egui::Context) {
        egui::CentralPanel::default()
            .frame(panel_frame())
            .show(ctx, |ui| {
                if self.workspace_load.is_some() && self.workspace.categories.is_empty() {
                    ui.centered_and_justified(|ui| {
                        ui.label(
                            RichText::new("Loading workspace...").color(MATTE_THEME.text_secondary),
                        );
                    });
                    return;
                }

                let Some(category_index) = self.selected_category_index() else {
                    ui.centered_and_justified(|ui| {
                        ui.label(
                            RichText::new("No category selected").color(MATTE_THEME.text_secondary),
                        );
                    });
                    return;
                };

                let category_name = self.workspace.categories[category_index].name.clone();
                let lock_info = self.category_lock_info(&category_name);
                let read_only = lock_info.exists && lock_info.is_active;
                let has_boards = !self.workspace.categories[category_index].boards.is_empty();
                let column_names = self.current_category_column_names(category_index);
                let move_options: Vec<String> = self
                    .workspace
                    .categories
                    .iter()
                    .filter(|category| !category.name.eq_ignore_ascii_case(&category_name))
                    .map(|category| category.name.clone())
                    .collect();
                let filter = self.current_filter_state();
                let mut sort_preference = self.board_sort_preference(&category_name);
                let visible_board_indices =
                    self.ordered_visible_board_indices(category_index, &filter);

                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(category_name.to_uppercase())
                            .size(12.0)
                            .color(MATTE_THEME.text_secondary)
                            .strong(),
                    );
                    ui.add_space(8.0);
                    ui.label(
                        RichText::new(format!(
                            "{} boards",
                            self.workspace.categories[category_index].boards.len()
                        ))
                        .size(11.0)
                        .color(MATTE_THEME.text_muted),
                    );
                    if read_only {
                        Self::render_badge(ui, "Read-only", MATTE_THEME.danger);
                        if ui
                            .add(
                                egui::Button::new(
                                    RichText::new("Lock Details")
                                        .size(10.5)
                                        .color(MATTE_THEME.danger),
                                )
                                .fill(MATTE_THEME.surface_bg)
                                .stroke(Stroke::new(1.0, MATTE_THEME.danger)),
                            )
                            .clicked()
                        {
                            self.open_lock_window_for(category_name.clone());
                        }
                    }
                    ui.add_space(10.0);
                    egui::ComboBox::from_id_salt(format!("board-sort-mode-{}", category_name))
                        .selected_text(format!(
                            "Sort: {}",
                            Self::board_sort_mode_label(&sort_preference.mode)
                        ))
                        .show_ui(ui, |ui| {
                            ui.selectable_value(
                                &mut sort_preference.mode,
                                BOARD_SORT_MODE_MANUAL.to_string(),
                                "Manual",
                            );
                            ui.selectable_value(
                                &mut sort_preference.mode,
                                BOARD_SORT_MODE_TODO.to_string(),
                                "Todo",
                            );
                            ui.selectable_value(
                                &mut sort_preference.mode,
                                BOARD_SORT_MODE_IN_PROGRESS.to_string(),
                                "In Progress",
                            );
                            ui.selectable_value(
                                &mut sort_preference.mode,
                                BOARD_SORT_MODE_SELECTED_COLUMN.to_string(),
                                "Selected Column",
                            );
                        });
                    if sort_preference.mode == BOARD_SORT_MODE_SELECTED_COLUMN {
                        egui::ComboBox::from_id_salt(format!(
                            "board-sort-column-{}",
                            category_name
                        ))
                        .selected_text(if sort_preference.selected_column_name.trim().is_empty() {
                            "Column: Select".to_string()
                        } else {
                            format!("Column: {}", sort_preference.selected_column_name)
                        })
                        .show_ui(ui, |ui| {
                            for column_name in &column_names {
                                ui.selectable_value(
                                    &mut sort_preference.selected_column_name,
                                    column_name.clone(),
                                    column_name,
                                );
                            }
                        });
                    }
                });
                ui.add_space(6.0);
                if sort_preference.mode == BOARD_SORT_MODE_SELECTED_COLUMN
                    && sort_preference.selected_column_name.trim().is_empty()
                    && !column_names.is_empty()
                {
                    sort_preference.selected_column_name = column_names[0].clone();
                    self.set_board_sort_preference(&category_name, sort_preference.clone());
                } else if sort_preference != self.board_sort_preference(&category_name) {
                    self.set_board_sort_preference(&category_name, sort_preference.clone());
                }

                #[derive(Clone)]
                enum PendingBoardCommand {
                    Duplicate(String),
                    Delete(String),
                    ArchiveToggle(String),
                    Move(String, String),
                    MoveUp(String),
                    MoveDown(String),
                    SaveTemplate(String),
                }

                let mut pending_commands = Vec::<PendingBoardCommand>::new();
                let mut dirty = false;
                let total_visible_boards = visible_board_indices.len();

                ScrollArea::vertical()
                    .auto_shrink([false, false])
                    .show_viewport(ui, |ui, viewport| {
                        let estimated_heights: Vec<f32> = visible_board_indices
                            .iter()
                            .map(|board_index| {
                                self.workspace.categories[category_index]
                                    .boards
                                    .get(*board_index)
                                    .and_then(|board| {
                                        self.board_height_cache.get(&board.board_id).copied()
                                    })
                                    .unwrap_or(DEFAULT_BOARD_ESTIMATED_HEIGHT)
                            })
                            .collect();
                        let total_estimated_height: f32 = estimated_heights.iter().sum();
                        ui.set_height(total_estimated_height.max(0.0));

                        let mut start_index = 0usize;
                        let mut start_y = 0.0;
                        while start_index < estimated_heights.len()
                            && start_y + estimated_heights[start_index] < viewport.min.y
                        {
                            start_y += estimated_heights[start_index];
                            start_index += 1;
                        }
                        start_index = start_index.saturating_sub(BOARD_VIEWPORT_OVERSCAN);
                        start_y = estimated_heights[..start_index].iter().sum();

                        let mut end_index = start_index;
                        let mut visible_height = 0.0;
                        while end_index < estimated_heights.len()
                            && start_y + visible_height < viewport.max.y
                        {
                            visible_height += estimated_heights[end_index];
                            end_index += 1;
                        }
                        end_index =
                            (end_index + BOARD_VIEWPORT_OVERSCAN).min(visible_board_indices.len());
                        visible_height = estimated_heights[start_index..end_index]
                            .iter()
                            .sum::<f32>()
                            .max(1.0);

                        let rect = egui::Rect::from_x_y_ranges(
                            ui.max_rect().x_range(),
                            (ui.max_rect().top() + start_y)
                                ..=(ui.max_rect().top() + start_y + visible_height),
                        );
                        ui.scope_builder(egui::UiBuilder::new().max_rect(rect), |viewport_ui| {
                            viewport_ui.skip_ahead_auto_ids(start_index);
                            for &board_index in &visible_board_indices[start_index..end_index] {
                                let Some(board) = self.workspace.categories[category_index]
                                    .boards
                                    .get(board_index)
                                    .cloned()
                                else {
                                    continue;
                                };
                                let board_id = board.board_id.clone();
                                let can_move_up =
                                    self.can_move_board_in_selected_category(&board_id, -1);
                                let can_move_down =
                                    self.can_move_board_in_selected_category(&board_id, 1);
                                let cached_filter = self.cached_board_filter(&board, &filter);
                                let summary = self.cached_board_summary(&board);
                                let outcome = self.render_board_card(
                                    viewport_ui,
                                    board,
                                    &filter,
                                    &cached_filter,
                                    summary,
                                    &move_options,
                                    sort_preference.mode == BOARD_SORT_MODE_MANUAL,
                                    can_move_up,
                                    can_move_down,
                                    read_only,
                                );
                                self.board_height_cache.insert(
                                    board_id.clone(),
                                    (outcome.rendered_height + BOARD_CARD_VERTICAL_SPACING)
                                        .max(96.0),
                                );
                                if let Some(updated_board) = outcome.updated_board {
                                    self.selected_board_id = updated_board.board_id.clone();
                                    self.replace_selected_board(updated_board);
                                    dirty = true;
                                }
                                if outcome.duplicate {
                                    pending_commands
                                        .push(PendingBoardCommand::Duplicate(board_id.clone()));
                                }
                                if outcome.delete {
                                    pending_commands
                                        .push(PendingBoardCommand::Delete(board_id.clone()));
                                }
                                if outcome.archive_toggle {
                                    pending_commands
                                        .push(PendingBoardCommand::ArchiveToggle(board_id.clone()));
                                }
                                if let Some(target) = outcome.move_target {
                                    pending_commands
                                        .push(PendingBoardCommand::Move(board_id.clone(), target));
                                }
                                if outcome.move_up {
                                    pending_commands
                                        .push(PendingBoardCommand::MoveUp(board_id.clone()));
                                }
                                if outcome.move_down {
                                    pending_commands
                                        .push(PendingBoardCommand::MoveDown(board_id.clone()));
                                }
                                if outcome.save_template {
                                    pending_commands
                                        .push(PendingBoardCommand::SaveTemplate(board_id.clone()));
                                }
                                viewport_ui.add_space(BOARD_CARD_VERTICAL_SPACING);
                            }
                        });
                    });

                if dirty {
                    self.mark_workspace_data_changed();
                    self.workspace.sort_all();
                    match self.schedule_selected_category_save(false) {
                        Ok(_) => {
                            self.set_status("Board changes queued", false);
                        }
                        Err(err) => {
                            self.note_saved("Save failed");
                            self.set_status(err.to_string(), true);
                        }
                    }
                }

                for command in pending_commands {
                    match command {
                        PendingBoardCommand::Duplicate(board_id) => {
                            self.selected_board_id = board_id;
                            self.duplicate_selected_board();
                        }
                        PendingBoardCommand::Delete(board_id) => {
                            self.selected_board_id = board_id;
                            self.request_delete_selected_board();
                        }
                        PendingBoardCommand::ArchiveToggle(board_id) => {
                            self.selected_board_id = board_id;
                            self.archive_or_restore_selected_board();
                        }
                        PendingBoardCommand::Move(board_id, target) => {
                            self.selected_board_id = board_id;
                            self.move_selected_board_to_category(&target);
                        }
                        PendingBoardCommand::MoveUp(board_id) => {
                            self.selected_board_id = board_id;
                            self.move_selected_board_in_pin_group(-1);
                        }
                        PendingBoardCommand::MoveDown(board_id) => {
                            self.selected_board_id = board_id;
                            self.move_selected_board_in_pin_group(1);
                        }
                        PendingBoardCommand::SaveTemplate(board_id) => {
                            self.selected_board_id = board_id;
                            self.save_selected_board_as_template();
                        }
                    }
                }

                if !has_boards {
                    ui.add_space(12.0);
                    surface_frame().show(ui, |ui| {
                        ui.label(
                            RichText::new(
                                "This category has no boards yet. Use the + button to add one.",
                            )
                            .color(MATTE_THEME.text_secondary),
                        );
                    });
                } else if total_visible_boards == 0 {
                    ui.add_space(12.0);
                    surface_frame().show(ui, |ui| {
                        ui.label(
                            RichText::new("No boards match the current search or filters.")
                                .color(MATTE_THEME.text_secondary),
                        );
                    });
                }
            });
    }

    fn render_board_card(
        &mut self,
        ui: &mut egui::Ui,
        board: Board,
        filter: &FilterState,
        cached_filter: &CachedBoardFilter,
        summary: BoardSummary,
        move_options: &[String],
        allow_manual_reorder: bool,
        can_move_up: bool,
        can_move_down: bool,
        read_only: bool,
    ) -> BoardRenderOutcome {
        let board_id = board.board_id.clone();
        let selected = board_id == self.selected_board_id;
        let collapsed = self.board_is_collapsed(&board_id);
        let default_move_target = move_options.first().cloned().unwrap_or_default();
        let card_scale = self.settings.card_scale;
        self.board_move_targets
            .entry(board_id.clone())
            .or_insert_with(|| default_move_target.clone());

        let mut edited_board = board.clone();
        let mut request_persist = false;
        let mut outcome = BoardRenderOutcome::default();

        let card_response = board_frame(selected).show(ui, |ui| {
            ui.horizontal(|ui| {
                if ui
                    .add(
                        egui::Button::new(if collapsed { ">" } else { "v" })
                            .fill(MATTE_THEME.surface_bg)
                            .stroke(Stroke::new(1.0, MATTE_THEME.border)),
                    )
                    .clicked()
                {
                    self.selected_board_id = board_id.clone();
                    self.set_board_collapsed(&board_id, !collapsed);
                }
                if ui
                    .add_sized(
                        [286.0, 26.0],
                        TextEdit::singleline(&mut edited_board.board_name)
                            .font(TextStyle::Heading)
                            .frame(false)
                            .interactive(!read_only),
                    )
                    .changed()
                {
                    self.selected_board_id = board_id.clone();
                    request_persist = true;
                }
                ui.add_space(2.0);
                Self::render_badge(
                    ui,
                    format!("Total {}", summary.total),
                    MATTE_THEME.text_secondary,
                );
                Self::render_badge(ui, format!("Done {}", summary.done), MATTE_THEME.success);
                Self::render_badge(
                    ui,
                    format!("Blocked {}", summary.blocked),
                    MATTE_THEME.danger,
                );
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.menu_button("...", |ui| {
                        if ui
                            .add_enabled(
                                !read_only && allow_manual_reorder && can_move_up,
                                egui::Button::new("Move Board Up"),
                            )
                            .clicked()
                        {
                            self.selected_board_id = board_id.clone();
                            outcome.move_up = true;
                            ui.close();
                        }
                        if ui
                            .add_enabled(
                                !read_only && allow_manual_reorder && can_move_down,
                                egui::Button::new("Move Board Down"),
                            )
                            .clicked()
                        {
                            self.selected_board_id = board_id.clone();
                            outcome.move_down = true;
                            ui.close();
                        }
                        if ui
                            .add_enabled(!read_only, egui::Button::new("Duplicate Board"))
                            .clicked()
                        {
                            self.selected_board_id = board_id.clone();
                            outcome.duplicate = true;
                            ui.close();
                        }
                        if ui
                            .add_enabled(
                                !read_only,
                                egui::Button::new(if edited_board.archived {
                                    "Restore Board"
                                } else {
                                    "Archive Board"
                                }),
                            )
                            .clicked()
                        {
                            self.selected_board_id = board_id.clone();
                            outcome.archive_toggle = true;
                            ui.close();
                        }
                        if ui.button("Export Board").clicked() {
                            self.selected_board_id = board_id.clone();
                            self.export_selected_board();
                            ui.close();
                        }
                        if ui.button("Save as Template").clicked() {
                            self.selected_board_id = board_id.clone();
                            outcome.save_template = true;
                            ui.close();
                        }
                        if ui
                            .add_enabled(!read_only, egui::Button::new("Delete Board"))
                            .clicked()
                        {
                            self.selected_board_id = board_id.clone();
                            outcome.delete = true;
                            ui.close();
                        }
                    });
                    if ui
                        .add_enabled(
                            !read_only,
                            egui::Button::new(RichText::new("+ Col").size(11.0).strong())
                                .fill(MATTE_THEME.surface_bg)
                                .stroke(Stroke::new(1.0, MATTE_THEME.border)),
                        )
                        .clicked()
                    {
                        self.selected_board_id = board_id.clone();
                        Self::add_column_to_board(&mut edited_board, &self.new_column_name);
                        request_persist = true;
                    }
                    if ui
                        .add_enabled(
                            !read_only,
                            egui::Button::new(
                                RichText::new(if edited_board.pinned { "Pinned" } else { "Pin" })
                                    .size(11.0)
                                    .color(if edited_board.pinned {
                                        MATTE_THEME.text_primary
                                    } else {
                                        MATTE_THEME.text_secondary
                                    }),
                            )
                            .fill(if edited_board.pinned {
                                blend_colors(MATTE_THEME.surface_bg, COLUMN_ACCENTS[0], 0.28)
                            } else {
                                MATTE_THEME.surface_bg
                            })
                            .stroke(Stroke::new(
                                1.0,
                                if edited_board.pinned {
                                    COLUMN_ACCENTS[0]
                                } else {
                                    MATTE_THEME.border
                                },
                            )),
                        )
                        .clicked()
                    {
                        self.selected_board_id = board_id.clone();
                        edited_board.pinned = !edited_board.pinned;
                        request_persist = true;
                    }
                });
            });

            if collapsed {
                return;
            }

            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("Move to")
                        .size(11.0)
                        .color(MATTE_THEME.text_secondary),
                );
                if !move_options.is_empty() {
                    egui::ComboBox::from_id_salt(format!("move-board-{}", edited_board.board_id))
                        .selected_text(
                            self.board_move_targets
                                .get(&board_id)
                                .cloned()
                                .unwrap_or_else(|| default_move_target.clone()),
                        )
                        .show_ui(ui, |ui| {
                            for category_name in move_options {
                                ui.selectable_value(
                                    self.board_move_targets.entry(board_id.clone()).or_default(),
                                    category_name.clone(),
                                    category_name,
                                );
                            }
                        });
                    if ui
                        .add_enabled(
                            !read_only,
                            egui::Button::new(RichText::new("Move").size(11.0))
                                .fill(MATTE_THEME.surface_bg)
                                .stroke(Stroke::new(1.0, MATTE_THEME.border)),
                        )
                        .clicked()
                    {
                        self.selected_board_id = board_id.clone();
                        outcome.move_target = self.board_move_targets.get(&board_id).cloned();
                    }
                } else {
                    ui.label(
                        RichText::new("No target categories")
                            .size(11.0)
                            .color(MATTE_THEME.text_muted),
                    );
                }
            });

            ui.add_space(6.0);
            let filters_active = self.filters_active();
            let visible_column_indices: Vec<usize> = cached_filter.visible_column_indices.clone();
            let column_spacing = ui.spacing().item_spacing.x.max(6.0);
            let adaptive_column_width = Self::adaptive_column_width(
                ui.available_width(),
                visible_column_indices.len(),
                column_spacing,
            );

            ScrollArea::horizontal()
                .id_salt(format!("board-columns-{}", board_id))
                .auto_shrink([false, true])
                .show(ui, |ui| {
                    ui.horizontal_top(|ui| {
                        let mut column_to_delete = None::<String>;
                        let mut column_swap = None::<(usize, usize)>;
                        let mut cross_column_moves = Vec::<(usize, String, i32)>::new();
                        let mut task_drop_targets = Vec::<(String, String, usize)>::new();

                        for &column_index in &visible_column_indices {
                            let column_len = edited_board.columns.len();
                            let mut delete_column = false;
                            let mut move_left = false;
                            let mut move_right = false;
                            let column = &mut edited_board.columns[column_index];
                            let column_id = column.column_id.clone();
                            let accent = Self::column_accent(column, column_index);
                            surface_frame().show(ui, |ui| {
                                ui.set_min_width(adaptive_column_width);
                                ui.set_max_width(adaptive_column_width);
                                ui.vertical(|ui| {
                                    ui.set_min_width(adaptive_column_width);
                                    ui.set_max_width(adaptive_column_width);
                                    ui.horizontal(|ui| {
                                        ui.label(
                                            RichText::new("|")
                                                .size(18.0)
                                                .monospace()
                                                .color(accent),
                                        );
                                        if ui
                                            .add_sized(
                                                [adaptive_column_width - 36.0, 24.0],
                                                TextEdit::singleline(&mut column.column_name)
                                                    .font(TextStyle::Monospace)
                                                    .frame(false)
                                                    .interactive(!read_only),
                                            )
                                            .changed()
                                        {
                                            self.selected_board_id = board_id.clone();
                                            request_persist = true;
                                        }
                                    });
                                    ui.add_space(4.0);
                                    ui.horizontal(|ui| {
                                        if ui
                                            .add_sized(
                                                [98.0, 24.0],
                                                TextEdit::singleline(&mut column.accent_color)
                                                    .font(TextStyle::Monospace)
                                                    .hint_text("#5f8fd2")
                                                    .interactive(!read_only),
                                            )
                                            .changed()
                                        {
                                            self.selected_board_id = board_id.clone();
                                            request_persist = true;
                                        }
                                        ui.add_space(4.0);
                                        ui.with_layout(
                                            egui::Layout::right_to_left(egui::Align::Center),
                                            |ui| {
                                                if ui
                                                    .add_enabled(
                                                        !read_only,
                                                        egui::Button::new("Del"),
                                                    )
                                                    .clicked()
                                                {
                                                    delete_column = true;
                                                }
                                                if ui
                                                    .add_enabled(
                                                        !read_only,
                                                        egui::Button::new(">"),
                                                    )
                                                    .clicked()
                                                {
                                                    move_right = true;
                                                }
                                                if ui
                                                    .add_enabled(
                                                        !read_only,
                                                        egui::Button::new("<"),
                                                    )
                                                    .clicked()
                                                {
                                                    move_left = true;
                                                }
                                            },
                                        );
                                    });
                                    ui.add_space(4.0);

                                    let mut task_to_delete = None::<(String, Task, usize)>;
                                    let mut row_swap = None::<(usize, usize)>;
                                    let mut task_transfer = None::<(String, i32)>;
                                    let mut rendered_tasks = 0usize;

                                    for task_index in 0..column.tasks.len() {
                                        let should_render = {
                                            let task = &column.tasks[task_index];
                                            !filters_active
                                                || cached_filter.visible_task_ids.contains(
                                                    &task.task_id,
                                                )
                                        };
                                        if filters_active && !should_render {
                                            continue;
                                        }
                                        rendered_tasks += 1;
                                        let can_move_down = task_index + 1 < column.tasks.len();
                                        let task = &mut column.tasks[task_index];
                                        let task_id = task.task_id.clone();
                                        let task_accent = if task.archived {
                                            MATTE_THEME.text_muted
                                        } else {
                                            Self::priority_color(&task.priority)
                                        };
                                        let expanded = self.task_editor_expanded(&task_id);
                                        let due_info = self.task_due_info_cached(task, filter.today);
                                        let priority_label = if task.priority.trim().is_empty() {
                                            None
                                        } else {
                                            let mut chars = task.priority.chars();
                                            let first = chars
                                                .next()
                                                .map(|value| value.to_ascii_uppercase().to_string())
                                                .unwrap_or_default();
                                            Some(format!("{}{}", first, chars.as_str()))
                                        };
                                        let mut toggle_editor = None::<bool>;
                                        let mut toggle_archived = None::<bool>;
                                        let mut insert_image_from_file = false;
                                        let mut paste_image = false;
                                        const TASK_ACTION_ROW_HEIGHT: f32 = 30.0;
                                        const TASK_EDITOR_HEIGHT: f32 = 88.0;
                                        let task_card_width =
                                            (adaptive_column_width - 28.0).max(220.0);
                                        let task_body_width =
                                            (task_card_width - 18.0).max(202.0);
                                        let task_metadata_field_width =
                                            ((task_body_width - 8.0) / 2.0).max(96.0).floor();
                                        let drag_payload = TaskDragPayload {
                                            board_id: board_id.clone(),
                                            source_column_id: column_id.clone(),
                                            task_id: task_id.clone(),
                                        };
                                        let (task_card_response, dropped_payload) = if read_only {
                                            ui.dnd_drop_zone::<TaskDragPayload, _>(
                                                egui::Frame::default(),
                                                |ui| {
                                                    task_card_frame(accent, expanded, task.archived)
                                                        .show(ui, |ui| {
                                                            ui.set_min_width(task_card_width);
                                                            ui.set_max_width(task_card_width);
                                                            Self::with_scaled_card_ui(
                                                                ui,
                                                                card_scale,
                                                                |ui| {
                                                                    ui.vertical(|ui| {
                                                                        ui.allocate_ui_with_layout(
                                                                            egui::vec2(
                                                                                task_body_width,
                                                                                TASK_ACTION_ROW_HEIGHT,
                                                                            ),
                                                                            egui::Layout::right_to_left(
                                                                                egui::Align::Center,
                                                                            ),
                                                                            |ui| {
                                                                                task_action_frame()
                                                                                    .show(ui, |ui| {
                                                                                        ui.menu_button(
                                                                                            RichText::new("...")
                                                                                                .size(11.0)
                                                                                                .color(MATTE_THEME.text_secondary),
                                                                                            |ui| {
                                                                                                if ui
                                                                                                    .button(if expanded {
                                                                                                        "Done Editing"
                                                                                                    } else {
                                                                                                        "Edit Card"
                                                                                                    })
                                                                                                    .clicked()
                                                                                                {
                                                                                                    toggle_editor =
                                                                                                        Some(!expanded);
                                                                                                    self.selected_board_id =
                                                                                                        board_id.clone();
                                                                                                    ui.close();
                                                                                                }
                                                                                            },
                                                                                        );
                                                                                        if ui
                                                                                            .add_sized(
                                                                                                [42.0, 22.0],
                                                                                                egui::Button::new(
                                                                                                    RichText::new(if expanded {
                                                                                                        "Done"
                                                                                                    } else {
                                                                                                        "Edit"
                                                                                                    })
                                                                                                    .size(11.0)
                                                                                                    .color(MATTE_THEME.text_primary),
                                                                                                ),
                                                                                            )
                                                                                            .clicked()
                                                                                        {
                                                                                            toggle_editor =
                                                                                                Some(!expanded);
                                                                                            self.selected_board_id =
                                                                                                board_id.clone();
                                                                                        }
                                                                                    });
                                                                            },
                                                                        );

                                                                        ui.add_space(4.0);
                                                                        if expanded {
                                                                            task_content_frame()
                                                                                .show(ui, |ui| {
                                                                                    let _ = ui.add_sized(
                                                                                        [
                                                                                            task_body_width,
                                                                                            TASK_EDITOR_HEIGHT,
                                                                                        ],
                                                                                        TextEdit::multiline(
                                                                                            &mut task.text,
                                                                                        )
                                                                                        .font(TextStyle::Body)
                                                                                        .desired_width(
                                                                                            task_body_width,
                                                                                        )
                                                                                        .desired_rows(4)
                                                                                        .frame(false)
                                                                                        .interactive(false),
                                                                                    );
                                                                                });
                                                                        } else if task
                                                                            .text
                                                                            .trim()
                                                                            .is_empty()
                                                                        {
                                                                            ui.label(
                                                                                RichText::new(
                                                                                    "Untitled task",
                                                                                )
                                                                                .size(
                                                                                    13.5 * card_scale,
                                                                                )
                                                                                .strong()
                                                                                .color(if task.archived {
                                                                                    MATTE_THEME.text_muted
                                                                                } else {
                                                                                    MATTE_THEME.card_text
                                                                                }),
                                                                            );
                                                                        } else {
                                                                            self.render_task_markdown_preview(
                                                                                ui,
                                                                                task,
                                                                                task_body_width,
                                                                                if task.archived {
                                                                                    MATTE_THEME.text_muted
                                                                                } else {
                                                                                    MATTE_THEME.card_text
                                                                                },
                                                                                if task.archived {
                                                                                    MATTE_THEME.text_muted
                                                                                } else {
                                                                                    MATTE_THEME.text_secondary
                                                                                },
                                                                            );
                                                                        }

                                                                        if expanded {
                                                                            ui.add_space(5.0);
                                                                            ui.vertical(|ui| {
                                                                                Self::render_task_field_label(
                                                                                    ui,
                                                                                    "Priority",
                                                                                );
                                                                                ui.label(
                                                                                    RichText::new(
                                                                                        if task.priority
                                                                                            .is_empty()
                                                                                        {
                                                                                            "No Priority"
                                                                                                .to_string()
                                                                                        } else {
                                                                                            task.priority
                                                                                                .to_ascii_uppercase()
                                                                                        },
                                                                                    )
                                                                                    .color(MATTE_THEME.text_secondary),
                                                                                );
                                                                                ui.add_space(5.0);
                                                                                Self::render_task_field_label(
                                                                                    ui,
                                                                                    "Due",
                                                                                );
                                                                                ui.label(
                                                                                    RichText::new(
                                                                                        if task.due.trim().is_empty() {
                                                                                            "No due date"
                                                                                                .to_string()
                                                                                        } else {
                                                                                            task.due.clone()
                                                                                        },
                                                                                    )
                                                                                    .color(MATTE_THEME.text_secondary)
                                                                                    .monospace(),
                                                                                );
                                                                                ui.add_space(5.0);
                                                                                Self::render_task_field_label(ui, "Tags");
                                                                                ui.label(
                                                                                    RichText::new(
                                                                                        if task.tags.is_empty() {
                                                                                            "No tags"
                                                                                                .to_string()
                                                                                        } else {
                                                                                            task.tags.join(", ")
                                                                                        },
                                                                                    )
                                                                                    .color(MATTE_THEME.text_secondary),
                                                                                );
                                                                                ui.add_space(5.0);
                                                                                if task.archived {
                                                                                    Self::render_badge(
                                                                                        ui,
                                                                                        "Archived",
                                                                                        MATTE_THEME.text_muted,
                                                                                    );
                                                                                }
                                                                            });
                                                                        } else if priority_label.is_some()
                                                                            || due_info.is_some()
                                                                            || task.archived
                                                                        {
                                                                            ui.add_space(5.0);
                                                                            ui.horizontal_wrapped(|ui| {
                                                                                if let Some(priority) =
                                                                                    &priority_label
                                                                                {
                                                                                    Self::render_badge(
                                                                                        ui,
                                                                                        priority,
                                                                                        task_accent,
                                                                                    );
                                                                                }
                                                                                if let Some((due_label, due_color)) =
                                                                                    &due_info
                                                                                {
                                                                                    Self::render_badge(
                                                                                        ui,
                                                                                        due_label,
                                                                                        *due_color,
                                                                                    );
                                                                                }
                                                                                if task.archived {
                                                                                    Self::render_badge(
                                                                                        ui,
                                                                                        "Archived",
                                                                                        MATTE_THEME.text_muted,
                                                                                    );
                                                                                }
                                                                            });
                                                                        }
                                                                    });
                                                                },
                                                            );
                                                        })
                                                        .response
                                                },
                                            )
                                        } else {
                                            ui.dnd_drop_zone::<TaskDragPayload, _>(
                                                egui::Frame::default(),
                                                |ui| {
                                                    ui.dnd_drag_source(
                                                        Id::new((
                                                            "task-dnd",
                                                            &board_id,
                                                            &column_id,
                                                            &task_id,
                                                        )),
                                                        drag_payload.clone(),
                                                        |ui| {
                                                            task_card_frame(
                                                                accent,
                                                                expanded,
                                                                task.archived,
                                                            )
                                                            .show(ui, |ui| {
                                                                ui.set_min_width(task_card_width);
                                                                ui.set_max_width(task_card_width);
                                                                Self::with_scaled_card_ui(
                                                                    ui,
                                                                    card_scale,
                                                                    |ui| {
                                                                        ui.vertical(|ui| {
                                                                            ui.allocate_ui_with_layout(
                                                                                egui::vec2(
                                                                                    task_body_width,
                                                                                    TASK_ACTION_ROW_HEIGHT,
                                                                                ),
                                                                                egui::Layout::right_to_left(
                                                                                    egui::Align::Center,
                                                                                ),
                                                                                |ui| {
                                                                                    task_action_frame()
                                                                                        .show(ui, |ui| {
                                                                                            ui.menu_button(
                                                                                                RichText::new("...")
                                                                                                    .size(11.0)
                                                                                                    .color(MATTE_THEME.text_secondary),
                                                                                                |ui| {
                                                                                                    if ui
                                                                                                        .button(if expanded {
                                                                                                            "Done Editing"
                                                                                                        } else {
                                                                                                            "Edit Card"
                                                                                                        })
                                                                                                        .clicked()
                                                                                                    {
                                                                                                        toggle_editor =
                                                                                                            Some(!expanded);
                                                                                                        self.selected_board_id =
                                                                                                            board_id.clone();
                                                                                                        ui.close();
                                                                                                    }
                                                                                                    if ui
                                                                                                        .add_enabled(
                                                                                                            !read_only,
                                                                                                            egui::Button::new(if task.archived {
                                                                                                                "Mark Active"
                                                                                                            } else {
                                                                                                                "Archive Card"
                                                                                                            }),
                                                                                                        )
                                                                                                        .clicked()
                                                                                                    {
                                                                                                        toggle_archived =
                                                                                                            Some(!task.archived);
                                                                                                        self.selected_board_id =
                                                                                                            board_id.clone();
                                                                                                        ui.close();
                                                                                                    }
                                                                                                    if ui
                                                                                                        .add_enabled(
                                                                                                            !read_only
                                                                                                                && task_index > 0,
                                                                                                            egui::Button::new("Move Up"),
                                                                                                        )
                                                                                                        .clicked()
                                                                                                    {
                                                                                                        row_swap = Some((
                                                                                                            task_index,
                                                                                                            task_index - 1,
                                                                                                        ));
                                                                                                        self.selected_board_id =
                                                                                                            board_id.clone();
                                                                                                        ui.close();
                                                                                                    }
                                                                                                    if ui
                                                                                                        .add_enabled(
                                                                                                            !read_only && can_move_down,
                                                                                                            egui::Button::new("Move Down"),
                                                                                                        )
                                                                                                        .clicked()
                                                                                                    {
                                                                                                        row_swap = Some((
                                                                                                            task_index,
                                                                                                            task_index + 1,
                                                                                                        ));
                                                                                                        self.selected_board_id =
                                                                                                            board_id.clone();
                                                                                                        ui.close();
                                                                                                    }
                                                                                                    if ui
                                                                                                        .add_enabled(
                                                                                                            !read_only
                                                                                                                && column_index > 0,
                                                                                                            egui::Button::new("Move Left"),
                                                                                                        )
                                                                                                        .clicked()
                                                                                                    {
                                                                                                        task_transfer = Some((
                                                                                                            task.task_id.clone(),
                                                                                                            -1,
                                                                                                        ));
                                                                                                        self.selected_board_id =
                                                                                                            board_id.clone();
                                                                                                        ui.close();
                                                                                                    }
                                                                                                    if ui
                                                                                                        .add_enabled(
                                                                                                            !read_only
                                                                                                                && column_index + 1 < column_len,
                                                                                                            egui::Button::new("Move Right"),
                                                                                                        )
                                                                                                        .clicked()
                                                                                                    {
                                                                                                        task_transfer = Some((
                                                                                                            task.task_id.clone(),
                                                                                                            1,
                                                                                                        ));
                                                                                                        self.selected_board_id =
                                                                                                            board_id.clone();
                                                                                                        ui.close();
                                                                                                    }
                                                                                                    if ui
                                                                                                        .add_enabled(
                                                                                                            !read_only,
                                                                                                            egui::Button::new("Delete Card"),
                                                                                                        )
                                                                                                        .clicked()
                                                                                                    {
                                                                                                        task_to_delete = Some((
                                                                                                            task.task_id.clone(),
                                                                                                            task.clone(),
                                                                                                            task_index,
                                                                                                        ));
                                                                                                        self.selected_board_id =
                                                                                                            board_id.clone();
                                                                                                        ui.close();
                                                                                                    }
                                                                                                },
                                                                                            );
                                                                                            if expanded
                                                                                                && ui
                                                                                                    .add_sized(
                                                                                                        [
                                                                                                            IMAGE_ACTION_BUTTON_WIDTH,
                                                                                                            22.0,
                                                                                                        ],
                                                                                                        egui::Button::new(
                                                                                                            RichText::new("Image")
                                                                                                                .size(10.5)
                                                                                                                .color(MATTE_THEME.text_primary),
                                                                                                        ),
                                                                                                    )
                                                                                                    .clicked()
                                                                                            {
                                                                                                insert_image_from_file = true;
                                                                                                self.selected_board_id =
                                                                                                    board_id.clone();
                                                                                            }
                                                                                            if expanded
                                                                                                && ui
                                                                                                    .add_sized(
                                                                                                        [
                                                                                                            IMAGE_ACTION_BUTTON_WIDTH,
                                                                                                            22.0,
                                                                                                        ],
                                                                                                        egui::Button::new(
                                                                                                            RichText::new("Paste")
                                                                                                                .size(10.5)
                                                                                                                .color(MATTE_THEME.text_primary),
                                                                                                        ),
                                                                                                    )
                                                                                                    .clicked()
                                                                                            {
                                                                                                paste_image = true;
                                                                                                self.selected_board_id =
                                                                                                    board_id.clone();
                                                                                            }
                                                                                            if ui
                                                                                                .add_sized(
                                                                                                    [42.0, 22.0],
                                                                                                    egui::Button::new(
                                                                                                        RichText::new(if expanded {
                                                                                                            "Done"
                                                                                                        } else {
                                                                                                            "Edit"
                                                                                                        })
                                                                                                        .size(11.0)
                                                                                                        .color(MATTE_THEME.text_primary),
                                                                                                    ),
                                                                                                )
                                                                                                .clicked()
                                                                                            {
                                                                                                toggle_editor =
                                                                                                    Some(!expanded);
                                                                                                self.selected_board_id =
                                                                                                    board_id.clone();
                                                                                            }
                                                                                        });
                                                                                },
                                                                            );

                                                                            ui.add_space(4.0);
                                                                            if expanded {
                                                                                task_content_frame()
                                                                                    .show(ui, |ui| {
                                                                                        if ui
                                                                                            .add_sized(
                                                                                                [
                                                                                                    task_body_width,
                                                                                                    TASK_EDITOR_HEIGHT,
                                                                                                ],
                                                                                                TextEdit::multiline(
                                                                                                    &mut task.text,
                                                                                                )
                                                                                                .font(TextStyle::Body)
                                                                                                .desired_width(
                                                                                                    task_body_width,
                                                                                                )
                                                                                                .desired_rows(4)
                                                                                                .frame(false),
                                                                                            )
                                                                                            .changed()
                                                                                        {
                                                                                            task.updated_at = now_iso();
                                                                                            self.selected_board_id =
                                                                                                board_id.clone();
                                                                                            request_persist = true;
                                                                                        }
                                                                                    });
                                                                            } else if task
                                                                                .text
                                                                                .trim()
                                                                                .is_empty()
                                                                            {
                                                                                ui.label(
                                                                                    RichText::new("Untitled task")
                                                                                        .size(13.5 * card_scale)
                                                                                        .strong()
                                                                                        .color(if task.archived {
                                                                                            MATTE_THEME.text_muted
                                                                                        } else {
                                                                                            MATTE_THEME.card_text
                                                                                        }),
                                                                                );
                                                                            } else {
                                                                                self.render_task_markdown_preview(
                                                                                    ui,
                                                                                    task,
                                                                                    task_body_width,
                                                                                    if task.archived {
                                                                                        MATTE_THEME.text_muted
                                                                                    } else {
                                                                                        MATTE_THEME.card_text
                                                                                    },
                                                                                    if task.archived {
                                                                                        MATTE_THEME.text_muted
                                                                                    } else {
                                                                                        MATTE_THEME.text_secondary
                                                                                    },
                                                                                );
                                                                            }

                                                                            if expanded {
                                                                                let previous_priority =
                                                                                    task.priority.clone();
                                                                                ui.add_space(5.0);
                                                                                ui.add_enabled_ui(
                                                                                    !read_only,
                                                                                    |ui| {
                                                                                        ui.vertical(|ui| {
                                                                                            ui.horizontal(|ui| {
                                                                                                ui.vertical(|ui| {
                                                                                                    Self::render_task_field_label(
                                                                                                        ui,
                                                                                                        "Priority",
                                                                                                    );
                                                                                                    egui::ComboBox::from_id_salt(
                                                                                                        format!(
                                                                                                            "priority-{}",
                                                                                                            task.task_id
                                                                                                        ),
                                                                                                    )
                                                                                                    .width(task_metadata_field_width)
                                                                                                    .selected_text(
                                                                                                        if task.priority.is_empty() {
                                                                                                            "No Priority".to_string()
                                                                                                        } else {
                                                                                                            task.priority.to_ascii_uppercase()
                                                                                                        },
                                                                                                    )
                                                                                                    .show_ui(ui, |ui| {
                                                                                                        ui.selectable_value(
                                                                                                            &mut task.priority,
                                                                                                            String::new(),
                                                                                                            "No Priority",
                                                                                                        );
                                                                                                        ui.selectable_value(
                                                                                                            &mut task.priority,
                                                                                                            String::from("urgent"),
                                                                                                            "Urgent",
                                                                                                        );
                                                                                                        ui.selectable_value(
                                                                                                            &mut task.priority,
                                                                                                            String::from("low"),
                                                                                                            "Low",
                                                                                                        );
                                                                                                        ui.selectable_value(
                                                                                                            &mut task.priority,
                                                                                                            String::from("medium"),
                                                                                                            "Medium",
                                                                                                        );
                                                                                                        ui.selectable_value(
                                                                                                            &mut task.priority,
                                                                                                            String::from("high"),
                                                                                                            "High",
                                                                                                        );
                                                                                                    });
                                                                                                });
                                                                                                ui.add_space(8.0);
                                                                                                ui.vertical(|ui| {
                                                                                                    Self::render_task_field_label(ui, "Due");
                                                                                                    if ui
                                                                                                        .add_sized(
                                                                                                            [
                                                                                                                task_metadata_field_width,
                                                                                                                24.0,
                                                                                                            ],
                                                                                                            TextEdit::singleline(&mut task.due)
                                                                                                                .font(TextStyle::Monospace)
                                                                                                                .hint_text("YYYY-MM-DD"),
                                                                                                        )
                                                                                                        .changed()
                                                                                                    {
                                                                                                        task.updated_at = now_iso();
                                                                                                        self.selected_board_id =
                                                                                                            board_id.clone();
                                                                                                        request_persist = true;
                                                                                                    }
                                                                                                });
                                                                                            });
                                                                                            if task.priority != previous_priority {
                                                                                                task.updated_at = now_iso();
                                                                                                self.selected_board_id =
                                                                                                    board_id.clone();
                                                                                                request_persist = true;
                                                                                            }

                                                                                            ui.add_space(5.0);
                                                                                            if ui
                                                                                                .checkbox(
                                                                                                    &mut task.archived,
                                                                                                    "Archived",
                                                                                                )
                                                                                                .changed()
                                                                                            {
                                                                                                task.updated_at = now_iso();
                                                                                                self.selected_board_id =
                                                                                                    board_id.clone();
                                                                                                request_persist = true;
                                                                                            }

                                                                                            ui.add_space(5.0);
                                                                                            Self::render_task_field_label(ui, "Tags");
                                                                                            let mut tags_text = task.tags.join(", ");
                                                                                            if ui
                                                                                                .add_sized(
                                                                                                    [task_body_width, 24.0],
                                                                                                    TextEdit::singleline(&mut tags_text)
                                                                                                        .font(TextStyle::Body)
                                                                                                        .hint_text("tag-one, tag-two"),
                                                                                                )
                                                                                                .changed()
                                                                                            {
                                                                                                task.tags = tags_text
                                                                                                    .split(',')
                                                                                                    .map(str::trim)
                                                                                                    .filter(|value| !value.is_empty())
                                                                                                    .map(str::to_string)
                                                                                                    .collect();
                                                                                                task.updated_at = now_iso();
                                                                                                self.selected_board_id =
                                                                                                    board_id.clone();
                                                                                                request_persist = true;
                                                                                            }
                                                                                        });
                                                                                    },
                                                                                );
                                                                            } else if priority_label.is_some()
                                                                                || due_info.is_some()
                                                                                || task.archived
                                                                            {
                                                                                ui.add_space(5.0);
                                                                                ui.horizontal_wrapped(|ui| {
                                                                                    if let Some(priority) = &priority_label {
                                                                                        Self::render_badge(
                                                                                            ui,
                                                                                            priority,
                                                                                            task_accent,
                                                                                        );
                                                                                    }
                                                                                    if let Some((due_label, due_color)) =
                                                                                        &due_info
                                                                                    {
                                                                                        Self::render_badge(
                                                                                            ui,
                                                                                            due_label,
                                                                                            *due_color,
                                                                                        );
                                                                                    }
                                                                                    if task.archived {
                                                                                        Self::render_badge(
                                                                                            ui,
                                                                                            "Archived",
                                                                                            MATTE_THEME.text_muted,
                                                                                        );
                                                                                    }
                                                                                });
                                                                            }
                                                                        });
                                                                    },
                                                                );
                                                            })
                                                            .response
                                                        },
                                                    )
                                                    .inner
                                                },
                                            )
                                        };
                                        if let Some(payload) = dropped_payload {
                                            if payload.board_id == board_id
                                                && (payload.source_column_id != column_id
                                                    || payload.task_id != task_id)
                                            {
                                                task_drop_targets.push((
                                                    payload.task_id.clone(),
                                                    column_id.clone(),
                                                    task_index,
                                                ));
                                            }
                                        }
                                        if task_card_response.inner.clicked() {
                                            self.selected_board_id = board_id.clone();
                                        }
                                        if task_card_response.inner.double_clicked() {
                                            self.selected_board_id = board_id.clone();
                                            toggle_editor = Some(!expanded);
                                        }
                                        if let Some(expanded_state) = toggle_editor {
                                            self.set_task_editor_expanded(
                                                &task_id,
                                                expanded_state,
                                            );
                                        }
                                        if let Some(archived_state) = toggle_archived {
                                            task.archived = archived_state;
                                            task.updated_at = now_iso();
                                            self.selected_board_id = board_id.clone();
                                            request_persist = true;
                                        }
                                        if insert_image_from_file {
                                            if let Some(file_path) = FileDialog::new()
                                                .add_filter(
                                                    "images",
                                                    &["png", "jpg", "jpeg", "gif", "bmp", "webp"],
                                                )
                                                .pick_file()
                                            {
                                                if !Self::supported_image_file(&file_path) {
                                                    self.set_status(
                                                        "Insert image failed: unsupported image type",
                                                        true,
                                                    );
                                                } else {
                                                    match self.copy_image_to_workspace_asset(
                                                        &file_path,
                                                    ) {
                                                        Ok(markdown_path) => {
                                                            let alt_text = file_path
                                                                .file_stem()
                                                                .and_then(|value| value.to_str())
                                                                .unwrap_or("Image");
                                                            Self::append_markdown_image(
                                                                task,
                                                                &markdown_path,
                                                                alt_text,
                                                            );
                                                            self.selected_board_id =
                                                                board_id.clone();
                                                            request_persist = true;
                                                        }
                                                        Err(err) => self.set_status(
                                                            format!(
                                                                "Insert image failed: {}",
                                                                err
                                                            ),
                                                            true,
                                                        ),
                                                    }
                                                }
                                            }
                                        }
                                        if paste_image {
                                            match self.paste_image_to_workspace_asset() {
                                                Ok(markdown_path) => {
                                                    Self::append_markdown_image(
                                                        task,
                                                        &markdown_path,
                                                        "Image",
                                                    );
                                                    self.selected_board_id = board_id.clone();
                                                    request_persist = true;
                                                }
                                                Err(err) => self.set_status(
                                                    format!("Paste image failed: {}", err),
                                                    true,
                                                ),
                                            }
                                        }
                                        ui.add_space(6.0);
                                    }

                                    if rendered_tasks == 0 {
                                        if read_only {
                                            ui.label(
                                                RichText::new("No matching cards in this column.")
                                                    .size(11.0)
                                                    .color(MATTE_THEME.text_muted),
                                            );
                                        } else {
                                            let (drop_zone, dropped_payload) =
                                                ui.dnd_drop_zone::<TaskDragPayload, _>(
                                                    egui::Frame::default(),
                                                    |ui| {
                                                        ui.add_sized(
                                                            [adaptive_column_width - 28.0, 22.0],
                                                            egui::Label::new(
                                                                RichText::new("Drop cards here")
                                                                    .size(10.5)
                                                                    .color(MATTE_THEME.text_muted),
                                                            ),
                                                        );
                                                    },
                                                );
                                            let _ = drop_zone;
                                            if let Some(payload) = dropped_payload {
                                                if payload.board_id == board_id {
                                                    task_drop_targets.push((
                                                        payload.task_id.clone(),
                                                        column_id.clone(),
                                                        0,
                                                    ));
                                                }
                                            }
                                        }
                                        ui.add_space(4.0);
                                    }

                                    if ui
                                        .add_enabled(
                                            !read_only,
                                            egui::Button::new(RichText::new("+ Card").size(11.0))
                                                .fill(blend_colors(
                                                    MATTE_THEME.surface_bg,
                                                    accent,
                                                    0.16,
                                                ))
                                                .stroke(Stroke::new(1.0, accent)),
                                        )
                                        .clicked()
                                    {
                                        column.tasks.push(Task {
                                            task_id: generate_task_id(),
                                            text: String::from("New Task"),
                                            created_at: now_iso(),
                                            updated_at: now_iso(),
                                            position: column.tasks.len() as i32,
                                            ..Default::default()
                                        });
                                        self.selected_board_id = board_id.clone();
                                        request_persist = true;
                                    }

                                    if let Some((task_id, deleted_task, task_index)) = task_to_delete {
                                        column.tasks.retain(|task| task.task_id != task_id);
                                        self.deleted_task_undo = Some(DeletedTaskUndo {
                                            category_name: self.selected_category.clone(),
                                            board_id: board_id.clone(),
                                            column_id: column.column_id.clone(),
                                            task: deleted_task,
                                            index: task_index,
                                            expires_at: Instant::now() + UNDO_DELETE_WINDOW,
                                            message: String::from("Card deleted."),
                                        });
                                        self.selected_board_id = board_id.clone();
                                        request_persist = true;
                                    }
                                    if let Some((left, right)) = row_swap {
                                        column.tasks.swap(left, right);
                                        self.selected_board_id = board_id.clone();
                                        request_persist = true;
                                    }
                                    if let Some((task_id, offset)) = task_transfer {
                                        cross_column_moves.push((column_index, task_id, offset));
                                    }
                                });
                            });

                            if delete_column {
                                column_to_delete = Some(column.column_id.clone());
                            }
                            if move_left && column_index > 0 {
                                column_swap = Some((column_index, column_index - 1));
                            }
                            if move_right && column_index + 1 < column_len {
                                column_swap = Some((column_index, column_index + 1));
                            }
                        }

                        if let Some(column_id) = column_to_delete {
                            edited_board
                                .columns
                                .retain(|column| column.column_id != column_id);
                            self.selected_board_id = board_id.clone();
                            request_persist = true;
                        }
                        if let Some((left, right)) = column_swap {
                            edited_board.columns.swap(left, right);
                            self.selected_board_id = board_id.clone();
                            request_persist = true;
                        }
                        for (task_id, target_column_id, target_index) in task_drop_targets {
                            if Self::move_task_to_index(
                                &mut edited_board,
                                &task_id,
                                &target_column_id,
                                target_index,
                            ) {
                                self.selected_board_id = board_id.clone();
                                request_persist = true;
                            }
                        }
                        for (source_column, task_id, offset) in cross_column_moves {
                            Self::apply_task_transfer(
                                &mut edited_board,
                                source_column,
                                &task_id,
                                offset,
                            );
                            self.selected_board_id = board_id.clone();
                            request_persist = true;
                        }
                    });
                });
        });
        outcome.rendered_height = card_response.response.rect.height();

        if request_persist {
            outcome.updated_board = Some(edited_board.normalized(board.index.max(0) as usize));
        }
        outcome
    }

    fn render_settings_window(&mut self, ctx: &egui::Context) {
        if !self.show_settings_window {
            return;
        }
        let mut open = true;
        egui::Window::new("Rust Workspace Settings")
            .open(&mut open)
            .resizable(false)
            .frame(panel_frame())
            .show(ctx, |ui| {
                let mut appearance_changed = false;
                ui.label(RichText::new("Workspace directory").color(MATTE_THEME.text_secondary));
                ui.add(TextEdit::singleline(&mut self.settings.workspace_dir).desired_width(420.0));
                if ui.button("Browse Workspace").clicked() {
                    if let Some(path) = FileDialog::new().pick_folder() {
                        self.settings.workspace_dir = path.display().to_string();
                    }
                }
                ui.separator();
                ui.label(RichText::new("Backup directory").color(MATTE_THEME.text_secondary));
                ui.add(TextEdit::singleline(&mut self.settings.backup_dir).desired_width(420.0));
                if ui.button("Browse Backup Directory").clicked() {
                    if let Some(path) = FileDialog::new().pick_folder() {
                        self.settings.backup_dir = path.display().to_string();
                    }
                }
                ui.separator();
                ui.label(RichText::new("Theme").color(MATTE_THEME.text_secondary));
                if egui::ComboBox::from_id_salt("settings_theme_name")
                    .selected_text(Self::format_appearance_label(&self.settings.theme_name))
                    .show_ui(ui, |ui| {
                        for theme_name in THEME_NAMES {
                            ui.selectable_value(
                                &mut self.settings.theme_name,
                                theme_name.to_string(),
                                Self::format_appearance_label(theme_name),
                            );
                        }
                    })
                    .response
                    .changed()
                {
                    appearance_changed = true;
                }
                ui.label(RichText::new("Layout preset").color(MATTE_THEME.text_secondary));
                if egui::ComboBox::from_id_salt("settings_style_preset")
                    .selected_text(
                        if self.settings.style_preset.eq_ignore_ascii_case("default") {
                            String::from("Default")
                        } else {
                            Self::format_appearance_label(&self.settings.style_preset)
                        },
                    )
                    .show_ui(ui, |ui| {
                        for preset_name in STYLE_PRESET_NAMES {
                            let label = if preset_name.eq_ignore_ascii_case("default") {
                                String::from("Default")
                            } else {
                                Self::format_appearance_label(preset_name)
                            };
                            ui.selectable_value(
                                &mut self.settings.style_preset,
                                preset_name.to_string(),
                                label,
                            );
                        }
                    })
                    .response
                    .changed()
                {
                    appearance_changed = true;
                }
                ui.label(RichText::new("Menu scale").color(MATTE_THEME.text_secondary));
                if ui
                    .add(egui::Slider::new(&mut self.settings.menu_scale, 0.8..=1.8).step_by(0.05))
                    .changed()
                {
                    appearance_changed = true;
                }
                ui.label(RichText::new("Card text scale").color(MATTE_THEME.text_secondary));
                if ui
                    .add(egui::Slider::new(&mut self.settings.card_scale, 0.9..=1.4).step_by(0.05))
                    .changed()
                {
                    appearance_changed = true;
                }
                ui.label(
                    RichText::new("Scheduled backup interval (minutes)")
                        .color(MATTE_THEME.text_secondary),
                );
                if ui
                    .add(
                        egui::DragValue::new(&mut self.settings.backup_interval_minutes)
                            .range(1..=1440)
                            .speed(1.0),
                    )
                    .changed()
                {
                    appearance_changed = true;
                }
                if ui
                    .checkbox(&mut self.settings.show_sidebar, "Show sidebar by default")
                    .changed()
                {
                    appearance_changed = true;
                }
                if appearance_changed {
                    self.apply_appearance_settings(ctx);
                }
                ui.separator();
                ui.label(RichText::new("Managed asset root").color(MATTE_THEME.text_secondary));
                ui.monospace(
                    asset_root_for_workspace(&self.workspace_root())
                        .display()
                        .to_string(),
                );
                ui.label(RichText::new("Template directory").color(MATTE_THEME.text_secondary));
                ui.monospace(self.template_root().display().to_string());
                if ui.button("Apply").clicked() {
                    self.apply_settings_path_change();
                }
            });
        self.show_settings_window = open;
    }

    fn render_lock_window(&mut self, ctx: &egui::Context) {
        if !self.show_lock_window {
            return;
        }
        let category_name = if self.lock_window_category.trim().is_empty() {
            self.selected_category.clone()
        } else {
            self.lock_window_category.clone()
        };
        let lock_info = self.category_lock_info(&category_name);
        let details = self.lock_details_text(&category_name, &lock_info);
        let mut open = true;
        egui::Window::new("Read-Only Lock")
            .open(&mut open)
            .collapsible(false)
            .resizable(true)
            .default_width(560.0)
            .anchor(egui::Align2::CENTER_CENTER, [0.0, 0.0])
            .frame(panel_frame())
            .show(ctx, |ui| {
                let headline = if lock_info.exists {
                    "This category is read-only because a lock file is blocking writes."
                } else {
                    "The blocking lock file is already gone."
                };
                let body = if lock_info.exists {
                    "Force removing the lock can corrupt data if another Kanban window is still writing to this category."
                } else {
                    "You can try to acquire the lock for this category now."
                };
                ui.label(
                    RichText::new(headline)
                        .color(MATTE_THEME.text_primary)
                        .strong(),
                );
                ui.add_space(6.0);
                ui.label(RichText::new(body).color(MATTE_THEME.text_secondary));
                ui.add_space(10.0);
                task_content_frame().show(ui, |ui| {
                    ui.add_sized(
                        [520.0, 0.0],
                        egui::Label::new(
                            RichText::new(details.clone())
                                .monospace()
                                .size(11.0)
                                .color(MATTE_THEME.text_secondary),
                        )
                        .wrap(),
                    );
                });
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if lock_info.exists
                        && ui
                            .add(
                                egui::Button::new(
                                    RichText::new("Force Remove Lock")
                                        .color(MATTE_THEME.danger),
                                )
                                .fill(MATTE_THEME.surface_bg)
                                .stroke(Stroke::new(1.0, MATTE_THEME.danger)),
                            )
                            .clicked()
                    {
                        self.force_unlock_from_ui(&category_name);
                    }
                    if ui.button("Try Acquire Lock").clicked() {
                        self.try_acquire_lock_from_ui(&category_name);
                    }
                    if ui.button("Close").clicked() {
                        self.show_lock_window = false;
                    }
                });
            });
        self.show_lock_window = open && self.show_lock_window;
    }

    fn render_confirmation_window(&mut self, ctx: &egui::Context) {
        let Some(pending) = self.pending_confirmation.clone() else {
            return;
        };
        let (title, body) = match pending {
            PendingConfirmation::DeleteCategory { category_name } => (
                "Delete Category",
                format!("Delete category \"{}\" and its boards?", category_name),
            ),
            PendingConfirmation::DeleteBoard { board_name, .. } => {
                ("Delete Board", format!("Delete board \"{}\"?", board_name))
            }
        };
        let mut open = true;
        egui::Window::new(title)
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .anchor(egui::Align2::CENTER_CENTER, [0.0, 0.0])
            .frame(panel_frame())
            .show(ctx, |ui| {
                ui.label(RichText::new(body).color(MATTE_THEME.text_secondary));
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    if ui
                        .add(
                            egui::Button::new(RichText::new("Delete").color(MATTE_THEME.danger))
                                .fill(MATTE_THEME.surface_bg)
                                .stroke(Stroke::new(1.0, MATTE_THEME.danger)),
                        )
                        .clicked()
                    {
                        self.confirm_pending_action();
                    }
                    if ui.button("Cancel").clicked() {
                        self.pending_confirmation = None;
                    }
                });
            });
        if !open {
            self.pending_confirmation = None;
        }
    }

    fn render_status_bar(&mut self, ctx: &egui::Context) {
        egui::TopBottomPanel::bottom("status")
            .frame(panel_frame())
            .show(ctx, |ui| {
                let color = if self.status_error {
                    MATTE_THEME.danger
                } else {
                    MATTE_THEME.text_secondary
                };
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new("Status").color(MATTE_THEME.text_secondary));
                    ui.colored_label(color, &self.status_message);
                });
            });
    }

    fn update_benchmark(&mut self, ctx: &egui::Context) {
        let Some(config) = self.benchmark.as_ref().map(|state| state.config.clone()) else {
            return;
        };
        if self
            .benchmark
            .as_ref()
            .map(|state| state.complete)
            .unwrap_or(false)
        {
            return;
        }
        ctx.request_repaint();
        let started_at = self
            .benchmark
            .as_ref()
            .map(|state| state.started_at)
            .unwrap_or_else(Instant::now);
        let elapsed_ms = started_at.elapsed().as_millis();
        if let Some(state) = self.benchmark.as_mut() {
            if state.window_shown_ms.is_none() {
                state.window_shown_ms = Some(elapsed_ms);
            }
        }
        if self
            .selected_category
            .eq_ignore_ascii_case(&config.category)
        {
            if let Some(board) = self.selected_board_ref() {
                if board.board_name == config.board_name {
                    if let Some(state) = self.benchmark.as_mut() {
                        state.board_ready_ms = Some(elapsed_ms);
                    }
                }
            }
        } else {
            self.selected_category = config.category.clone();
            self.ensure_selection();
            if let Some(category) = self.selected_category_ref() {
                if let Some(board) = category
                    .boards
                    .iter()
                    .find(|board| board.board_name == config.board_name)
                {
                    self.selected_board_id = board.board_id.clone();
                    self.ensure_selection();
                }
            }
        }
        let benchmark_snapshot = self
            .benchmark
            .as_ref()
            .map(|state| (state.window_shown_ms, state.board_ready_ms))
            .unwrap_or((None, None));
        if let (Some(window_shown_ms), Some(board_ready_ms)) = benchmark_snapshot {
            let loaded_board_count: usize = self
                .workspace
                .categories
                .iter()
                .map(|category| category.boards.len())
                .sum();
            let loaded_category_count = self
                .workspace
                .categories
                .iter()
                .filter(|category| !category.boards.is_empty())
                .count();
            let payload = serde_json::json!({
                "workspace_load_ms": self.ui_profile.workspace_load_ms,
                "window_shown_ms": window_shown_ms,
                "board_ready_ms": board_ready_ms,
                "workspace": self.settings.workspace_dir,
                "category": config.category,
                "board_name": config.board_name,
                "loaded_category_count": loaded_category_count,
                "loaded_board_count": loaded_board_count,
                "profile": {
                    "workspace_load_ms": self.ui_profile.workspace_load_ms,
                    "update_avg_ms": self.ui_profile.update.average_ms(),
                    "update_max_ms": self.ui_profile.update.max_ms(),
                    "background_jobs_avg_ms": self.ui_profile.background_jobs.average_ms(),
                    "background_jobs_max_ms": self.ui_profile.background_jobs.max_ms(),
                    "categories_panel_avg_ms": self.ui_profile.categories_panel.average_ms(),
                    "categories_panel_max_ms": self.ui_profile.categories_panel.max_ms(),
                    "board_workspace_avg_ms": self.ui_profile.board_workspace.average_ms(),
                    "board_workspace_max_ms": self.ui_profile.board_workspace.max_ms(),
                    "save_dispatch_count": self.ui_profile.save_dispatch_count,
                    "save_success_count": self.ui_profile.save_success_count,
                    "save_failure_count": self.ui_profile.save_failure_count,
                    "load_failure_count": self.ui_profile.load_failure_count,
                }
            });
            if let Some(parent) = config.output_path.parent() {
                let _ = fs::create_dir_all(parent);
            }
            let _ = fs::write(
                &config.output_path,
                serde_json::to_string_pretty(&payload).unwrap_or_else(|_| String::from("{}")),
            );
            if let Some(state) = self.benchmark.as_mut() {
                state.complete = true;
            }
            std::process::exit(0);
        }
    }
}

impl eframe::App for KanbanRustApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        let update_started_at = Instant::now();
        self.poll_background_jobs(ctx);
        self.handle_shortcuts(ctx);
        self.sync_appearance_if_needed(ctx);
        self.maybe_run_scheduled_backup(ctx);
        self.render_title_bar(ctx);
        self.render_menu_row(ctx);
        self.render_toolbar_row(ctx);
        let categories_panel_started_at = Instant::now();
        if self.settings.show_sidebar {
            self.render_categories_panel(ctx);
        }
        self.ui_profile
            .categories_panel
            .record(categories_panel_started_at);
        let board_workspace_started_at = Instant::now();
        self.render_board_workspace(ctx);
        self.ui_profile
            .board_workspace
            .record(board_workspace_started_at);
        self.render_settings_window(ctx);
        self.render_lock_window(ctx);
        self.render_confirmation_window(ctx);
        self.render_status_bar(ctx);
        self.update_benchmark(ctx);
        self.ui_profile.update.record(update_started_at);
    }

    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {
        let _ = self.persist_all_now();
        let _ = create_backup(&self.workspace_root(), &self.backup_root());
    }
}

#[cfg(test)]
mod tests {
    use super::{Board, BoardSummary, Column, KanbanRustApp, Task};

    #[test]
    fn parse_due_date_supports_numeric_legacy_formats() {
        let european = KanbanRustApp::parse_due_date("31/12/2026");
        let us = KanbanRustApp::parse_due_date("12/31/2026");
        let dashed = KanbanRustApp::parse_due_date("31-12-2026");

        assert!(european.is_some());
        assert!(us.is_some());
        assert!(dashed.is_some());
        assert_eq!(european, dashed);
    }

    #[test]
    fn board_summary_uses_column_type_for_done_and_blocked() {
        let board = Board {
            columns: vec![
                Column {
                    column_name: String::from("Shipped"),
                    column_type: String::from("done"),
                    tasks: vec![Task::default(), Task::default()],
                    ..Default::default()
                },
                Column {
                    column_name: String::from("Waiting"),
                    column_type: String::from("blocked"),
                    tasks: vec![Task::default()],
                    ..Default::default()
                },
            ],
            ..Default::default()
        };

        let summary: BoardSummary = KanbanRustApp::board_summary(&board);
        assert_eq!(summary.total, 3);
        assert_eq!(summary.done, 2);
        assert_eq!(summary.blocked, 1);
    }

    #[test]
    fn task_preview_lines_caps_preview_length() {
        let text = format!("{}\nsecond\nthird\nfourth\nfifth", "a".repeat(200));
        let preview = KanbanRustApp::task_preview_lines(&text);

        assert_eq!(preview.len(), 4);
        assert!(preview[0].ends_with("..."));
    }

    #[test]
    fn workspace_generation_mismatch_is_rejected() {
        assert!(KanbanRustApp::accepts_workspace_generation(4, 4));
        assert!(!KanbanRustApp::accepts_workspace_generation(3, 4));
    }
}
