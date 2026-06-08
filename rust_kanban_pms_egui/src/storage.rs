use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::thread;

use anyhow::{anyhow, Context, Result};
use serde::{Deserialize, Serialize};
use time::{format_description::parse, OffsetDateTime};

use crate::model::{
    Board, CategoryState, WorkspaceState, ARCHIVED_CATEGORY_NAME, DEFAULT_CATEGORIES,
};

#[derive(Debug, Clone)]
struct CategoryLoadInput {
    name: String,
    board_paths: Vec<PathBuf>,
}

pub const APP_FOLDER_NAME: &str = "KanbanPMS";
pub const RUST_SETTINGS_FILE_NAME: &str = "rust_egui_settings.json";
pub const ASSET_DIRECTORY_NAME: &str = "_assets";
pub const DEFAULT_MENU_SCALE: f32 = 1.0;
pub const DEFAULT_CARD_SCALE: f32 = 1.0;
pub const DEFAULT_BACKUP_INTERVAL_MINUTES: u32 = 15;
pub const DEFAULT_THEME_NAME: &str = "matte";
pub const DEFAULT_STYLE_PRESET: &str = "default";
pub const BOARD_SORT_MODE_MANUAL: &str = "manual";
pub const BOARD_SORT_MODE_TODO: &str = "todo";
pub const BOARD_SORT_MODE_IN_PROGRESS: &str = "in_progress";
pub const BOARD_SORT_MODE_SELECTED_COLUMN: &str = "selected_column";

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct CategoryBoardSortPreference {
    #[serde(default = "default_board_sort_mode")]
    pub mode: String,
    #[serde(default)]
    pub selected_column_name: String,
}

