import os
import re
import shutil
import uuid
from copy import deepcopy

from .common import createDirectoryIfNotExists

ASSET_DIRECTORY_NAME = "_assets"
EXPORTED_ASSET_SUFFIX = "_assets"
MANAGED_ASSET_PREFIX = f"../{ASSET_DIRECTORY_NAME}/"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
MARKDOWN_IMAGE_RE = re.compile(r"(!\[[^\]]*]\()(?P<path>[^)]+)(\))")


def normalizeImageExtension(extension, default=".png"):
    value = str(extension or "").strip().lower()
    if not value:
        value = default
    if not value.startswith("."):
        value = f".{value}"
    if value not in IMAGE_EXTENSIONS:
        return default
    return value


def isSupportedImageFile(path):
    return os.path.splitext(str(path or ""))[1].lower() in IMAGE_EXTENSIONS


def ensureAssetDirectory(data_root):
    path = os.path.join(str(data_root or ""), ASSET_DIRECTORY_NAME)
    createDirectoryIfNotExists(path)
    return path


def createManagedAssetTarget(data_root, extension=".png"):
    ext = normalizeImageExtension(extension)
    filename = f"asset-{uuid.uuid4().hex}{ext}"
    return os.path.join(ensureAssetDirectory(data_root), filename), filename


def managedAssetMarkdownPath(asset_name):
    return f"{MANAGED_ASSET_PREFIX}{os.path.basename(str(asset_name or '').strip())}"


def copyFileToManagedAsset(source_path, data_root):
    if not os.path.isfile(source_path):
        raise FileNotFoundError(source_path)
    target_path, asset_name = createManagedAssetTarget(data_root, os.path.splitext(source_path)[1])
    shutil.copy2(source_path, target_path)
    return target_path, managedAssetMarkdownPath(asset_name)


def _cleanMarkdownPath(value):
    text = str(value or "").strip()
    if len(text) >= 2 and text[0] == "<" and text[-1] == ">":
        return text[1:-1].strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1].strip()
    return text


def isManagedAssetPath(value):
    normalized = _cleanMarkdownPath(value).replace("\\", "/")
    return normalized.startswith(MANAGED_ASSET_PREFIX)


def getManagedAssetName(value):
    if not isManagedAssetPath(value):
        return ""
    return os.path.basename(_cleanMarkdownPath(value).replace("\\", "/"))


def rewriteMarkdownImagePaths(text, path_rewriter):
    source = str(text or "")

    def _replace(match):
        current_path = _cleanMarkdownPath(match.group("path"))
        replacement = path_rewriter(current_path)
        if not replacement or replacement == current_path:
            return match.group(0)
        return f"{match.group(1)}{replacement}{match.group(3)}"

    return MARKDOWN_IMAGE_RE.sub(_replace, source)


def rewriteBoardAssetPaths(board_payload, path_rewriter):
    payload = deepcopy(board_payload)
    for column in payload.get("columns", []):
        for task in column.get("tasks", []):
            if isinstance(task, dict):
                task["text"] = rewriteMarkdownImagePaths(task.get("text", ""), path_rewriter)
    return payload


def collectManagedAssetNames(board_payloads):
    payloads = board_payloads if isinstance(board_payloads, list) else [board_payloads]
    names = set()

    for payload in payloads:
        for column in payload.get("columns", []):
            for task in column.get("tasks", []):
                if not isinstance(task, dict):
                    continue
                text = str(task.get("text", ""))
                for match in MARKDOWN_IMAGE_RE.finditer(text):
                    asset_name = getManagedAssetName(match.group("path"))
                    if asset_name:
                        names.add(asset_name)
    return names


def exportedAssetDirectoryForFile(file_path):
    stem, _ = os.path.splitext(str(file_path or "").strip())
    return f"{stem}{EXPORTED_ASSET_SUFFIX}"


def exportedAssetMarkdownPath(file_path, asset_name):
    folder_name = os.path.basename(exportedAssetDirectoryForFile(file_path))
    return f"{folder_name}/{os.path.basename(str(asset_name or '').strip())}"


def resolveExportedAssetFile(reference, import_file_path):
    raw = _cleanMarkdownPath(reference)
    if not raw:
        return ""
    candidate = os.path.abspath(os.path.join(os.path.dirname(import_file_path), raw))
    asset_dir = os.path.abspath(exportedAssetDirectoryForFile(import_file_path))
    try:
        within_export_dir = os.path.commonpath([candidate, asset_dir]) == asset_dir
    except ValueError:
        within_export_dir = False
    if within_export_dir and os.path.isfile(candidate):
        return candidate
    return ""
