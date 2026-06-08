use std::ops::Deref;
use std::sync::atomic::{AtomicUsize, Ordering};

use eframe::egui::{self, Color32, CornerRadius, FontFamily, FontId, Stroke, TextStyle, Visuals};

#[allow(dead_code)]
#[derive(Clone, Copy)]
pub struct ThemeTokens {
    pub app_bg: Color32,
    pub sidebar_bg: Color32,
    pub panel_bg: Color32,
    pub surface_bg: Color32,
    pub surface_alt_bg: Color32,
    pub card_bg: Color32,
    pub card_text: Color32,
    pub border: Color32,
    pub border_strong: Color32,
    pub chip_bg: Color32,
    pub chip_border: Color32,
    pub input_bg: Color32,
    pub input_focus: Color32,
    pub text_primary: Color32,
    pub text_secondary: Color32,
    pub text_muted: Color32,
    pub accent: Color32,
    pub accent_soft: Color32,
    pub danger: Color32,
    pub danger_soft: Color32,
    pub success: Color32,
    pub drag_candidate: Color32,
    pub drag_hovered: Color32,
    pub drag_candidate_bg: Color32,
    pub drag_hovered_bg: Color32,
}

#[derive(Clone, Copy)]
pub struct StylePresetTokens {
    pub font_scale: f32,
    pub spacing_scale: f32,
    pub height_scale: f32,
    pub radius_small: u8,
    pub radius_medium: u8,
    pub radius_large: u8,
    pub radius_pill: u8,
    pub toolbar_row_fill: SurfaceToken,
    pub toolbar_row_border: f32,
    pub board_panel_fill: SurfaceToken,
    pub board_panel_border: f32,
    pub board_header_fill: SurfaceToken,
    pub board_header_border: f32,
    pub card_border: f32,
    pub chip_pad_y: i8,
    pub chip_pad_x: i8,
}

#[derive(Clone, Copy)]
pub enum SurfaceToken {
    Transparent,
    AppBg,
    SidebarBg,
    PanelBg,
    SurfaceBg,
    SurfaceAltBg,
    CardBg,
    InputBg,
}

pub const THEME_NAMES: [&str; 8] = [
    "matte",
    "ash",
    "paper",
    "harbor",
    "terracotta",
    "spruce",
    "linen",
    "blueprint",
];

pub const STYLE_PRESET_NAMES: [&str; 5] = ["default", "compact", "comfortable", "lined", "bento"];

