"""Runtime compatibility patches for local backend environment."""

import pathlib
import shutil

try:
    import torchaudio  # type: ignore

    if not hasattr(torchaudio, "list_audio_backends"):
        torchaudio.list_audio_backends = lambda: ["soundfile"]  # type: ignore[attr-defined]
    if not hasattr(torchaudio, "set_audio_backend"):
        torchaudio.set_audio_backend = lambda _backend: None  # type: ignore[attr-defined]
    if not hasattr(torchaudio, "get_audio_backend"):
        torchaudio.get_audio_backend = lambda: "soundfile"  # type: ignore[attr-defined]
except Exception:
    pass

try:
    _original_symlink_to = pathlib.Path.symlink_to

    def _safe_symlink_to(self: pathlib.Path, target, target_is_directory=False):
        try:
            return _original_symlink_to(self, target, target_is_directory=target_is_directory)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise

            source = pathlib.Path(target)
            try:
                if self.is_symlink() or self.exists():
                    self.unlink()
            except FileNotFoundError:
                pass

            if source.is_dir():
                shutil.copytree(source, self, dirs_exist_ok=True)
            else:
                shutil.copy2(source, self)

    pathlib.Path.symlink_to = _safe_symlink_to  # type: ignore[assignment]
except Exception:
    pass
