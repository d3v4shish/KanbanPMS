from .common import *
from .globals import *
from .appearance import DEFAULT_STYLE_PRESET, DEFAULT_THEME, normalizeStylePreset, normalizeTheme
from .platform_paths import (
    platform_app_backup_directory,
    platform_app_data_directory,
    resolve_default_app_directory,
    uses_legacy_app_directory,
)


def _runtimeOverridePath(env_name):
    value = str(os.environ.get(env_name, "") or "").strip()
    if not value:
        return ""
    return os.path.abspath(value)


def _defaultCategoryBoardSort():
    return dict(DEFAULT_CATEGORY_BOARD_SORT)


def _normalizeCategoryBoardSort(sort_data):
    data = sort_data if isinstance(sort_data, dict) else {}
    mode = str(data.get("mode", BOARD_SORT_MODE_MANUAL)).strip().lower()
    if mode not in BOARD_SORT_MODES:
        mode = BOARD_SORT_MODE_MANUAL
    selected_column_name = str(data.get("selected_column_name", "") or "").strip()
    return {
        "mode": mode,
        "selected_column_name": selected_column_name,
    }


def _normalizeCategoryBoardSorts(sort_map):
    if not isinstance(sort_map, dict):
        return {}
    normalized = {}
    for category, value in sort_map.items():
        name = str(category or "").strip()
        if not name:
            continue
        normalized[name] = _normalizeCategoryBoardSort(value)
    return normalized


def _boardDensityKey(board_id, workspace=""):
    board_key = str(board_id or "").strip()
    if not board_key:
        return ""
    workspace_key = str(workspace or "").strip()
    if workspace_key:
        workspace_key = os.path.normcase(os.path.abspath(workspace_key))
    return f"{workspace_key}\x1f{board_key}"


def _normalizeBoardDensities(density_map):
    """Return per-board density preferences with stable string board IDs."""
    if not isinstance(density_map, dict):
        return {}
    normalized = {}
    for board_id, density in density_map.items():
        key = str(board_id or "").strip()
        if not key:
            continue
        value = str(density or "detailed").strip().lower()
        normalized[key] = value if value in {"detailed", "compact"} else "detailed"
    return normalized


_UI_FONT_SCALE_MIN = 0.85
_UI_FONT_SCALE_MAX = 1.40
_UI_FONT_SCALE_STEP = 0.05


def _normalizeUiFontScale(scale):
    try:
        numeric = float(scale)
    except (TypeError, ValueError):
        numeric = 1.0
    numeric = max(_UI_FONT_SCALE_MIN, min(_UI_FONT_SCALE_MAX, numeric))
    return round(round(numeric / _UI_FONT_SCALE_STEP) * _UI_FONT_SCALE_STEP, 2)


def _normalizeHexColor(color):
    value = str(color or "").strip()
    if not value:
        return ""
    if not re.match(r"^#[0-9a-fA-F]{6}$", value):
        raise ValueError("UI text color must be a hex color like #AABBCC")
    return value.lower()


def _normalizeBoardHeadingFontFamily(font_family):
    return str(font_family or "").strip()


def _normalizeBool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value or "").strip().lower()
    return text in {"1", "true", "yes", "on", "enabled"}


class ConfigPath:

    def directory(self):
        override = _runtimeOverridePath("KANBANPMS_APP_DIR_OVERRIDE")
        if override:
            createDirectoryIfNotExists(override)
            return override
        return resolve_default_app_directory(APP_NAME)

    def _usesEmbeddedStorageLayout(self):
        if _runtimeOverridePath("KANBANPMS_APP_DIR_OVERRIDE"):
            return True
        return uses_legacy_app_directory(APP_NAME, self.directory())

    def filename(self):
        return joinPath(self.directory(), CONFIG_FILE)
    
    def stylesFilePath(self):
        return joinPath(self.directory(), STYLES_QSS_FILE)
    
    def mdCssFilePath(self):
        return joinPath(self.directory(), MD_CSS_FILE)
    
    def dataDirectoryPath(self):
        if self._usesEmbeddedStorageLayout():
            path = joinPath(self.directory(), DATA_DIRECTORY)
        else:
            path = platform_app_data_directory(APP_NAME)
        createDirectoryIfNotExists(path)
        return path

    def backupDirectoryPath(self):
        if self._usesEmbeddedStorageLayout():
            path = joinPath(self.directory(), "backups")
        else:
            path = platform_app_backup_directory(APP_NAME)
        createDirectoryIfNotExists(path)
        return path
    
    def exists(self):
        return os.path.exists(self.filename())