const THEMES: [ThemeTokens; 8] = [
    ThemeTokens {
        app_bg: hex("#1a1a1a"),
        sidebar_bg: hex("#171717"),
        panel_bg: hex("#1c1c1c"),
        surface_bg: hex("#1f1f1f"),
        surface_alt_bg: hex("#232323"),
        card_bg: hex("#222222"),
        card_text: hex("#e7e4df"),
        border: hex("#2c2c2c"),
        border_strong: hex("#373737"),
        chip_bg: hex("#222222"),
        chip_border: hex("#313131"),
        input_bg: hex("#1d1d1d"),
        input_focus: hex("#7a8084"),
        text_primary: hex("#ece8e1"),
        text_secondary: hex("#8e9296"),
        text_muted: hex("#696d70"),
        accent: hex("#667076"),
        accent_soft: hex("#222426"),
        danger: hex("#956057"),
        danger_soft: hex("#2a2221"),
        success: hex("#5a6f60"),
        drag_candidate: hex("#6d7377"),
        drag_hovered: hex("#848b8f"),
        drag_candidate_bg: hex("#202224"),
        drag_hovered_bg: hex("#242628"),
    },
    ThemeTokens {
        app_bg: hex("#161616"),
        sidebar_bg: hex("#1a1a1a"),
        panel_bg: hex("#202020"),
        surface_bg: hex("#272727"),
        surface_alt_bg: hex("#2f2f2f"),
        card_bg: hex("#ece7df"),
        card_text: hex("#171717"),
        border: hex("#3b3b3b"),
        border_strong: hex("#5a5a5a"),
        chip_bg: hex("#242424"),
        chip_border: hex("#404040"),
        input_bg: hex("#242424"),
        input_focus: hex("#9a8468"),
        text_primary: hex("#ededed"),
        text_secondary: hex("#c7c7c7"),
        text_muted: hex("#959595"),
        accent: hex("#b39b7b"),
        accent_soft: hex("#322b24"),
        danger: hex("#d09a9a"),
        danger_soft: hex("#402a2a"),
        success: hex("#97b093"),
        drag_candidate: hex("#ad9378"),
        drag_hovered: hex("#c2a58a"),
        drag_candidate_bg: hex("#27211c"),
        drag_hovered_bg: hex("#322923"),
    },
    ThemeTokens {
        app_bg: hex("#efede8"),
        sidebar_bg: hex("#e6e2db"),
        panel_bg: hex("#ddd8cf"),
        surface_bg: hex("#d4cec3"),
        surface_alt_bg: hex("#cbc3b6"),
        card_bg: hex("#fbf8f2"),
        card_text: hex("#1f1f1f"),
        border: hex("#8f887c"),
        border_strong: hex("#666055"),
        chip_bg: hex("#e5dfd3"),
        chip_border: hex("#9f988b"),
        input_bg: hex("#f7f3ec"),
        input_focus: hex("#627d90"),
        text_primary: hex("#23211d"),
        text_secondary: hex("#4e4a43"),
        text_muted: hex("#746f66"),
        accent: hex("#4e6a7f"),
        accent_soft: hex("#d3dce2"),
        danger: hex("#9b5454"),
        danger_soft: hex("#dec0c0"),
        success: hex("#51705e"),
        drag_candidate: hex("#6d8ca3"),
        drag_hovered: hex("#7da0b7"),
        drag_candidate_bg: hex("#dbe5ea"),
        drag_hovered_bg: hex("#d1dde4"),
    },
    ThemeTokens {
        app_bg: hex("#11161b"),
        sidebar_bg: hex("#0d1216"),
        panel_bg: hex("#182029"),
        surface_bg: hex("#1f2a34"),
        surface_alt_bg: hex("#273645"),
        card_bg: hex("#f2efe9"),
        card_text: hex("#182029"),
        border: hex("#31414e"),
        border_strong: hex("#4b6274"),
        chip_bg: hex("#1b242d"),
        chip_border: hex("#38505f"),
        input_bg: hex("#17212a"),
        input_focus: hex("#85abc1"),
        text_primary: hex("#eef3f6"),
        text_secondary: hex("#c1ccd4"),
        text_muted: hex("#7f909d"),
        accent: hex("#6e98b2"),
        accent_soft: hex("#20313d"),
        danger: hex("#c68575"),
        danger_soft: hex("#3c2522"),
        success: hex("#7da48f"),
        drag_candidate: hex("#739bb3"),
        drag_hovered: hex("#89adc2"),
        drag_candidate_bg: hex("#1d2b36"),
        drag_hovered_bg: hex("#243543"),
    },
    ThemeTokens {
        app_bg: hex("#f1e3d9"),
        sidebar_bg: hex("#e5d3c5"),
        panel_bg: hex("#dcc7b8"),
        surface_bg: hex("#ead8cc"),
        surface_alt_bg: hex("#f3e7dd"),
        card_bg: hex("#fbf4ee"),
        card_text: hex("#2d231d"),
        border: hex("#a78c7c"),
        border_strong: hex("#8e6f5e"),
        chip_bg: hex("#f3e4d9"),
        chip_border: hex("#b29483"),
        input_bg: hex("#fbf2eb"),
        input_focus: hex("#8f5d46"),
        text_primary: hex("#2f241e"),
        text_secondary: hex("#6c5548"),
        text_muted: hex("#8f7668"),
        accent: hex("#9d674f"),
        accent_soft: hex("#ead3c8"),
        danger: hex("#b24f48"),
        danger_soft: hex("#f1d2d0"),
        success: hex("#627d67"),
        drag_candidate: hex("#b07259"),
        drag_hovered: hex("#c48368"),
        drag_candidate_bg: hex("#eedbd0"),
        drag_hovered_bg: hex("#ebd1c3"),
    },
    ThemeTokens {
        app_bg: hex("#101613"),
        sidebar_bg: hex("#0d1210"),
        panel_bg: hex("#171f1b"),
        surface_bg: hex("#1e2823"),
        surface_alt_bg: hex("#27332d"),
        card_bg: hex("#eef1ea"),
        card_text: hex("#19221d"),
        border: hex("#304038"),
        border_strong: hex("#475a50"),
        chip_bg: hex("#1b241f"),
        chip_border: hex("#395047"),
        input_bg: hex("#16201b"),
        input_focus: hex("#89a99c"),
        text_primary: hex("#e9f0eb"),
        text_secondary: hex("#c0cbc4"),
        text_muted: hex("#7e8d84"),
        accent: hex("#739287"),
        accent_soft: hex("#1a2a26"),
        danger: hex("#b97a70"),
        danger_soft: hex("#37231f"),
        success: hex("#89a382"),
        drag_candidate: hex("#7ba195"),
        drag_hovered: hex("#91b7aa"),
        drag_candidate_bg: hex("#1b2924"),
        drag_hovered_bg: hex("#22322c"),
    },
    ThemeTokens {
        app_bg: hex("#f5f1e8"),
        sidebar_bg: hex("#ece5d9"),
        panel_bg: hex("#e6ddd0"),
        surface_bg: hex("#f0e8dc"),
        surface_alt_bg: hex("#f8f2e8"),
        card_bg: hex("#fff9f0"),
        card_text: hex("#29231c"),
        border: hex("#b1a392"),
        border_strong: hex("#968574"),
        chip_bg: hex("#f3ebdf"),
        chip_border: hex("#b9aa98"),
        input_bg: hex("#fff8ee"),
        input_focus: hex("#6d8794"),
        text_primary: hex("#2b241d"),
        text_secondary: hex("#66584b"),
        text_muted: hex("#8a7d72"),
        accent: hex("#5f7d8b"),
        accent_soft: hex("#dfe8ec"),
        danger: hex("#a8615b"),
        danger_soft: hex("#edd4d2"),
        success: hex("#607a68"),
        drag_candidate: hex("#72909f"),
        drag_hovered: hex("#89a7b5"),
        drag_candidate_bg: hex("#dde8ec"),
        drag_hovered_bg: hex("#d5e2e7"),
    },
    ThemeTokens {
        app_bg: hex("#0c1320"),
        sidebar_bg: hex("#091018"),
        panel_bg: hex("#121b2a"),
        surface_bg: hex("#172335"),
        surface_alt_bg: hex("#1f2f46"),
        card_bg: hex("#eef4ff"),
        card_text: hex("#152131"),
        border: hex("#27394f"),
        border_strong: hex("#3d5673"),
        chip_bg: hex("#162131"),
        chip_border: hex("#314661"),
        input_bg: hex("#132032"),
        input_focus: hex("#86a5c4"),
        text_primary: hex("#eef4ff"),
        text_secondary: hex("#c0cede"),
        text_muted: hex("#8193a9"),
        accent: hex("#6f9aca"),
        accent_soft: hex("#16283b"),
        danger: hex("#bd7d83"),
        danger_soft: hex("#332129"),
        success: hex("#739c87"),
        drag_candidate: hex("#7aa5d1"),
        drag_hovered: hex("#90b8de"),
        drag_candidate_bg: hex("#18283b"),
        drag_hovered_bg: hex("#1e3148"),
    },
];

