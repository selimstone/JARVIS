from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'dist' / 'JARVIS'
OUTPUT = ROOT / 'dist' / 'JARVIS-update.zip'

if not (SOURCE / 'JARVIS.exe').is_file():
    raise SystemExit('HATA: dist/JARVIS/JARVIS.exe bulunamadi.')

with zipfile.ZipFile(OUTPUT, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for file in SOURCE.rglob('*'):
        if not file.is_file():
            continue
        relative = file.relative_to(SOURCE)
        parts = relative.parts
        if relative.name.lower() == '.env':
            continue
        if len(parts) >= 2 and parts[0] == '_internal' and parts[1] == 'model':
            continue
        archive.write(file, relative.as_posix())

print(f'Guncelleme paketi hazir: {OUTPUT}')
