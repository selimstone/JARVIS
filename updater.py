
import argparse
import ctypes
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path


def wait_for_process(pid):
    if sys.platform == "win32":
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = [
            wintypes.DWORD, wintypes.BOOL, wintypes.DWORD
        ]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.WaitForSingleObject.argtypes = [
            wintypes.HANDLE, wintypes.DWORD
        ]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        handle = kernel32.OpenProcess(0x00100000, False, pid)
        if handle:
            try:
                result = kernel32.WaitForSingleObject(handle, 120000)
                if result == 0x00000102:
                    raise RuntimeError("JARVIS kapanmadı.")
            finally:
                kernel32.CloseHandle(handle)


def safe_extract(archive, destination):
    root = destination.resolve()

    with zipfile.ZipFile(archive, "r") as zf:
        for member in zf.infolist():
            target = (destination / member.filename).resolve()

            if target != root and root not in target.parents:
                raise RuntimeError("Güvenli olmayan ZIP dosya yolu.")

        zf.extractall(destination)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pid", required=True, type=int)
    parser.add_argument("--install-dir", required=True)
    parser.add_argument("--archive", required=True)
    args = parser.parse_args()

    install_dir = Path(args.install_dir).resolve()
    archive = Path(args.archive).resolve()

    if not archive.is_file() or not install_dir.is_dir():
        raise RuntimeError("Kurulum veya güncelleme dosyası bulunamadı.")

    wait_for_process(args.pid)

    work = Path(tempfile.mkdtemp(prefix="jarvis-update-"))
    staged = work / "package"
    backup = install_dir.with_name(install_dir.name + ".backup")

    try:
        staged.mkdir()
        safe_extract(archive, staged)

        if not (staged / "JARVIS.exe").is_file():
            raise RuntimeError("JARVIS.exe pakette bulunamadı.")

        if not (staged / "_internal").is_dir():
            raise RuntimeError("_internal klasörü pakette bulunamadı.")

        if backup.exists():
            shutil.rmtree(backup)

        install_dir.rename(backup)

        try:
            shutil.copytree(staged, install_dir)

            old_env = backup / ".env"
            if old_env.is_file():
                shutil.copy2(old_env, install_dir / ".env")

            old_model = backup / "_internal" / "model"
            new_model = install_dir / "_internal" / "model"

            if old_model.is_dir():
                shutil.copytree(
                    old_model,
                    new_model,
                    dirs_exist_ok=True
                )

            if not new_model.is_dir():
                raise RuntimeError("Vosk modeli korunamadı.")

            process = subprocess.Popen(
                [str(install_dir / "JARVIS.exe")],
                cwd=str(install_dir)
            )

            time.sleep(5)

            if process.poll() is not None:
                raise RuntimeError(
                    "Yeni JARVIS başlatılamadı. Eski sürüme dönülüyor."
                )

        except Exception:
            if install_dir.exists():
                shutil.rmtree(install_dir, ignore_errors=True)

            backup.rename(install_dir)
            raise

        shutil.rmtree(backup, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)

        return 0

    except Exception:
        if backup.exists() and not install_dir.exists():
            backup.rename(install_dir)

        shutil.rmtree(work, ignore_errors=True)
        raise


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        log = Path(tempfile.gettempdir()) / "JARVIS-updater-error.txt"
        log.write_text(str(error), encoding="utf-8")
        raise