const STYLE_PRESETS: [StylePresetTokens; 5] = [
    StylePresetTokens {
        font_scale: 1.0,
        spacing_scale: 1.0,
        height_scale: 1.0,
        radius_small: 2,
        radius_medium: 2,
        radius_large: 2,
        radius_pill: 0,
        toolbar_row_fill: SurfaceToken::Transparent,
        toolbar_row_border: 0.0,
        board_panel_fill: SurfaceToken::PanelBg,
        board_panel_border: 1.0,
        board_header_fill: SurfaceToken::Transparent,
        board_header_border: 1.0,
        card_border: 1.0,
        chip_pad_y: 2,
        chip_pad_x: 6,
    },
    StylePresetTokens {
        font_scale: 0.96,
        spacing_scale: 0.82,
        height_scale: 0.88,
        radius_small: 0,
        radius_medium: 0,
        radius_large: 0,
        radius_pill: 0,
        toolbar_row_fill: SurfaceToken::Transparent,
        toolbar_row_border: 0.0,
        board_panel_fill: SurfaceToken::PanelBg,
        board_panel_border: 1.0,
        board_header_fill: SurfaceToken::Transparent,
        board_header_border: 1.0,
        card_border: 1.0,
        chip_pad_y: 1,
        chip_pad_x: 5,
    },
    StylePresetTokens {
        font_scale: 1.02,
        spacing_scale: 1.15,
        height_scale: 1.10,
        radius_small: 6,
        radius_medium: 8,
        radius_large: 10,
        radius_pill: 10,
        toolbar_row_fill: SurfaceToken::SurfaceBg,
        toolbar_row_border: 1.0,
        board_panel_fill: SurfaceToken::PanelBg,
        board_panel_border: 1.0,
        board_header_fill: SurfaceToken::Transparent,
        board_header_border: 1.0,
        card_border: 1.0,
        chip_pad_y: 3,
        chip_pad_x: 8,
    },
    StylePresetTokens {
        font_scale: 1.0,
        spacing_scale: 1.0,
        height_scale: 1.0,
        radius_small: 0,
        radius_medium: 0,
        radius_large: 0,
        radius_pill: 0,
        toolbar_row_fill: SurfaceToken::Transparent,
        toolbar_row_border: 1.0,
        board_panel_fill: SurfaceToken::PanelBg,
        board_panel_border: 2.0,
        board_header_fill: SurfaceToken::Transparent,
        board_header_border: 2.0,
        card_border: 2.0,
        chip_pad_y: 2,
        chip_pad_x: 6,
    },
    StylePresetTokens {
        font_scale: 1.02,
        spacing_scale: 1.08,
        height_scale: 1.06,
        radius_small: 10,
        radius_medium: 12,
        radius_large: 14,
        radius_pill: 14,
        toolbar_row_fill: SurfaceToken::SurfaceBg,
        toolbar_row_border: 1.0,
        board_panel_fill: SurfaceToken::SurfaceBg,
        board_panel_border: 1.0,
        board_header_fill: SurfaceToken::SurfaceAltBg,
        board_header_border: 1.0,
        card_border: 1.0,
        chip_pad_y: 3,
        chip_pad_x: 8,
    },
];

