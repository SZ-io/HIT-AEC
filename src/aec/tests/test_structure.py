from pathlib import Path

PROJECT_DIR = Path(__file__).parent.parent
FOLDERS = ["generator", "features", "models", "service", "dashboard", "notebooks", "tests"]


def test_project_folders_exist():
    for folder in FOLDERS:
        assert (PROJECT_DIR / folder).is_dir(), f"Missing folder: {folder}"
