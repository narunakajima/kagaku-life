"""Google Drive の同期フォルダの場所を返す（2026-12-21〜。lamp-whisper の lw_paths.py と同じ仕組み）。

Drive の同期フォルダ名は `GoogleDrive-<アカウントのメールアドレス>` になる。アドレスをコードに直書きすると
権限プラグインがスクリプトの実行を止めるため、ここで探して返す。

- 環境変数 KL_GDRIVE_DIR があれば、それを使う（例: ~/Library/CloudStorage/GoogleDrive-xxx）
- なければ ~/Library/CloudStorage/GoogleDrive-* を探し、マイドライブ/Kagaku-Life を持つものを優先する
"""
import os
from pathlib import Path

_CLOUD = Path.home() / "Library" / "CloudStorage"


def _find_gdrive_dir() -> Path:
    env = os.environ.get("KL_GDRIVE_DIR")
    if env:
        return Path(env).expanduser()
    cands = sorted(_CLOUD.glob("GoogleDrive-*"))
    for key in ("マイドライブ/Kagaku-Life", "マイドライブ"):
        # os.path.isdir は macOS の権限エラーでも例外を出さない（Path.is_dir は出すことがある）
        hits = [p for p in cands if os.path.isdir(p / key)]
        if hits:
            return hits[0]
    if cands:
        return cands[0]
    # 見つからないときは存在しないパスを返し、呼び出し側の「ファイルが無い」エラーで気づけるようにする
    return _CLOUD / "GoogleDrive-NOT-FOUND"


GDRIVE_DIR = _find_gdrive_dir()          # ~/Library/CloudStorage/GoogleDrive-xxx
GDRIVE_DIRNAME = GDRIVE_DIR.name         # GoogleDrive-xxx
MY_DRIVE = GDRIVE_DIR / "マイドライブ"
KL_DRIVE = MY_DRIVE / "Kagaku-Life"


if __name__ == "__main__":
    print("Kagaku-Life:", "存在する" if KL_DRIVE.is_dir() else "見つからない")
