"""Prepare release resources on Windows, using only this checkout's version and icon."""
from pathlib import Path
import ast
import sys
import os
from PIL import Image

root = Path(__file__).resolve().parent
os.chdir(root)
if sys.platform != 'win32' or sys.maxsize < 2**32:
    raise SystemExit('Build with 64-bit Python on Windows.')
for tool in ('ffmpeg.exe', 'ffprobe.exe'):
    if not (root / 'bin' / tool).is_file():
        raise SystemExit(f'Missing bin/{tool}')
app = {}
for node in ast.parse(Path('main.py').read_text(encoding='utf8')).body:
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        if node.targets[0].id in {'APP_VERSION', 'APP_NAME', 'APP_BUNDLE_ID'}:
            app[node.targets[0].id] = ast.literal_eval(node.value)
name = app['APP_NAME']
version = app['APP_VERSION']
quad = tuple(map(int, version.split('.'))) + (0,)
assert len(quad) == 4
# Keep the approved multi-resolution artwork, including its small-size variants.
source = root / 'assets' / 'app_icon_source.ico'
with Image.open(source) as im:
    if im.format != 'ICO' or not all((s, s) in im.ico.sizes() for s in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)):
        raise SystemExit('Incomplete Windows icon. Check assets/app_icon_source.ico.')
    for size in im.ico.sizes():
        im.ico.getimage(size).load()
(root / 'assets' / 'app.ico').write_bytes(source.read_bytes())
strings = {
    'FileDescription': name, 'ProductName': name,
    'FileVersion': version, 'ProductVersion': version,
    'InternalName': app['APP_BUNDLE_ID'], 'OriginalFilename': name + '.exe',
}
entries = ',\n'.join(f'        StringStruct({k!r}, {v!r})' for k, v in strings.items())
Path('assets/version.txt').write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={quad}, prodvers={quad}, mask=0x3f, flags=0,
                    OS=0x40004, fileType=1, subtype=0, date=(0,0)),
  kids=[StringFileInfo([StringTable('080404B0', [
{entries}
  ])]), VarFileInfo([VarStruct('Translation', [2052, 1200])])])
""", encoding='utf8')