class DefaultConfig:
    """ 
    - if no config fie exists:
    - writes default CSS, QSS and config
    - gurantees a valid config, if none existed.
    """
    QssStylesFile             = "QssStylesFile"
    MdCssFile                 = "MdCssFile"
    DataStorageDirectory      = "DataStorageDirectory"
    Categories                = "Categories"
    MinimizeSplitterThreshold = "MinimizeSplitterThreshold"
    MenuScale                 = "MenuScale"
    CardFontScale             = "CardFontScale"
    UiFontScale               = "UiFontScale"
    UiTextColor               = "UiTextColor"
    BoardHeadingFontFamily    = "BoardHeadingFontFamily"
    Theme                     = "Theme"
    StylePreset               = "StylePreset"
    BackupDirectory           = "BackupDirectory"
    GlobalColumnTypeCatalog   = "GlobalColumnTypeCatalog"
    CategoryBoardSorts        = "CategoryBoardSorts"
    BoardDensities            = "BoardDensities"
    CloseToTray               = "CloseToTray"
    StartOnStartup            = "StartOnStartup"
    OnboardingTourCompleted   = "OnboardingTourCompleted"
    DefaultMenuScale          = 1.0
    DefaultCardFontScale      = 1.0
    DefaultUiFontScale        = 1.0
    DefaultUiTextColor        = ""
    DefaultBoardHeadingFontFamily = ""
    DefaultTheme              = DEFAULT_THEME
    DefaultStylePreset        = DEFAULT_STYLE_PRESET
    DefaultCloseToTray        = False
    DefaultStartOnStartup     = False
    DefaultOnboardingTourCompleted = False
    
    def __init__(self):
        self.config_path = ConfigPath()
        if not self.config_path.exists():
            Log.error(f"ConfigFile: Not Found @ {self.config_path.filename()}")
            self.create()
    
    def __writeStylesFile(self):
        Log.info("DefaultQSS: creating a default QSS file ...")
        createDirectoryIfNotExists(self.config_path.directory())
        with open(self.config_path.stylesFilePath(), 'w') as f:
            f.write(DEF_QSS)
            
    def __writeMdStylesFile(self):
        Log.info("DefaultCSS: creating a default Markdown CSS file ...")
        createDirectoryIfNotExists(self.config_path.directory())
        with open(self.config_path.mdCssFilePath(), 'w') as f:
            f.write(DEF_MD_SHEET)
    
    @staticmethod
    def defaultCategories():
        return ["Urgent", "Later", "Never"]
    

    def config(self):
        return {
            DefaultConfig.QssStylesFile       : self.config_path.stylesFilePath(),
            DefaultConfig.MdCssFile           : self.config_path.mdCssFilePath(),
            DefaultConfig.DataStorageDirectory: self.config_path.dataDirectoryPath(),
            DefaultConfig.Categories          : DefaultConfig.defaultCategories(),
            DefaultConfig.MenuScale           : DefaultConfig.DefaultMenuScale,
            DefaultConfig.CardFontScale       : DefaultConfig.DefaultCardFontScale,
            DefaultConfig.UiFontScale         : DefaultConfig.DefaultUiFontScale,
            DefaultConfig.UiTextColor         : DefaultConfig.DefaultUiTextColor,
            DefaultConfig.BoardHeadingFontFamily: DefaultConfig.DefaultBoardHeadingFontFamily,
            DefaultConfig.Theme               : DefaultConfig.DefaultTheme,
            DefaultConfig.StylePreset         : DefaultConfig.DefaultStylePreset,
            DefaultConfig.BackupDirectory     : self.config_path.backupDirectoryPath(),
            DefaultConfig.GlobalColumnTypeCatalog: defaultColumnTypeCatalog(),
            DefaultConfig.CategoryBoardSorts  : {},
            DefaultConfig.BoardDensities      : {},
            DefaultConfig.CloseToTray         : DefaultConfig.DefaultCloseToTray,
            DefaultConfig.StartOnStartup      : DefaultConfig.DefaultStartOnStartup,
            DefaultConfig.OnboardingTourCompleted: DefaultConfig.DefaultOnboardingTourCompleted,
        }
    
    def create(self):
        Log.info("DefaultConfigFile: creating a default config file...")
        createDirectoryIfNotExists(self.config_path.directory())
        self.__writeMdStylesFile()
        self.__writeStylesFile()
        writeJson(self.config_path.filename(), self.config())
    
    def read(self):
        if self.config_path.exists():
            try:
                data = readJson(self.config_path.filename())
                Log.info(
                    "Config loaded",
                    extra={
                        "event": "config.load",
                        "path": self.config_path.filename(),
                        "result": "ok",
                    },
                )
                return data
            except Exception as exc:
                quarantineCorruptFile(self.config_path.filename(), reason=str(exc))
                self.create()
                data = readJson(self.config_path.filename())
                Log.info(
                    "Config regenerated after corruption",
                    extra={
                        "event": "config.load",
                        "path": self.config_path.filename(),
                        "result": "regenerated",
                    },
                )
                return data
        return None