pub struct ActiveThemeAccessor;

pub static MATTE_THEME: ActiveThemeAccessor = ActiveThemeAccessor;

static ACTIVE_THEME_INDEX: AtomicUsize = AtomicUsize::new(0);
static ACTIVE_STYLE_PRESET_INDEX: AtomicUsize = AtomicUsize::new(0);

impl Deref for ActiveThemeAccessor {
    type Target = ThemeTokens;

    fn deref(&self) -> &Self::Target {
        current_theme_ref()
    }
}

pub const COLUMN_ACCENTS: [Color32; 6] = [
    hex("#5f8fd2"),
    hex("#6aa36f"),
    hex("#d88b4b"),
    hex("#8c69c7"),
    hex("#c95b52"),
    hex("#5f9f9f"),
];

pub fn theme_index(theme_name: &str) -> usize {
    THEME_NAMES
        .iter()
        .position(|candidate| candidate.eq_ignore_ascii_case(theme_name))
        .unwrap_or(0)
}

pub fn style_preset_index(style_preset_name: &str) -> usize {
    STYLE_PRESET_NAMES
        .iter()
        .position(|candidate| candidate.eq_ignore_ascii_case(style_preset_name))
        .unwrap_or(0)
}

pub fn apply_theme(ctx: &egui::Context, theme_name: &str, style_preset_name: &str) {
    ACTIVE_THEME_INDEX.store(theme_index(theme_name), Ordering::Relaxed);
    ACTIVE_STYLE_PRESET_INDEX.store(style_preset_index(style_preset_name), Ordering::Relaxed);

    let theme = current_theme();
    let preset = current_style_preset();

    let mut style = (*ctx.style()).clone();
    style.visuals = make_visuals(theme);
    style.spacing.item_spacing = egui::vec2(6.0 * preset.spacing_scale, 5.0 * preset.spacing_scale);
    style.spacing.button_padding =
        egui::vec2(8.0 * preset.spacing_scale, 4.0 * preset.height_scale);
    style.spacing.indent = 12.0 * preset.spacing_scale;
    style.spacing.window_margin = egui::Margin::same((8.0 * preset.spacing_scale).round() as i8);
    style.visuals.widgets.inactive.corner_radius = CornerRadius::same(preset.radius_small);
    style.visuals.widgets.hovered.corner_radius = CornerRadius::same(preset.radius_small);
    style.visuals.widgets.active.corner_radius = CornerRadius::same(preset.radius_small);
    style.visuals.widgets.open.corner_radius = CornerRadius::same(preset.radius_small);
    style.text_styles = [
        (
            TextStyle::Heading,
            FontId::new(16.5 * preset.font_scale, FontFamily::Proportional),
        ),
        (
            TextStyle::Body,
            FontId::new(13.0 * preset.font_scale, FontFamily::Proportional),
        ),
        (
            TextStyle::Button,
            FontId::new(12.0 * preset.font_scale, FontFamily::Proportional),
        ),
        (
            TextStyle::Small,
            FontId::new(10.5 * preset.font_scale, FontFamily::Proportional),
        ),
        (
            TextStyle::Monospace,
            FontId::new(12.0 * preset.font_scale, FontFamily::Monospace),
        ),
    ]
    .into();
    ctx.set_style(style);
}

