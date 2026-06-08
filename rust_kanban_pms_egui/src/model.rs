use std::collections::BTreeMap;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use time::{format_description::well_known::Rfc3339, OffsetDateTime};

pub const SCHEMA_VERSION: i32 = 6;
pub const ARCHIVED_CATEGORY_NAME: &str = "Archived";
pub const DEFAULT_CATEGORIES: [&str; 3] = ["Urgent", "Later", "Never"];

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct Task {
    #[serde(default = "generate_task_id")]
    pub task_id: String,
    #[serde(default)]
    pub text: String,
    #[serde(default)]
    pub tags: Vec<String>,
    #[serde(default)]
    pub priority: String,
    #[serde(default)]
    pub due: String,
    #[serde(default)]
    pub archived: bool,
    #[serde(default = "now_iso")]
    pub created_at: String,
    #[serde(default = "now_iso")]
    pub updated_at: String,
    #[serde(default)]
    pub position: i32,
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct Column {
    #[serde(default = "generate_column_id")]
    pub column_id: String,
    #[serde(default)]
    pub column_name: String,
    #[serde(default)]
    pub position: i32,
    #[serde(default)]
    pub column_type: String,
    #[serde(default)]
    pub accent_color: String,
    #[serde(default)]
    pub tasks: Vec<Task>,
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct Board {
    #[serde(default = "schema_version")]
    pub schema_version: i32,
    #[serde(default)]
    pub index: i32,
    #[serde(default = "generate_board_id")]
    pub board_id: String,
    #[serde(default)]
    pub board_name: String,
    #[serde(default)]
    pub archived: bool,
    #[serde(default)]
    pub archived_at: String,
    #[serde(default)]
    pub archived_from_category: String,
    #[serde(default)]
    pub pinned: bool,
    #[serde(default = "default_catalog_overrides")]
    pub column_type_catalog_overrides: Value,
    #[serde(default)]
    pub columns: Vec<Column>,
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

#[derive(Debug, Clone, Default)]
pub struct CategoryState {
    pub name: String,
    pub boards: Vec<Board>,
}

#[derive(Debug, Clone, Default)]
pub struct WorkspaceState {
    pub categories: Vec<CategoryState>,
}

impl Task {
    pub fn normalized(mut self, position: usize) -> Self {
        if self.task_id.trim().is_empty() {
            self.task_id = generate_task_id();
        }
        self.priority = self.priority.trim().to_lowercase();
        if !matches!(
            self.priority.as_str(),
            "" | "low" | "medium" | "high" | "urgent"
        ) {
            self.priority.clear();
        }
        self.position = position as i32;
        if self.created_at.trim().is_empty() {
            self.created_at = now_iso();
        }
        if self.updated_at.trim().is_empty() {
            self.updated_at = self.created_at.clone();
        }
        self
    }
}

impl Column {
    pub fn normalized(mut self, position: usize) -> Self {
        if self.column_id.trim().is_empty() {
            self.column_id = generate_column_id();
        }
        self.position = position as i32;
        self.column_name = self.column_name.trim().to_string();
        self.tasks = self
            .tasks
            .into_iter()
            .enumerate()
            .map(|(idx, task)| task.normalized(idx))
            .collect();
        self
    }
}

impl Board {
    pub fn normalized(mut self, index: usize) -> Self {
        if self.schema_version != SCHEMA_VERSION {
            self.schema_version = SCHEMA_VERSION;
        }
        if self.board_id.trim().is_empty() {
            self.board_id = generate_board_id();
        }
        self.index = index as i32;
        self.board_name = self.board_name.trim().to_string();
        self.columns = self
            .columns
            .into_iter()
            .enumerate()
            .map(|(idx, column)| column.normalized(idx))
            .collect();
        if !self.archived {
            self.archived_at.clear();
            self.archived_from_category.clear();
        }
        self
    }

    pub fn empty_named(name: &str) -> Self {
        let mut board = Board {
            board_name: name.trim().to_string(),
            columns: default_columns(),
            ..Default::default()
        };
        board = board.normalized(0);
        board
    }
}

impl WorkspaceState {
    pub fn ensure_category(&mut self, category: &str) -> usize {
        let needle = category.trim();
        for (index, existing) in self.categories.iter().enumerate() {
            if existing.name.eq_ignore_ascii_case(needle) {
                return index;
            }
        }
        self.categories.push(CategoryState {
            name: needle.to_string(),
            boards: Vec::new(),
        });
        self.categories.len() - 1
    }

    pub fn sort_all(&mut self) {
        for category in &mut self.categories {
            category.boards.sort_by(|left, right| {
                let left_key = (!left.pinned, left.index, left.board_name.to_lowercase());
                let right_key = (!right.pinned, right.index, right.board_name.to_lowercase());
                left_key.cmp(&right_key)
            });
            for (index, board) in category.boards.iter_mut().enumerate() {
                board.index = index as i32;
            }
        }
    }

    pub fn category_names(&self) -> Vec<String> {
        self.categories
            .iter()
            .map(|item| item.name.clone())
            .collect()
    }
}

pub fn now_iso() -> String {
    OffsetDateTime::now_utc()
        .format(&Rfc3339)
        .unwrap_or_else(|_| String::from("1970-01-01T00:00:00Z"))
}

pub fn schema_version() -> i32 {
    SCHEMA_VERSION
}

pub fn generate_board_id() -> String {
    format!("board-{}", unique_suffix())
}

pub fn generate_column_id() -> String {
    format!("column-{}", unique_suffix())
}

pub fn generate_task_id() -> String {
    format!("task-{}", unique_suffix())
}

pub fn default_catalog_overrides() -> Value {
    Value::Object(Default::default())
}

pub fn default_columns() -> Vec<Column> {
    ["todo", "in progress", "review", "done"]
        .iter()
        .enumerate()
        .map(|(idx, name)| Column {
            column_name: (*name).to_string(),
            position: idx as i32,
            ..Default::default()
        })
        .collect()
}

pub fn unique_board_name(existing: &[Board], preferred: &str) -> String {
    let base = preferred.trim();
    if base.is_empty() {
        return "Untitled Board".to_string();
    }
    let mut candidate = base.to_string();
    let mut counter = 2;
    let existing_names: BTreeMap<String, ()> = existing
        .iter()
        .map(|board| (board.board_name.to_lowercase(), ()))
        .collect();
    while existing_names.contains_key(&candidate.to_lowercase()) {
        candidate = format!("{} ({})", base, counter);
        counter += 1;
    }
    candidate
}

fn unique_suffix() -> String {
    static COUNTER: AtomicU64 = AtomicU64::new(0);
    let tick = COUNTER.fetch_add(1, Ordering::Relaxed);
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|value| value.as_nanos())
        .unwrap_or(0);
    format!("{:x}{:x}", nanos, tick)
}
