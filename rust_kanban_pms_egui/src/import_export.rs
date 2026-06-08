use std::collections::BTreeSet;
use std::fs;
use std::path::{Path, PathBuf};

use anyhow::{anyhow, Context, Result};
use regex::Regex;
use serde::Serialize;
use serde_json::Value;

use crate::model::{default_catalog_overrides, generate_task_id, now_iso, Board};
use crate::storage::{asset_root_for_workspace, ASSET_DIRECTORY_NAME};

const EXPORTED_ASSET_SUFFIX: &str = "_assets";

#[derive(Debug, Serialize)]
struct ExportEnvelope<'a> {
    schema_version: i32,
    exported_at: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    category: Option<&'a str>,
    boards: Vec<Board>,
}

pub fn import_boards_from_file(file_path: &Path, workspace_root: &Path) -> Result<Vec<Board>> {
    let raw = fs::read_to_string(file_path)
        .with_context(|| format!("reading import file {}", file_path.display()))?;
    let json: Value = serde_json::from_str(&raw)?;
    let boards = match &json {
        Value::Object(map) if map.get("boards").is_some() => map
            .get("boards")
            .and_then(Value::as_array)
            .cloned()
            .ok_or_else(|| anyhow!("import file boards field must be an array"))?,
        Value::Array(items) => items.clone(),
        Value::Object(_) => vec![json.clone()],
        _ => {
            return Err(anyhow!(
                "import file must contain a board object or a boards list"
            ))
        }
    };
    let mut imported = Vec::new();
    for (index, item) in boards.into_iter().enumerate() {
        let mut board: Board = serde_json::from_value(item)?;
        board.column_type_catalog_overrides = if board.column_type_catalog_overrides.is_null() {
            default_catalog_overrides()
        } else {
            board.column_type_catalog_overrides
        };
        board = rewrite_import_assets(board.normalized(index), file_path, workspace_root)?;
        imported.push(board);
    }
    Ok(imported)
}

pub fn export_category_to_file(
    boards: &[Board],
    category_name: &str,
    file_path: &Path,
    workspace_root: &Path,
) -> Result<()> {
    let normalized: Vec<Board> = boards
        .iter()
        .cloned()
        .enumerate()
        .map(|(index, board)| board.normalized(index))
        .collect();
    let rewritten = rewrite_export_assets(normalized, file_path, workspace_root)?;
    let payload = ExportEnvelope {
        schema_version: crate::model::SCHEMA_VERSION,
        exported_at: now_iso(),
        category: Some(category_name),
        boards: rewritten,
    };
    write_json(file_path, &payload)
}

pub fn export_board_to_file(board: &Board, file_path: &Path, workspace_root: &Path) -> Result<()> {
    let rewritten =
        rewrite_export_assets(vec![board.clone().normalized(0)], file_path, workspace_root)?;
    let payload = ExportEnvelope {
        schema_version: crate::model::SCHEMA_VERSION,
        exported_at: now_iso(),
        category: None,
        boards: rewritten,
    };
    write_json(file_path, &payload)
}

fn write_json<T: Serialize>(file_path: &Path, payload: &T) -> Result<()> {
    let text = serde_json::to_string_pretty(payload)?;
    if let Some(parent) = file_path.parent() {
        fs::create_dir_all(parent)?;
    }
    fs::write(file_path, text).with_context(|| format!("writing {}", file_path.display()))?;
    Ok(())
}

fn rewrite_import_assets(
    mut board: Board,
    import_file: &Path,
    workspace_root: &Path,
) -> Result<Board> {
    let asset_root = asset_root_for_workspace(workspace_root);
    fs::create_dir_all(&asset_root)
        .with_context(|| format!("creating asset root {}", asset_root.display()))?;
    let regex = markdown_image_regex();
    for column in &mut board.columns {
        for task in &mut column.tasks {
            let source_text = task.text.clone();
            let mut replacements = Vec::new();
            for captures in regex.captures_iter(&source_text) {
                let Some(path_match) = captures.name("path") else {
                    continue;
                };
                let current = clean_markdown_path(path_match.as_str());
                let candidate = import_file
                    .parent()
                    .unwrap_or_else(|| Path::new("."))
                    .join(&current);
                let export_assets = exported_asset_directory(import_file);
                let resolved = match (candidate.is_file(), export_assets.is_dir()) {
                    (true, true) => {
                        let full = candidate.canonicalize().unwrap_or(candidate.clone());
                        let root = export_assets
                            .canonicalize()
                            .unwrap_or(export_assets.clone());
                        if full.starts_with(&root) {
                            Some(full)
                        } else {
                            None
                        }
                    }
                    _ => None,
                };
                let Some(source_path) = resolved else {
                    continue;
                };
                let extension = source_path
                    .extension()
                    .and_then(|value| value.to_str())
                    .map(|value| format!(".{}", value))
                    .unwrap_or_else(|| String::from(".png"));
                let asset_name = format!(
                    "asset-{}{}",
                    generate_task_id().replace("task-", ""),
                    extension
                );
                let target = asset_root.join(&asset_name);
                fs::copy(&source_path, &target).with_context(|| {
                    format!(
                        "copying imported asset {} to {}",
                        source_path.display(),
                        target.display()
                    )
                })?;
                replacements.push((
                    path_match.as_str().to_string(),
                    format!("../{}/{}", ASSET_DIRECTORY_NAME, asset_name),
                ));
            }
            task.text = apply_replacements(source_text, &replacements);
        }
    }
    Ok(board)
}

