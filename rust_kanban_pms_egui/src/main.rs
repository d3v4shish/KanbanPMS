mod app;
mod import_export;
mod locking;
mod model;
mod storage;
mod theme;

use std::path::PathBuf;

use anyhow::{anyhow, Result};
use eframe::egui::Vec2;
use eframe::Renderer;

use app::{BenchmarkConfig, KanbanRustApp, RuntimeConfig};

#[derive(Debug, Default, Clone)]
struct CliOptions {
    app_dir: Option<PathBuf>,
    workspace: Option<PathBuf>,
    backup_dir: Option<PathBuf>,
    import_file: Option<PathBuf>,
    import_target_category: Option<String>,
    benchmark_category: Option<String>,
    benchmark_board: Option<String>,
    benchmark_out: Option<PathBuf>,
}

fn main() -> Result<()> {
    let options = parse_args(std::env::args().skip(1).collect())?;
    let runtime = RuntimeConfig {
        app_dir_override: options.app_dir,
        workspace_override: options.workspace,
        backup_dir_override: options.backup_dir,
    };
    let benchmark = match (
        options.benchmark_category,
        options.benchmark_board,
        options.benchmark_out,
    ) {
        (Some(category), Some(board_name), Some(output_path)) => Some(BenchmarkConfig {
            category,
            board_name,
            output_path,
        }),
        (None, None, None) => None,
        _ => {
            return Err(anyhow!(
            "benchmark mode requires --benchmark-category, --benchmark-board, and --benchmark-out"
        ))
        }
    };

    let native_options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size(Vec2::new(1440.0, 860.0))
            .with_min_inner_size(Vec2::new(1100.0, 720.0))
            .with_title("KanbanPMS Rust"),
        renderer: Renderer::Wgpu,
        ..Default::default()
    };

    eframe::run_native(
        "KanbanPMS Rust",
        native_options,
        Box::new(move |cc| {
            Ok(Box::new(KanbanRustApp::new(
                cc,
                runtime.clone(),
                options.import_file.clone(),
                options.import_target_category.clone(),
                benchmark.clone(),
            )))
        }),
    )
    .map_err(|err| anyhow!(err.to_string()))
}

fn parse_args(args: Vec<String>) -> Result<CliOptions> {
    let mut options = CliOptions::default();
    let mut index = 0usize;
    while index < args.len() {
        let current = args[index].as_str();
        let next = |idx: &mut usize| -> Result<String> {
            let value = args
                .get(*idx + 1)
                .cloned()
                .ok_or_else(|| anyhow!("missing value for {}", current))?;
            *idx += 1;
            Ok(value)
        };
        match current {
            "--app-dir" => options.app_dir = Some(PathBuf::from(next(&mut index)?)),
            "--workspace" => options.workspace = Some(PathBuf::from(next(&mut index)?)),
            "--backup-dir" => options.backup_dir = Some(PathBuf::from(next(&mut index)?)),
            "--import-file" => options.import_file = Some(PathBuf::from(next(&mut index)?)),
            "--import-target-category" => options.import_target_category = Some(next(&mut index)?),
            "--benchmark-category" => options.benchmark_category = Some(next(&mut index)?),
            "--benchmark-board" => options.benchmark_board = Some(next(&mut index)?),
            "--benchmark-out" => options.benchmark_out = Some(PathBuf::from(next(&mut index)?)),
            "--help" | "-h" => {
                println!(
                    "kanbanpms_egui [--app-dir PATH] [--workspace PATH] [--backup-dir PATH] \
[--import-file FILE --import-target-category NAME] \
[--benchmark-category NAME --benchmark-board NAME --benchmark-out FILE]"
                );
                std::process::exit(0);
            }
            other => return Err(anyhow!("unknown argument: {}", other)),
        }
        index += 1;
    }
    Ok(options)
}