pub fn current_theme() -> ThemeTokens {
    *current_theme_ref()
}

pub fn current_style_preset() -> StylePresetTokens {
    STYLE_PRESETS[ACTIVE_STYLE_PRESET_INDEX
        .load(Ordering::Relaxed)
        .min(STYLE_PRESETS.len() - 1)]
}

fn current_theme_ref() -> &'static ThemeTokens {
    &THEMES[ACTIVE_THEME_INDEX
        .load(Ordering::Relaxed)
        .min(THEMES.len() - 1)]
}

fn surface_color(theme: ThemeTokens, token: SurfaceToken) -> Color32 {
    match token {
        SurfaceToken::Transparent => Color32::TRANSPARENT,
        SurfaceToken::AppBg => theme.app_bg,
        SurfaceToken::SidebarBg => theme.sidebar_bg,
        SurfaceToken::PanelBg => theme.panel_bg,
        SurfaceToken::SurfaceBg => theme.surface_bg,
        SurfaceToken::SurfaceAltBg => theme.surface_alt_bg,
        SurfaceToken::CardBg => theme.card_bg,
        SurfaceToken::InputBg => theme.input_bg,
    }
}

pub fn title_bar_frame() -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    egui::Frame::default()
        .fill(theme.app_bg)
        .stroke(Stroke::new(0.0, Color32::TRANSPARENT))
        .inner_margin(egui::Margin::symmetric(
            (14.0 * preset.spacing_scale).round() as i8,
            (10.0 * preset.height_scale).round() as i8,
        ))
}

pub fn menu_row_frame() -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    egui::Frame::default()
        .fill(surface_color(theme, preset.toolbar_row_fill))
        .stroke(Stroke::new(preset.toolbar_row_border, theme.border))
        .corner_radius(CornerRadius::same(preset.radius_medium))
        .inner_margin(egui::Margin::symmetric(
            (10.0 * preset.spacing_scale).round() as i8,
            (8.0 * preset.height_scale).round() as i8,
        ))
}