@singleton
class Config:
    """ 
    - needs a valid config file (use DefaultConfig for gurantee)
    - helper for reading values from config file.
    """
    def __init__(self):
        self.config_path    = ConfigPath()
        self.default_config = DefaultConfig() ## gurantees a config, if none existed
        self.config         = self.default_config.read()
        if not isinstance(self.config, dict):
            self.default_config.create()
            self.config = self.default_config.read() or self.default_config.config()
        self.config = self._normalizeConfigSnapshot(self.config)
        self._writeConfig()
    
    def __get(self, key, default_value=None):
        return self.config.get(key, default_value)

    def _writeConfig(self):
        createDirectoryIfNotExists(self.config_path.directory())
        try:
            writeJson(self.config_path.filename(), self.config)
        except OSError as exc:
            Log.warning(f"Config write skipped ({self.config_path.filename()}): {exc}")

    def _normalizeConfigSnapshot(self, snapshot):
        if not isinstance(snapshot, dict):
            raise ValueError("Config snapshot must be a JSON object")
        normalized = dict(self.default_config.config())
        normalized[DefaultConfig.QssStylesFile] = str(
            snapshot.get(DefaultConfig.QssStylesFile, normalized[DefaultConfig.QssStylesFile]) or normalized[DefaultConfig.QssStylesFile]
        )
        normalized[DefaultConfig.MdCssFile] = str(
            snapshot.get(DefaultConfig.MdCssFile, normalized[DefaultConfig.MdCssFile]) or normalized[DefaultConfig.MdCssFile]
        )
        normalized[DefaultConfig.DataStorageDirectory] = str(
            snapshot.get(DefaultConfig.DataStorageDirectory, normalized[DefaultConfig.DataStorageDirectory])
            or normalized[DefaultConfig.DataStorageDirectory]
        )
        normalized[DefaultConfig.BackupDirectory] = str(
            snapshot.get(DefaultConfig.BackupDirectory, normalized[DefaultConfig.BackupDirectory])
            or normalized[DefaultConfig.BackupDirectory]
        )
        categories = snapshot.get(DefaultConfig.Categories, normalized[DefaultConfig.Categories])
        if not isinstance(categories, list):
            categories = DefaultConfig.defaultCategories()
        deduped_categories = []
        seen_categories = set()
        for category in categories:
            value = str(category).strip()
            key = value.lower()
            if not value or key in seen_categories:
                continue
            seen_categories.add(key)
            deduped_categories.append(value)
        normalized[DefaultConfig.Categories] = deduped_categories or DefaultConfig.defaultCategories()
        normalized[DefaultConfig.MenuScale] = float(
            snapshot.get(DefaultConfig.MenuScale, normalized[DefaultConfig.MenuScale])
        )
        normalized[DefaultConfig.CardFontScale] = float(
            snapshot.get(DefaultConfig.CardFontScale, normalized[DefaultConfig.CardFontScale])
        )
        normalized[DefaultConfig.UiFontScale] = _normalizeUiFontScale(
            snapshot.get(DefaultConfig.UiFontScale, normalized[DefaultConfig.UiFontScale])
        )
        normalized[DefaultConfig.UiTextColor] = _normalizeHexColor(
            snapshot.get(DefaultConfig.UiTextColor, normalized[DefaultConfig.UiTextColor])
        )
        normalized[DefaultConfig.BoardHeadingFontFamily] = _normalizeBoardHeadingFontFamily(
            snapshot.get(DefaultConfig.BoardHeadingFontFamily, normalized[DefaultConfig.BoardHeadingFontFamily])
        )
        normalized[DefaultConfig.Theme] = normalizeTheme(snapshot.get(DefaultConfig.Theme))
        normalized[DefaultConfig.StylePreset] = normalizeStylePreset(snapshot.get(DefaultConfig.StylePreset))
        normalized[DefaultConfig.CloseToTray] = _normalizeBool(
            snapshot.get(DefaultConfig.CloseToTray, normalized[DefaultConfig.CloseToTray])
        )
        normalized[DefaultConfig.StartOnStartup] = _normalizeBool(
            snapshot.get(DefaultConfig.StartOnStartup, normalized[DefaultConfig.StartOnStartup])
        )
        normalized[DefaultConfig.OnboardingTourCompleted] = _normalizeBool(
            snapshot.get(
                DefaultConfig.OnboardingTourCompleted,
                normalized[DefaultConfig.OnboardingTourCompleted],
            )
        )
        normalized[DefaultConfig.GlobalColumnTypeCatalog] = normalizeColumnTypeCatalog(
            snapshot.get(
                DefaultConfig.GlobalColumnTypeCatalog,
                normalized[DefaultConfig.GlobalColumnTypeCatalog],
            ),
            require_defaults=True,
        )
        normalized[DefaultConfig.CategoryBoardSorts] = _normalizeCategoryBoardSorts(
            snapshot.get(DefaultConfig.CategoryBoardSorts, normalized[DefaultConfig.CategoryBoardSorts])
        )
        normalized[DefaultConfig.BoardDensities] = _normalizeBoardDensities(
            snapshot.get(DefaultConfig.BoardDensities, normalized[DefaultConfig.BoardDensities])
        )
        allowed = {category.lower() for category in normalized[DefaultConfig.Categories]}
        normalized[DefaultConfig.CategoryBoardSorts] = {
            category: value
            for category, value in normalized[DefaultConfig.CategoryBoardSorts].items()
            if category.lower() in allowed
        }
        return normalized

    def validateConfigSnapshot(self, snapshot):
        return self._normalizeConfigSnapshot(snapshot)

    def getConfigSnapshot(self):
        return dict(self.config)

    def replaceConfig(self, snapshot):
        self.config = self._normalizeConfigSnapshot(snapshot)
        self._writeConfig()
        return self.getConfigSnapshot()

    def reloadConfigFromDisk(self):
        loaded = self.default_config.read()
        if not isinstance(loaded, dict):
            self.default_config.create()
            loaded = self.default_config.read() or self.default_config.config()
        self.config = self._normalizeConfigSnapshot(loaded)
        self._writeConfig()
        return self.getConfigSnapshot()
    
    def getStylesFilePath(self):
        return self.__get(DefaultConfig.QssStylesFile, self.config_path.stylesFilePath())
    
    def getMdCssFilePath(self):
        return self.__get(DefaultConfig.MdCssFile, self.config_path.mdCssFilePath())
    
    def getDataDirectory(self):
        override = _runtimeOverridePath("KANBANPMS_DATA_DIR_OVERRIDE")
        if override:
            resolution = self._resolveWritableDirectory(
                override,
                override,
                local_fallback=override,
                label="Data directory override",
            )
            return resolution["effective"]
        configured = self.__get(DefaultConfig.DataStorageDirectory, self.config_path.dataDirectoryPath())
        fallback = self.config_path.dataDirectoryPath()
        local_fallback = os.path.abspath(os.path.join(os.getcwd(), "_kanban_data"))
        resolution = self._resolveWritableDirectory(
            configured,
            fallback,
            local_fallback=local_fallback,
            label="Data directory",
        )
        return resolution["effective"]

    def getConfiguredBackupDirectory(self):
        return str(self.__get(DefaultConfig.BackupDirectory, self.config_path.backupDirectoryPath()) or "").strip()

    def getDefaultBackupDirectory(self):
        return self.config_path.backupDirectoryPath()

    def getBackupDirectoryResolution(self):
        override = _runtimeOverridePath("KANBANPMS_BACKUP_DIR_OVERRIDE")
        if override:
            return self._resolveWritableDirectory(
                override,
                override,
                local_fallback=override,
                label="Backup directory override",
            )
        return self._resolveWritableDirectory(
            self.getConfiguredBackupDirectory(),
            self.getDefaultBackupDirectory(),
            local_fallback=os.path.abspath(os.path.join(os.getcwd(), "_kanban_backups")),
            label="Backup directory",
        )

    def getBackupDirectory(self):
        return self.getBackupDirectoryResolution()["effective"]

    def setBackupDirectory(self, directory):
        value = str(directory or "").strip() or self.getDefaultBackupDirectory()
        self.config[DefaultConfig.BackupDirectory] = value
        self._writeConfig()

    def getGlobalColumnTypeCatalog(self):
        return normalizeColumnTypeCatalog(
            self.__get(
                DefaultConfig.GlobalColumnTypeCatalog,
                default_value=defaultColumnTypeCatalog(),
            ),
            require_defaults=True,
        )

    def setGlobalColumnTypeCatalog(self, catalog):
        self.config[DefaultConfig.GlobalColumnTypeCatalog] = normalizeColumnTypeCatalog(
            catalog,
            require_defaults=True,
        )
        self._writeConfig()

    def _ensureWritableDirectory(self, path):
        createDirectoryIfNotExists(path)
        probe = os.path.join(path, f".kanban_write_probe_{os.getpid()}_{uuid.uuid4().hex}")
        try:
            with open(probe, "x", encoding="utf-8") as handle:
                handle.write("ok")
        finally:
            try:
                if os.path.exists(probe):
                    os.remove(probe)
            except OSError:
                pass
        return True

    def _resolveWritableDirectory(self, configured, fallback, local_fallback=None, label="Directory"):
        configured_path = os.path.abspath(str(configured or "").strip())
        fallback_path = os.path.abspath(str(fallback or "").strip())
        candidates = []
        seen = set()
        for candidate in (configured_path, fallback_path, local_fallback):
            path = os.path.abspath(str(candidate or "").strip()) if candidate else ""
            if not path or path in seen:
                continue
            seen.add(path)
            candidates.append(path)

        last_error = None
        selected = None
        for candidate in candidates:
            try:
                if self._ensureWritableDirectory(candidate):
                    selected = candidate
                    break
            except Exception as exc:
                last_error = exc
                Log.warning(f"{label} unavailable ({candidate}): {exc}")

        if selected is None:
            raise RuntimeError(f"No writable directory available for {label.lower()}: {last_error}")

        if selected != configured_path:
            Log.warning(f"Configured {label.lower()} unavailable ({configured_path}). Using {selected}")
        return {
            "configured": configured_path,
            "default": fallback_path,
            "effective": selected,
            "fallback_used": selected != configured_path,
            "last_error": str(last_error or ""),
        }
    
    def getStyles(self):
        return read(self.getStylesFilePath())
    
    def getMdCss(self):
        return read(self.getMdCssFilePath())

    def getCategories(self):
        categories = self.__get(DefaultConfig.Categories, DefaultConfig.defaultCategories())
        if not isinstance(categories, list):
            categories = DefaultConfig.defaultCategories()
        normalized = []
        seen = set()
        for category in categories:
            value = str(category).strip()
            key = value.lower()
            if not value or key in seen:
                continue
            normalized.append(value)
            seen.add(key)
        return normalized or DefaultConfig.defaultCategories()

    def setCategories(self, categories):
        normalized = []
        seen = set()
        for category in categories:
            value = str(category).strip()
            key = value.lower()
            if not value or key in seen:
                continue
            normalized.append(value)
            seen.add(key)
        if not normalized:
            normalized = DefaultConfig.defaultCategories()
        self.config[DefaultConfig.Categories] = normalized
        existing_sorts = _normalizeCategoryBoardSorts(
            self.config.get(DefaultConfig.CategoryBoardSorts, {})
        )
        allowed = {category.lower() for category in normalized}
        self.config[DefaultConfig.CategoryBoardSorts] = {
            category: value
            for category, value in existing_sorts.items()
            if category.lower() in allowed
        }
        self._writeConfig()
    
    def getMinimizeSplitterThreshold(self):
        return self.__get(DefaultConfig.MinimizeSplitterThreshold, default_value=1920)

    def getMenuScale(self):
        return float(self.__get(DefaultConfig.MenuScale, default_value=DefaultConfig.DefaultMenuScale))

    def setMenuScale(self, scale):
        self.config[DefaultConfig.MenuScale] = float(scale)
        self._writeConfig()

    def getCardFontScale(self):
        return float(self.__get(DefaultConfig.CardFontScale, default_value=DefaultConfig.DefaultCardFontScale))

    def setCardFontScale(self, scale):
        self.config[DefaultConfig.CardFontScale] = float(scale)
        self._writeConfig()

    def getUiFontScale(self):
        return float(self.__get(DefaultConfig.UiFontScale, default_value=DefaultConfig.DefaultUiFontScale))

    def setUiFontScale(self, scale):
        self.config[DefaultConfig.UiFontScale] = _normalizeUiFontScale(scale)
        self._writeConfig()

    def getUiTextColor(self):
        return str(self.__get(DefaultConfig.UiTextColor, default_value=DefaultConfig.DefaultUiTextColor) or "").strip().lower()

    def setUiTextColor(self, color):
        self.config[DefaultConfig.UiTextColor] = _normalizeHexColor(color)
        self._writeConfig()

    def getBoardHeadingFontFamily(self):
        return _normalizeBoardHeadingFontFamily(
            self.__get(
                DefaultConfig.BoardHeadingFontFamily,
                default_value=DefaultConfig.DefaultBoardHeadingFontFamily,
            )
        )

    def setBoardHeadingFontFamily(self, font_family):
        self.config[DefaultConfig.BoardHeadingFontFamily] = _normalizeBoardHeadingFontFamily(font_family)
        self._writeConfig()

    def getTheme(self):
        return normalizeTheme(self.__get(DefaultConfig.Theme))

    def setTheme(self, theme):
        self.config[DefaultConfig.Theme] = normalizeTheme(theme)
        self._writeConfig()

    def getStylePreset(self):
        return normalizeStylePreset(self.__get(DefaultConfig.StylePreset))

    def setStylePreset(self, style_preset):
        self.config[DefaultConfig.StylePreset] = normalizeStylePreset(style_preset)
        self._writeConfig()

    def getCloseToTray(self):
        return _normalizeBool(
            self.__get(DefaultConfig.CloseToTray, default_value=DefaultConfig.DefaultCloseToTray)
        )

    def setCloseToTray(self, enabled):
        self.config[DefaultConfig.CloseToTray] = _normalizeBool(enabled)
        self._writeConfig()

    def getStartOnStartup(self):
        return _normalizeBool(
            self.__get(DefaultConfig.StartOnStartup, default_value=DefaultConfig.DefaultStartOnStartup)
        )

    def setStartOnStartup(self, enabled):
        self.config[DefaultConfig.StartOnStartup] = _normalizeBool(enabled)
        self._writeConfig()

    def getOnboardingTourCompleted(self):
        return _normalizeBool(
            self.__get(
                DefaultConfig.OnboardingTourCompleted,
                default_value=DefaultConfig.DefaultOnboardingTourCompleted,
            )
        )

    def setOnboardingTourCompleted(self, enabled):
        self.config[DefaultConfig.OnboardingTourCompleted] = _normalizeBool(enabled)
        self._writeConfig()

    def getCategoryBoardSorts(self):
        return _normalizeCategoryBoardSorts(
            self.__get(DefaultConfig.CategoryBoardSorts, default_value={})
        )

    def getCategoryBoardSort(self, category):
        normalized = self.getCategoryBoardSorts()
        category_name = str(category or "").strip()
        if not category_name:
            return _defaultCategoryBoardSort()
        return normalized.get(category_name, _defaultCategoryBoardSort())

    def setCategoryBoardSort(self, category, sort_data):
        category_name = str(category or "").strip()
        if not category_name:
            return
        sorts = self.getCategoryBoardSorts()
        sorts[category_name] = _normalizeCategoryBoardSort(sort_data)
        self.config[DefaultConfig.CategoryBoardSorts] = sorts
        self._writeConfig()

    def getBoardDensity(self, board_id, workspace=""):
        """Return the saved density for a stable board ID, defaulting to Detailed."""
        key = _boardDensityKey(board_id, workspace)
        density_map = self.__get(DefaultConfig.BoardDensities, default_value={})
        density = density_map.get(key, "detailed") if isinstance(density_map, dict) else "detailed"
        return density if density in {"detailed", "compact"} else "detailed"

    def setBoardDensity(self, board_id, density, workspace=""):
        """Persist a board's presentation density without changing board data."""
        key = _boardDensityKey(board_id, workspace)
        if not key:
            return
        normalized = self.__get(DefaultConfig.BoardDensities, default_value={})
        if not isinstance(normalized, dict):
            normalized = {}
        value = str(density or "detailed").strip().lower()
        normalized[key] = value if value in {"detailed", "compact"} else "detailed"
        self.config[DefaultConfig.BoardDensities] = normalized
        self._writeConfig()