impl Default for CategoryBoardSortPreference {
    fn default() -> Self {
        Self {
            mode: default_board_sort_mode(),
            selected_column_name: String::new(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RustAppSettings {
    pub workspace_dir: String,
    pub backup_dir: String,
    #[serde(default = "default_theme_name")]
    pub theme_name: String,
    #[serde(default = "default_style_preset")]
    pub style_preset: String,
    #[serde(default = "default_menu_scale")]
    pub menu_scale: f32,
    #[serde(default = "default_card_scale")]
    pub card_scale: f32,
    #[serde(default = "default_backup_interval_minutes")]
    pub backup_interval_minutes: u32,
    #[serde(default = "default_show_sidebar")]
    pub show_sidebar: bool,
    #[serde(default)]
    pub categories: Vec<String>,
    #[serde(default)]
    pub selected_category: String,
    #[serde(default)]
    pub selected_board_id: String,
    #[serde(default)]
    pub category_board_sort: BTreeMap<String, CategoryBoardSortPreference>,
}

impl Default for RustAppSettings {
    fn default() -> Self {
        let workspace_dir = default_workspace_dir();
        let backup_dir = default_backup_dir();
        Self {
            workspace_dir: workspace_dir.to_string_lossy().to_string(),
            backup_dir: backup_dir.to_string_lossy().to_string(),
            theme_name: DEFAULT_THEME_NAME.to_string(),
            style_preset: DEFAULT_STYLE_PRESET.to_string(),
            menu_scale: DEFAULT_MENU_SCALE,
            card_scale: DEFAULT_CARD_SCALE,
            backup_interval_minutes: DEFAULT_BACKUP_INTERVAL_MINUTES,
            show_sidebar: true,
            categories: DEFAULT_CATEGORIES
                .iter()
                .map(|item| (*item).to_string())
                .collect(),
            selected_category: DEFAULT_CATEGORIES[0].to_string(),
            selected_board_id: String::new(),
            category_board_sort: BTreeMap::new(),
        }
    }
}

#[derive(Debug, Clone)]
pub struct StorePaths {
    pub app_dir: PathBuf,
    pub settings_path: PathBuf,
}

pub fn default_app_dir() -> PathBuf {
    let home = dirs::home_dir().unwrap_or_else(|| PathBuf::from("."));
    home.join("Documents").join(APP_FOLDER_NAME)
}

pub fn default_workspace_dir() -> PathBuf {
    default_app_dir().join("rust_workspace")
}

pub fn default_backup_dir() -> PathBuf {
    default_app_dir().join("rust_backups")
}

pub fn resolve_store_paths(app_dir_override: Option<PathBuf>) -> StorePaths {
    let app_dir = app_dir_override.unwrap_or_else(default_app_dir);
    let settings_path = app_dir.join(RUST_SETTINGS_FILE_NAME);
    StorePaths {
        app_dir,
        settings_path,
    }
}

pub fn load_settings(paths: &StorePaths) -> Result<RustAppSettings> {
    fs::create_dir_all(&paths.app_dir)
        .with_context(|| format!("creating app directory {}", paths.app_dir.display()))?;
    if !paths.settings_path.is_file() {
        let defaults = RustAppSettings::default();
        save_settings(paths, &defaults)?;
        return Ok(defaults);
    }
    let text = fs::read_to_string(&paths.settings_path)
        .with_context(|| format!("reading {}", paths.settings_path.display()))?;
    let mut settings: RustAppSettings =
        serde_json::from_str(&text).with_context(|| "parsing Rust settings")?;
    normalize_settings(&mut settings);
    Ok(settings)
}

fn default_board_sort_mode() -> String {
    BOARD_SORT_MODE_MANUAL.to_string()
}

fn default_theme_name() -> String {
    DEFAULT_THEME_NAME.to_string()
}

fn default_style_preset() -> String {
    DEFAULT_STYLE_PRESET.to_string()
}

fn default_menu_scale() -> f32 {
    DEFAULT_MENU_SCALE
}

fn default_card_scale() -> f32 {
    DEFAULT_CARD_SCALE
}

fn default_backup_interval_minutes() -> u32 {
    DEFAULT_BACKUP_INTERVAL_MINUTES
}

fn default_show_sidebar() -> bool {
    true
}

fn clamp_menu_scale(scale: f32) -> f32 {
    scale.clamp(0.8, 1.8)
}

fn clamp_card_scale(scale: f32) -> f32 {
    scale.clamp(0.9, 1.4)
}

pub fn save_settings(paths: &StorePaths, settings: &RustAppSettings) -> Result<()> {
    fs::create_dir_all(&paths.app_dir)
        .with_context(|| format!("creating {}", paths.app_dir.display()))?;
    let payload = serde_json::to_string_pretty(settings)?;
    fs::write(&paths.settings_path, payload)
        .with_context(|| format!("writing {}", paths.settings_path.display()))?;
    Ok(())
}

pub fn normalize_settings(settings: &mut RustAppSettings) {
    let workspace = PathBuf::from(settings.workspace_dir.trim());
    let backup = PathBuf::from(settings.backup_dir.trim());
    settings.workspace_dir = if settings.workspace_dir.trim().is_empty() {
        default_workspace_dir().to_string_lossy().to_string()
    } else {
        workspace.to_string_lossy().to_string()
    };
    settings.backup_dir = if settings.backup_dir.trim().is_empty() {
        default_backup_dir().to_string_lossy().to_string()
    } else {
        backup.to_string_lossy().to_string()
    };
    settings.theme_name = match settings.theme_name.trim().to_lowercase().as_str() {
        "matte" | "ash" | "paper" | "harbor" | "terracotta" | "spruce" | "linen" | "blueprint" => {
            settings.theme_name.trim().to_lowercase()
        }
        _ => DEFAULT_THEME_NAME.to_string(),
    };
    settings.style_preset = match settings.style_preset.trim().to_lowercase().as_str() {
        "default" | "compact" | "comfortable" | "lined" | "bento" => {
            settings.style_preset.trim().to_lowercase()
        }
        _ => DEFAULT_STYLE_PRESET.to_string(),
    };
    settings.menu_scale = clamp_menu_scale(settings.menu_scale);
    settings.card_scale = clamp_card_scale(settings.card_scale);
    settings.backup_interval_minutes = if settings.backup_interval_minutes == 0 {
        DEFAULT_BACKUP_INTERVAL_MINUTES
    } else {
        settings.backup_interval_minutes.min(24 * 60)
    };
    let mut seen = BTreeSet::new();
    settings.categories.retain(|category| {
        let normalized = category.trim();
        if normalized.is_empty() {
            return false;
        }
        let key = normalized.to_lowercase();
        if seen.contains(&key) {
            return false;
        }
        seen.insert(key);
        true
    });
    if settings.categories.is_empty() {
        settings.categories = DEFAULT_CATEGORIES
            .iter()
            .map(|item| (*item).to_string())
            .collect();
    }
    if !settings
        .categories
        .iter()
        .any(|category| category.eq_ignore_ascii_case(ARCHIVED_CATEGORY_NAME))
    {
        settings.categories.push(ARCHIVED_CATEGORY_NAME.to_string());
    }
    if settings.selected_category.trim().is_empty() {
        settings.selected_category = settings.categories[0].clone();
    }
    settings.category_board_sort.retain(|category, preference| {
        let trimmed = category.trim();
        if trimmed.is_empty() {
            return false;
        }
        preference.mode = preference.mode.trim().to_lowercase();
        if !matches!(
            preference.mode.as_str(),
            BOARD_SORT_MODE_MANUAL
                | BOARD_SORT_MODE_TODO
                | BOARD_SORT_MODE_IN_PROGRESS
                | BOARD_SORT_MODE_SELECTED_COLUMN
        ) {
            preference.mode = BOARD_SORT_MODE_MANUAL.to_string();
        }
        preference.selected_column_name = preference.selected_column_name.trim().to_string();
        true
    });
}

pub fn load_workspace(settings: &RustAppSettings) -> Result<WorkspaceState> {
    let workspace_root = PathBuf::from(&settings.workspace_dir);
    fs::create_dir_all(workspace_root.join(ASSET_DIRECTORY_NAME))
        .with_context(|| format!("creating workspace {}", workspace_root.display()))?;
    let mut categories = Vec::<CategoryLoadInput>::new();
    let mut seen = BTreeSet::new();

    for category in &settings.categories {
        let trimmed = category.trim();
        if trimmed.is_empty() {
            continue;
        }
        seen.insert(trimmed.to_lowercase());
        categories.push(collect_category_load_input(&workspace_root, trimmed)?);
    }
    for entry in fs::read_dir(&workspace_root)? {
        let entry = entry?;
        if !entry.file_type()?.is_dir() {
            continue;
        }
        let name = entry.file_name().to_string_lossy().to_string();
        if name.starts_with('_') {
            continue;
        }
        let key = name.to_lowercase();
        if seen.contains(&key) {
            continue;
        }
        seen.insert(key);
        categories.push(collect_category_load_input(&workspace_root, &name)?);
    }
    let mut workspace = WorkspaceState {
        categories: load_categories_parallel(categories)?,
    };
    workspace.sort_all();
    Ok(workspace)
}

pub fn save_category(workspace_root: &Path, category_name: &str, boards: &[Board]) -> Result<()> {
    let category_dir = workspace_root.join(category_name);
    fs::create_dir_all(&category_dir)
        .with_context(|| format!("creating {}", category_dir.display()))?;
    let mut active_files = BTreeSet::new();
    for (index, board) in boards.iter().cloned().enumerate() {
        let normalized = board.normalized(index);
        let file_name = format!("{}.json", normalized.board_id);
        active_files.insert(file_name.clone());
        let path = category_dir.join(file_name);
        let json = serde_json::to_vec_pretty(&normalized)?;
        fs::write(&path, json).with_context(|| format!("writing {}", path.display()))?;
    }
    for entry in fs::read_dir(&category_dir)? {
        let entry = entry?;
        if !entry.file_type()?.is_file() {
            continue;
        }
        let name = entry.file_name().to_string_lossy().to_string();
        if name.ends_with(".json") && !active_files.contains(&name) {
            fs::remove_file(entry.path()).with_context(|| format!("removing {}", name))?;
        }
    }
    Ok(())
}

pub fn create_backup(workspace_root: &Path, backup_root: &Path) -> Result<PathBuf> {
    fs::create_dir_all(backup_root)
        .with_context(|| format!("creating {}", backup_root.display()))?;
    let stamp = OffsetDateTime::now_utc().format(
        &parse("[year][month][day]T[hour][minute][second]Z").expect("valid backup format"),
    )?;
    let target = backup_root.join(format!("workspace_backup_{}", stamp));
    copy_dir_recursive(workspace_root, &target)?;
    Ok(target)
}

pub fn asset_root_for_workspace(workspace_root: &Path) -> PathBuf {
    workspace_root.join(ASSET_DIRECTORY_NAME)
}

fn collect_category_load_input(
    workspace_root: &Path,
    category_name: &str,
) -> Result<CategoryLoadInput> {
    let category_dir = workspace_root.join(category_name);
    fs::create_dir_all(&category_dir)
        .with_context(|| format!("creating {}", category_dir.display()))?;
    let mut board_paths = Vec::new();
    for entry in fs::read_dir(&category_dir)? {
        let entry = entry?;
        if !entry.file_type()?.is_file() {
            continue;
        }
        let path = entry.path();
        if path.extension().and_then(|ext| ext.to_str()) == Some("json") {
            board_paths.push(path);
        }
    }
    Ok(CategoryLoadInput {
        name: category_name.to_string(),
        board_paths,
    })
}

fn load_categories_parallel(categories: Vec<CategoryLoadInput>) -> Result<Vec<CategoryState>> {
    if categories.is_empty() {
        return Ok(Vec::new());
    }
    let total_files: usize = categories
        .iter()
        .map(|category| category.board_paths.len())
        .sum();
    let mut loaded_categories: Vec<CategoryState> = categories
        .iter()
        .map(|category| CategoryState {
            name: category.name.clone(),
            boards: Vec::new(),
        })
        .collect();
    if total_files == 0 {
        return Ok(loaded_categories);
    }

    let jobs: Vec<(usize, PathBuf)> = categories
        .iter()
        .enumerate()
        .flat_map(|(category_index, category)| {
            category
                .board_paths
                .iter()
                .cloned()
                .map(move |path| (category_index, path))
        })
        .collect();
    let worker_count = thread::available_parallelism()
        .map(|value| value.get())
        .unwrap_or(4)
        .clamp(1, jobs.len());
    let chunk_size = jobs.len().div_ceil(worker_count).max(1);
    let mut handles = Vec::new();
    for chunk in jobs.chunks(chunk_size) {
        let chunk_jobs = chunk.to_vec();
        handles.push(thread::spawn(move || -> Result<Vec<(usize, Board)>> {
            let mut boards = Vec::with_capacity(chunk_jobs.len());
            for (category_index, path) in chunk_jobs {
                let raw =
                    fs::read(&path).with_context(|| format!("reading board {}", path.display()))?;
                let board: Board = serde_json::from_slice(&raw)
                    .with_context(|| format!("parsing board {}", path.display()))?;
                boards.push((category_index, board));
            }
            Ok(boards)
        }));
    }

    for handle in handles {
        let chunk = handle
            .join()
            .map_err(|_| anyhow!("board loader thread panicked"))??;
        for (category_index, board) in chunk {
            loaded_categories[category_index].boards.push(board);
        }
    }

    for category in &mut loaded_categories {
        category.boards.sort_by_cached_key(|board| {
            (!board.pinned, board.index, board.board_name.to_lowercase())
        });
        category.boards = category
            .boards
            .drain(..)
            .enumerate()
            .map(|(index, board)| board.normalized(index))
            .collect();
    }

    Ok(loaded_categories)
}
fn copy_dir_recursive(source: &Path, target: &Path) -> Result<()> {
    if !source.exists() {
        return Err(anyhow!(
            "source directory does not exist: {}",
            source.display()
        ));
    }
    fs::create_dir_all(target).with_context(|| format!("creating {}", target.display()))?;
    for entry in fs::read_dir(source)? {
        let entry = entry?;
        let source_path = entry.path();
        let target_path = target.join(entry.file_name());
        if entry.file_type()?.is_dir() {
            copy_dir_recursive(&source_path, &target_path)?;
        } else {
            fs::copy(&source_path, &target_path).with_context(|| {
                format!(
                    "copying {} to {}",
                    source_path.display(),
                    target_path.display()
                )
            })?;
        }
    }
    Ok(())
}