pub fn toolbar_row_frame() -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    egui::Frame::default()
        .fill(surface_color(theme, preset.toolbar_row_fill))
        .stroke(Stroke::new(
            preset.toolbar_row_border.max(1.0),
            theme.border,
        ))
        .corner_radius(CornerRadius::same(preset.radius_medium))
        .inner_margin(egui::Margin::symmetric(
            (10.0 * preset.spacing_scale).round() as i8,
            (7.0 * preset.height_scale).round() as i8,
        ))
}

pub fn sidebar_frame() -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    egui::Frame::default()
        .fill(theme.sidebar_bg)
        .stroke(Stroke::new(
            preset.board_panel_border.max(1.0),
            theme.border,
        ))
        .corner_radius(CornerRadius::same(preset.radius_medium))
        .inner_margin(egui::Margin::same(
            (10.0 * preset.spacing_scale).round() as i8
        ))
}

pub fn panel_frame() -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    egui::Frame::default()
        .fill(theme.panel_bg)
        .stroke(Stroke::new(
            preset.board_panel_border.max(1.0),
            theme.border,
        ))
        .corner_radius(CornerRadius::same(preset.radius_medium))
        .inner_margin(egui::Margin::same(
            (9.0 * preset.spacing_scale).round() as i8
        ))
}

pub fn task_card_frame(accent: Color32, editing: bool, archived: bool) -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    let fill = if archived {
        blend_colors(theme.card_bg, theme.text_muted, 0.10)
    } else if editing {
        blend_colors(theme.card_bg, accent, 0.12)
    } else {
        blend_colors(theme.card_bg, accent, 0.04)
    };
    let stroke = if editing {
        Stroke::new(preset.card_border, accent)
    } else if archived {
        Stroke::new(preset.card_border, theme.border)
    } else {
        Stroke::new(
            preset.card_border,
            blend_colors(theme.border_strong, accent, 0.30),
        )
    };
    egui::Frame::default()
        .fill(fill)
        .stroke(stroke)
        .corner_radius(CornerRadius::same(preset.radius_large))
        .inner_margin(egui::Margin::symmetric(
            (10.0 * preset.spacing_scale).round() as i8,
            (8.0 * preset.height_scale).round() as i8,
        ))
}

pub fn surface_frame() -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    egui::Frame::default()
        .fill(theme.panel_bg)
        .stroke(Stroke::new(
            preset.board_panel_border.max(1.0),
            theme.border,
        ))
        .corner_radius(CornerRadius::same(preset.radius_medium))
        .inner_margin(egui::Margin::same(
            (8.0 * preset.spacing_scale).round() as i8
        ))
}

pub fn task_action_frame() -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    egui::Frame::default()
        .fill(theme.input_bg)
        .stroke(Stroke::new(1.0, theme.border))
        .corner_radius(CornerRadius::same(preset.radius_small))
        .inner_margin(egui::Margin::symmetric(
            (5.0 * preset.spacing_scale).round() as i8,
            (3.0 * preset.height_scale).round() as i8,
        ))
}

pub fn task_content_frame() -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    egui::Frame::default()
        .fill(theme.input_bg)
        .stroke(Stroke::new(1.0, theme.border))
        .corner_radius(CornerRadius::same(preset.radius_medium))
        .inner_margin(egui::Margin::symmetric(
            (8.0 * preset.spacing_scale).round() as i8,
            (7.0 * preset.height_scale).round() as i8,
        ))
}

pub fn board_frame(selected: bool) -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    let stroke = if selected {
        Stroke::new(preset.board_header_border.max(1.0), theme.border_strong)
    } else {
        Stroke::new(preset.board_header_border.max(1.0), theme.border)
    };
    egui::Frame::default()
        .fill(surface_color(theme, preset.board_panel_fill))
        .stroke(stroke)
        .corner_radius(CornerRadius::same(preset.radius_medium))
        .inner_margin(egui::Margin::same(
            (10.0 * preset.spacing_scale).round() as i8
        ))
}

