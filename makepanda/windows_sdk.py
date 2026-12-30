"""Fetch the recorded official Windows third-party tools for plain pip builds."""
import os
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from makepanda.windows_openssl import input_archive, stage_openssl

PANDA_TOOLS = (
    "https://www.panda3d.org/download/panda3d-1.10.16/panda3d-1.10.16-tools-win64.zip",
    "c94d346ce486c65a4a251c72360155b7f4f4aa8e6fd702690b7a0aca8ed3616c",
    300183595,
)
PREFIX = "panda3d-1.10.16/thirdparty/"


def ensure_sdk(source):
    source = Path(source).absolute()
    source_root = source.resolve(strict=True)
    target = source / "thirdparty"
    # An existing directory belongs to the developer's source configuration.
    if target.exists():
        return
    with tempfile.TemporaryDirectory(prefix=".panda-sdk-", dir=source) as temporary:
        work = Path(temporary).absolute()
        assert work.resolve().is_relative_to(source_root)
        archive = input_archive(work, PANDA_TOOLS)
        staged = work / "thirdparty"
        staged.mkdir()
        x64 = "win-libs-vc14-x64"
        with zipfile.ZipFile(archive) as packed:
            for member in packed.infolist():
                if not member.filename.startswith(PREFIX):
                    continue
                relative = member.filename[len(PREFIX):]
                if not relative:
                    continue
                path = PurePosixPath(relative)
                if (path.is_absolute() or ".." in path.parts or ":" in relative
                        or "\\" in relative):
                    raise RuntimeError("Unexpected official Panda tools archive path")
                if path.parts[:2] == (x64, "openssl"):
                    continue
                destination = staged.joinpath(*path.parts)
                if member.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                else:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with packed.open(member) as content, destination.open("xb") as output:
                        while chunk := content.read(1024 * 1024):
                            output.write(chunk)
        if not (staged / x64).is_dir():
            raise RuntimeError("Official Panda tools archive lacks x64 libraries")
        stage_openssl(work, staged / x64 / 'openssl')
        assert staged.resolve().is_relative_to(source_root)
        assert target.resolve().is_relative_to(source_root)
        os.replace(staged, target)