fn rewrite_export_assets(
    mut boards: Vec<Board>,
    export_file: &Path,
    workspace_root: &Path,
) -> Result<Vec<Board>> {
    let asset_root = asset_root_for_workspace(workspace_root);
    let export_assets_dir = exported_asset_directory(export_file);
    let regex = markdown_image_regex();
    let mut needed_assets = BTreeSet::new();
    for board in &boards {
        for column in &board.columns {
            for task in &column.tasks {
                for captures in regex.captures_iter(&task.text) {
                    let Some(path_match) = captures.name("path") else {
                        continue;
                    };
                    let current = clean_markdown_path(path_match.as_str());
                    if current
                        .replace('\\', "/")
                        .starts_with(&format!("../{}/", ASSET_DIRECTORY_NAME))
                    {
                        if let Some(file_name) = Path::new(&current)
                            .file_name()
                            .and_then(|value| value.to_str())
                        {
                            needed_assets.insert(file_name.to_string());
                        }
                    }
                }
            }
        }
    }
    if !needed_assets.is_empty() {
        if export_assets_dir.exists() {
            fs::remove_dir_all(&export_assets_dir)
                .with_context(|| format!("clearing {}", export_assets_dir.display()))?;
        }
        fs::create_dir_all(&export_assets_dir)
            .with_context(|| format!("creating {}", export_assets_dir.display()))?;
        for asset_name in &needed_assets {
            let source = asset_root.join(asset_name);
            if source.is_file() {
                fs::copy(&source, export_assets_dir.join(asset_name)).with_context(|| {
                    format!("copying {} into export asset folder", source.display())
                })?;
            }
        }
    }
    for board in &mut boards {
        for column in &mut board.columns {
            for task in &mut column.tasks {
                let source_text = task.text.clone();
                let mut replacements = Vec::new();
                for captures in regex.captures_iter(&source_text) {
                    let Some(path_match) = captures.name("path") else {
                        continue;
                    };
                    let current = clean_markdown_path(path_match.as_str());
                    if current
                        .replace('\\', "/")
                        .starts_with(&format!("../{}/", ASSET_DIRECTORY_NAME))
                    {
                        if let Some(file_name) = Path::new(&current)
                            .file_name()
                            .and_then(|value| value.to_str())
                        {
                            let folder = export_assets_dir
                                .file_name()
                                .and_then(|value| value.to_str())
                                .unwrap_or("board_assets");
                            replacements.push((
                                path_match.as_str().to_string(),
                                format!("{}/{}", folder, file_name),
                            ));
                        }
                    }
                }
                task.text = apply_replacements(source_text, &replacements);
            }
        }
    }
    Ok(boards)
}

fn exported_asset_directory(file_path: &Path) -> PathBuf {
    let stem = file_path.with_extension("");
    PathBuf::from(format!("{}{}", stem.display(), EXPORTED_ASSET_SUFFIX))
}

fn markdown_image_regex() -> Regex {
    Regex::new(r"!\[[^\]]*]\((?P<path>[^)]+)\)").expect("valid markdown image regex")
}

fn clean_markdown_path(value: &str) -> String {
    let trimmed = value.trim();
    if trimmed.starts_with('<') && trimmed.ends_with('>') && trimmed.len() >= 2 {
        return trimmed[1..trimmed.len() - 1].trim().to_string();
    }
    if trimmed.starts_with('"') && trimmed.ends_with('"') && trimmed.len() >= 2 {
        return trimmed[1..trimmed.len() - 1].trim().to_string();
    }
    trimmed.to_string()
}

fn apply_replacements(mut source: String, replacements: &[(String, String)]) -> String {
    for (from, to) in replacements {
        source = source.replacen(from, to, 1);
    }
    source
}

#[cfg(test)]
mod tests {
    use std::env;
    use std::fs;
    use std::time::{SystemTime, UNIX_EPOCH};

    use crate::model::{Board, Column, Task};

    use super::{export_category_to_file, import_boards_from_file};

    #[test]
    fn import_round_trip_preserves_board_name() {
        let unique = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .expect("clock")
            .as_nanos();
        let root = env::temp_dir().join(format!("kanbanpms_egui_test_{}", unique));
        let workspace = root.join("workspace");
        let export_file = root.join("sample.json");
        fs::create_dir_all(&root).expect("create root");
        let board = Board {
            board_name: String::from("Alpha"),
            columns: vec![Column {
                column_name: String::from("todo"),
                tasks: vec![Task {
                    text: String::from("Task"),
                    ..Default::default()
                }],
                ..Default::default()
            }],
            ..Default::default()
        };
        export_category_to_file(&[board], "Later", &export_file, &workspace).expect("export");
        let imported = import_boards_from_file(&export_file, &workspace).expect("import");
        assert_eq!(imported.len(), 1);
        assert_eq!(imported[0].board_name, "Alpha");
        assert!(fs::metadata(export_file).is_ok());
        let _ = fs::remove_dir_all(root);
    }
}
