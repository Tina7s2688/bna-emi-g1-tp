"""Record the audio guide so every device hears the same two voices.

English: British male (Microsoft Edge "Ryan", via edge-tts). Chinese: Taiwan female "Yating" (built into Windows).
Run on Windows after changing any spoken text:  python make_audio.py   then rebuild the site.
Only text already published on the site is sent to the speech service. Needs Chrome, ffmpeg and `pip install edge-tts`.
"""
import asyncio
import html
import re
import subprocess
import tempfile
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "media" / "audio"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PS = r"""
param($txt,$wav)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media,ContentType=WindowsRuntime]
$s=New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$s.Voice=[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | ? { $_.DisplayName -like '*Yating*' } | Select -First 1
if(-not $s.Voice){ exit 2 }
$op=$s.SynthesizeTextToStreamAsync([IO.File]::ReadAllText($txt,[Text.Encoding]::UTF8))
$m=([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$t=$m.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null,@($op)); $t.Wait()
$in=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($t.Result)
$f=[IO.File]::Create($wav); $in.CopyTo($f); $f.Close()
"""


def key(text: str) -> str:
    """Same hash as hsh() in the page script."""
    h = 5381
    b = text.encode("utf-16-le")
    for i in range(0, len(b), 2):
        h = (h * 33 + b[i] + 256 * b[i + 1]) & 0xFFFFFFFF
    return f"{h:x}"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        t = Path(tmp)
        dom = subprocess.run([CHROME, "--headless=new", "--no-first-run", "--disable-gpu", f"--user-data-dir={t / 'p'}", "--virtual-time-budget=8000",
                              "--dump-dom", (ROOT / "index.html").as_uri()], capture_output=True, timeout=120).stdout.decode("utf-8")
        (t / "y.ps1").write_text(PS, encoding="utf-8")
        keep = set()
        for lang in ("en", "zh"):
            for raw in re.findall(rf'<section[^>]*? data-say-{lang}="([^"]+)"', dom):
                if "${" in raw:  # the template in the page script, not a real section
                    continue
                text = html.unescape(raw)
                name = f"{lang}_{key(text)}.mp3"
                keep.add(name)
                if (OUT / name).exists():
                    continue
                if lang == "en":
                    asyncio.run(edge_tts.Communicate(text, "en-GB-RyanNeural", rate="-5%").save(str(OUT / name)))
                else:
                    (t / "t.txt").write_text(text, encoding="utf-8")
                    subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(t / "y.ps1"),
                                    str(t / "t.txt"), str(t / "o.wav")], check=True)
                    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(t / "o.wav"), "-b:a", "48k", str(OUT / name)], check=True)
                print(name, text[:40])
        stale = [p.name for p in OUT.glob("*.mp3") if p.name not in keep]
        print(f"{len(keep)} recordings in use; no longer used: {stale}")


if __name__ == "__main__":
    main()