pub fn badge_frame(accent: Color32) -> egui::Frame {
    let theme = current_theme();
    let preset = current_style_preset();
    egui::Frame::default()
        .fill(blend_colors(theme.chip_bg, accent, 0.16))
        .stroke(Stroke::new(
            1.0,
            blend_colors(theme.chip_border, accent, 0.55),
        ))
        .corner_radius(CornerRadius::same(preset.radius_pill))
        .inner_margin(egui::Margin::symmetric(
            preset.chip_pad_x,
            preset.chip_pad_y,
        ))
}

fn make_visuals(theme: ThemeTokens) -> Visuals {
    let mut visuals = Visuals::dark();
    visuals.override_text_color = Some(theme.text_primary);
    visuals.window_fill = theme.app_bg;
    visuals.panel_fill = theme.app_bg;
    visuals.extreme_bg_color = theme.input_bg;
    visuals.faint_bg_color = theme.surface_alt_bg;
    visuals.code_bg_color = theme.input_bg;
    visuals.selection.bg_fill = theme.accent;
    visuals.selection.stroke = Stroke::new(1.0, theme.border_strong);
    visuals.widgets.noninteractive.bg_fill = theme.panel_bg;
    visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0, theme.border);
    visuals.widgets.noninteractive.fg_stroke = Stroke::new(1.0, theme.text_secondary);
    visuals.widgets.inactive.bg_fill = theme.input_bg;
    visuals.widgets.inactive.weak_bg_fill = theme.input_bg;
    visuals.widgets.inactive.bg_stroke = Stroke::new(1.0, theme.border);
    visuals.widgets.inactive.fg_stroke = Stroke::new(1.0, theme.text_primary);
    visuals.widgets.hovered.bg_fill = theme.surface_alt_bg;
    visuals.widgets.hovered.weak_bg_fill = theme.surface_alt_bg;
    visuals.widgets.hovered.bg_stroke = Stroke::new(1.0, theme.border_strong);
    visuals.widgets.hovered.fg_stroke = Stroke::new(1.0, theme.text_primary);
    visuals.widgets.active.bg_fill = theme.accent_soft;
    visuals.widgets.active.weak_bg_fill = theme.accent_soft;
    visuals.widgets.active.bg_stroke = Stroke::new(1.0, theme.input_focus);
    visuals.widgets.active.fg_stroke = Stroke::new(1.0, theme.text_primary);
    visuals.widgets.open.bg_fill = theme.surface_alt_bg;
    visuals.widgets.open.weak_bg_fill = theme.surface_alt_bg;
    visuals.widgets.open.bg_stroke = Stroke::new(1.0, theme.border_strong);
    visuals.widgets.open.fg_stroke = Stroke::new(1.0, theme.text_primary);
    visuals.hyperlink_color = theme.accent;
    visuals.warn_fg_color = theme.danger;
    visuals.error_fg_color = theme.danger;
    visuals
}

pub fn blend_colors(base: Color32, accent: Color32, amount: f32) -> Color32 {
    let amount = amount.clamp(0.0, 1.0);
    let blend = |left: u8, right: u8| -> u8 {
        ((left as f32) * (1.0 - amount) + (right as f32) * amount)
            .round()
            .clamp(0.0, 255.0) as u8
    };
    Color32::from_rgb(
        blend(base.r(), accent.r()),
        blend(base.g(), accent.g()),
        blend(base.b(), accent.b()),
    )
}

pub const fn hex(value: &str) -> Color32 {
    let bytes = value.as_bytes();
    Color32::from_rgb(
        parse_hex_pair(bytes[1], bytes[2]),
        parse_hex_pair(bytes[3], bytes[4]),
        parse_hex_pair(bytes[5], bytes[6]),
    )
}

const fn hex_nibble(value: u8) -> u8 {
    match value {
        b'0'..=b'9' => value - b'0',
        b'a'..=b'f' => value - b'a' + 10,
        b'A'..=b'F' => value - b'A' + 10,
        _ => 0,
    }
}

const fn parse_hex_pair(high: u8, low: u8) -> u8 {
    (hex_nibble(high) << 4) | hex_nibble(low)
}
