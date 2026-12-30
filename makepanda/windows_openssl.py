"""Build the pinned OpenSSL runtime for Windows source wheels."""

import base64
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path
from urllib.request import urlopen


OPENSSL = (
    'https://github.com/openssl/openssl/releases/download/openssl-3.5.9/openssl-3.5.9.tar.gz',
    '603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a',
    53279637,
)
PERL = (
    'https://github.com/StrawberryPerl/Perl-Dist-Strawberry/releases/download/SP_54221_64bit/'
    'strawberry-perl-5.42.2.1-64bit-portable.zip',
    'e37c541bb6c4f1c0187bf8ba22b19ce9ead87f6bd1e68c05e7fc4eb2c10a4183c3'
    'ee732bf1b26071939f525861fae62b6bef04100b31504ab50fffe7526f84e3',
    304301401,
)
NASM = (
    'https://www.nasm.us/pub/nasm/releasebuilds/3.01/win64/nasm-3.01-win64.zip',
    '771c238ddb17c98d5736ccaba4ade1d1601d896f09e588489cb43a4f6381bc0ae14d1'
    '869f5316fe94f847f54867e65cf12665529b1e7ad88e5e7d3e162719a4f',
    594502,
)

JOM = (
    'https://ftp.fau.de/qtproject/official_releases/jom/jom_1_1_7.zip',
    'f48ffee06d10012100adf7bf89059a5fee17d97a7f7cb25d0e216be939c366f260'
    '14688107d9ed4ce43845a2bea2601d22813df462358c87449723e297f14677',
    1791903,
)


def input_archive(work, specification):
    url, digest, size = specification
    name = url.rsplit('/', 1)[-1]
    cache = os.environ.get('PANDA3D_WINDOWS_SDK_INPUTS')
    path = Path(cache) / name if cache else work / name
    if not path.is_file():
        path = work / name
        downloaded = 0
        with urlopen(url, timeout=120) as response, path.open('xb') as output:
            while chunk := response.read(1024 * 1024):
                downloaded += len(chunk)
                if downloaded > size:
                    raise RuntimeError(f'{name} exceeds its recorded size')
                output.write(chunk)
    algorithm = 'sha256' if len(digest) == 64 else 'sha512'
    with path.open('rb') as archive:
        if path.stat().st_size != size or hashlib.file_digest(archive, algorithm).hexdigest() != digest:
            raise RuntimeError(f'{name} does not match the recorded size and {algorithm}')
    return path


def msvc_environment():
    environment = os.environ.copy()
    if environment.get('VSCMD_ARG_TGT_ARCH') in {'x64', 'amd64'} and shutil.which('nmake.exe'):
        return environment
    program_files = Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'))
    vswhere = program_files / 'Microsoft Visual Studio/Installer/vswhere.exe'
    installation = subprocess.check_output(
        [str(vswhere), '-latest', '-products', '*', '-requires', 'Microsoft.VisualStudio.Component.VC.Tools.x86.x64',
         '-property', 'installationPath'], text=True, timeout=30,
    ).strip()
    if not installation:
        raise RuntimeError('Visual Studio with the x64 C++ toolchain is required to build OpenSSL')
    dev_shell = Path(installation) / 'Common7/Tools/Launch-VsDevShell.ps1'
    powershell = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    script_path = str(dev_shell).replace("'", "''")
    script = f"""
$ErrorActionPreference = 'Stop'
& '{script_path}' -SkipAutomaticLocation -Arch amd64 -HostArch amd64 *> $null
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$variables = @{{}}
Get-ChildItem Env: | ForEach-Object {{ $variables[$_.Name] = $_.Value }}
ConvertTo-Json -Compress -InputObject $variables
"""
    encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    output = subprocess.check_output(
        [str(powershell), '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
        encoding='utf-8-sig', timeout=90,
    )
    environment.update((key.upper(), value) for key, value in json.loads(output).items())
    return environment


def stage_openssl(work, destination):
    with tarfile.open(input_archive(work, OPENSSL), 'r:gz') as archive:
        archive.extractall(work, filter='data')
    source = work / 'openssl-3.5.9'
    with zipfile.ZipFile(input_archive(work, PERL)) as archive:
        archive.extractall(work / 'perl-native')
    perl = work / 'perl-native/perl/bin/perl.exe'
    with zipfile.ZipFile(input_archive(work, NASM)) as archive:
        archive.extractall(work / 'nasm-native')
    nasm = next((work / 'nasm-native').rglob('nasm.exe'))
    with zipfile.ZipFile(input_archive(work, JOM)) as archive:
        archive.extractall(work / 'jom-native')
    jom = work / 'jom-native/jom.exe'
    environment = msvc_environment()
    environment['PATH'] = os.pathsep.join((str(perl.parent), str(nasm.parent), environment['PATH']))
    environment['LC_ALL'] = 'C'
    temporary = work / 'temp'
    temporary.mkdir()
    environment['TEMP'] = environment['TMP'] = str(temporary)
    # OpenSSL enables a shared compiler PDB for its static library objects.
    environment['_CL_'] = (environment.get('_CL_', '') + ' /FS').strip()
    jobs = min(8, os.cpu_count() or 1)
    subprocess.check_call(
        [str(perl), 'Configure', 'VC-WIN64A', 'no-shared', 'no-tests', 'no-makedepend'],
        cwd=source, env=environment,
    )
    print('Building OpenSSL 3.5.9 with the MSVC x64 toolchain', flush=True)
    subprocess.check_call([str(jom), '/J', str(jobs), 'build_libs'], cwd=source, env=environment)
    shutil.copytree(source / 'include/openssl', destination / 'include/openssl')
    shutil.copy2(source / 'LICENSE.txt', destination / 'LICENSE-OpenSSL.txt')
    libraries = destination / 'lib'
    libraries.mkdir()
    for name in ('libssl.lib', 'libcrypto.lib'):
        shutil.copy2(source / name, libraries / name)
