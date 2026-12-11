"""Build or stage a Windows development payload using a verified 1.7.1 base."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'app'))
from build_release import windows_version_resource
from deployment_state import verify_payload
from directory_deploy import inspect_source
from version import VERSION


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def freeze(output):
    from imageio_ffmpeg import get_ffmpeg_exe
    output.mkdir()
    resource = output / 'version.txt'
    resource.write_text(windows_version_resource(VERSION), encoding='utf-8')
    app = ROOT / 'app'
    subprocess.run([
        sys.executable, '-m', 'PyInstaller', '--windowed',
        '--icon', str(app / 'branding/bailong.ico'), '--version-file', str(resource),
        '--onedir', '--name', 'BailongEnhanced', '--distpath', str(output / 'dist'),
        '--workpath', str(output / 'temp'), '--specpath', str(output),
        '--paths', str(app), '--exclude-module', 'imageio_ffmpeg',
        '--add-data', str(app / 'reminder_chimes') + ':reminder_chimes',
        '--add-data', str(app / 'petwait.ps1') + ':.',
        '--add-binary', get_ffmpeg_exe() + ':recording',
        str(app / 'enhanced.py'),
    ], cwd=ROOT, check=True)
    return output / 'dist/BailongEnhanced'


def stage(frozen, base):
    verify_payload(base, '1.7.1')
    base_records = json.loads((base / 'payload-manifest.json').read_text('utf-8'))['files']
    if (frozen / 'payload-manifest.json').exists() or not (frozen / 'BailongEnhanced.exe').is_file():
        raise ValueError('提供尚未合并资源的冻结程序目录')
    for name in base_records:
        target = frozen / name
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(base / name, target)
    files = {
        path.relative_to(frozen).as_posix(): dict(bytes=path.stat().st_size, sha256=digest(path))
        for path in sorted(frozen.rglob('*')) if path.is_file()
    }
    (frozen / 'payload-manifest.json').write_text(
        json.dumps(dict(version=VERSION, files=files), ensure_ascii=False, indent=2), encoding='utf-8')
    inspect_source(frozen, VERSION)


def smoke(frozen):
    with tempfile.TemporaryDirectory(prefix='bailong-typing-smoke-') as state:
        codex = Path(state) / 'codex'
        codex.mkdir()
        env = dict(os.environ, APPDATA=state, LOCALAPPDATA=state, CODEX_HOME=str(codex),
                   BAILONG_ISOLATED='1', QT_QPA_PLATFORM='offscreen')
        subprocess.run([str(frozen / 'BailongEnhanced.exe'), '--smoke-test'],
                       env=env, cwd=frozen, timeout=45, check=True)
        if not (Path(state) / 'BailongEnhanced/runtime.json').is_file():
            raise RuntimeError('程序未写入启动状态')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True, help='现有 1.7.1 版本目录')
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument('--output', type=Path, help='新的构建目录，必须尚未存在')
    target.add_argument('--frozen', type=Path, help='已有的 PyInstaller 程序目录')
    args = parser.parse_args()
    folder = args.frozen.resolve() if args.frozen else freeze(args.output.resolve())
    stage(folder, args.base.resolve())
    smoke(folder)
    print(folder)
