"""ffmpeg·ffprobe로 하는 작은 일들 - 여러 단계가 같은 명령을 따로 들고 있던 것을 모았다."""
from __future__ import annotations
import subprocess
import tempfile
from pathlib import Path

SPEECH_SR = 16000  # 전사(Scribe)·음향 분석이 쓰는 모노 표본율


def extract_mono_wav(src: Path, dest: Path, sr: int = SPEECH_SR) -> None:
    """첫 오디오 스트림을 모노 16bit WAV로. -v error: 배너·진행률 없이 에러 문구만 stderr로 남긴다 -
    10-06: stderr를 버리던 곳은 실패해도 "exit status 183"만 남고 원인(Invalid data found)을 알 수 없었다."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(sr),
                    "-c:a", "pcm_s16le", str(dest)], check=True, stdout=subprocess.DEVNULL)


def load_mono(src: Path, sr: int = SPEECH_SR):
    """(파형, 표본율). librosa는 mp4/aac 컨테이너를 직접 못 열어서(LibsndfileError: Format not recognised)
    WAV로 뽑은 뒤 읽는다."""
    import librosa
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        extract_mono_wav(src, wav, sr)
        return librosa.load(str(wav), sr=sr, mono=True)


def probe_duration(path: Path, default: float | None = None) -> float:
    """파일 길이(초). 읽지 못하면 default, default가 없으면 예외."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        if default is None:
            raise RuntimeError(f"영상 길이를 읽지 못했습니다: {path.name} ({r.stderr.strip()[-200:]})")
        return default


def write_concat_list(paths: list[Path], dest: Path) -> Path:
    """ffmpeg concat demuxer 목록 파일. 작은따옴표가 든 이름(sanitize_project_name이 허용한다)도 깨지지
    않게 `'\\''`로 이스케이프한다 - 예전엔 "Mom's talk" 같은 폴더면 이어붙이기가 실패했다."""
    dest.write_text("".join("file '" + str(p).replace("'", "'\\''") + "'\n" for p in paths))
    return dest
