"""Fetch the pinned Apache-2.0 Vosk model from its official distribution."""
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path
MODEL="vosk-model-small-en-us-0.15"
BASE=Path("/opt/jarvis/speech")
try:
    BASE.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/"model.zip"
        with urllib.request.urlopen("https://alphacephei.com/vosk/models/"+MODEL+".zip",timeout=25) as source,path.open("wb") as dest:
            shutil.copyfileobj(source,dest)
        with zipfile.ZipFile(path) as archive:
            if any(not (BASE/member.filename).resolve().is_relative_to(BASE.resolve()) for member in archive.infolist()):
                raise ValueError("Unexpected archive path")
            archive.extractall(BASE)
    if not (BASE/MODEL/"am"/"final.mdl").is_file():raise ValueError("Model missing acoustic data")
    print("Voice model installed:",MODEL)
except Exception:
    print("Voice model download unavailable; browser speech fallback remains enabled.")
