"""Bounded microphone transcription, and deterministic server-side command routing."""
import importlib.util
import io
import json
import os
import re
import threading
import wave
from pathlib import Path

RATE=16000
MAX_SECONDS=10
MAX_WAV_BYTES=RATE*2*MAX_SECONDS+4096
_LOCK=threading.Lock()
_MODEL=None

PAGES={
    "home":"landing","homepage":"landing","landing page":"landing",
    "dashboard":"dashboard","command center":"dashboard","security dashboard":"dashboard",
    "agent lab":"agent","agent simulator":"agent","sentinel":"sentinel","audit history":"sentinel","audit log":"sentinel",
    "threat lab":"threat","scenario tests":"threat","reports":"reports","intelligence reports":"reports",
    "approvals":"approvals","human approvals":"approvals","approval center":"approvals",
    "permissions":"policy","permission governance":"policy","public security feeds":"feeds","security feeds":"feeds","feeds":"feeds","bioshield":"bioshield","bio shield":"bioshield","biometric security":"bioshield","device shield":"deviceshield","device security":"deviceshield","otp shield":"otpshield",
}
EXPLANATIONS={
    "risk":"Risk is a heuristic score from zero to one hundred. Low is zero to twenty-nine; medium is thirty to fifty-nine; high is sixty to seventy-nine; critical is eighty to one hundred. It is not an attack probability.",
    "injection":"Prompt injection is when untrusted text tries to change an agent's instructions or cause an unintended action. JARVIS assesses defensive indicators and validates the proposed action separately.",
    "permissions":"Agent profiles have fixed server-side capability limits. Permissions can be narrowed, not expanded beyond the profile ceiling. Restricted resources remain prohibited.",
    "decisions":"Allow permits a mock action, block denies it, and review holds it for a human decision. Unclear or conflicting requests may need clarification.",
    "tests":"Threat Lab measures the outcomes of predefined benign and synthetic validation fixtures. These are regression results, not real-world classifier accuracy.",
    "project":"JARVIS is a controlled AI-agent security framework. It assesses proposed instructions, enforces permissions on the backend, scores risk and maintains an audit trail.",
}
HELP="I can open workspaces, read your security status, explain policy and risk, prepare a fictional assessment, search audit history, run tests or pause and resume the simulated agent. Try saying 'Open Agent Lab' or 'Security status'."

def route_command(raw):
    text=re.sub(r"^(?:hey\s+)?jarvis\b[,:]?\s*","",raw.strip(),flags=re.I)
    value=re.sub(r"[?.!]+$","",text.lower()).strip()
    nav=re.sub(r"^(?:please\s+)?(?:open|show me|show|go to|take me to|navigate to|switch to)\s+(?:the\s+)?","",value)
    if nav in PAGES:return {"kind":"navigate","page":PAGES[nav]}
    if re.fullmatch(r"(?:emergency(?: lock| protection)?|lost (?:my )?phone|(?:lock|secure)(?: my| the)? phone)",value):return {"kind":"navigate","page":"otpshield"}
    if re.fullmatch(r"(?:check|scan|sync|show)(?: my| the)? (?:phone|device|device security|phone security)",value):return {"kind":"navigate","page":"deviceshield"}
    if re.fullmatch(r"(?:please )?(?:submit|run|start) (?:the |current )?assessment",value):return {"kind":"submit"}
    search=re.match(r"^search (?:the )?(?:audit|sentinel|interactions)(?: history| log)? (?:for )?(.+)$",text,re.I)
    if search:return {"kind":"audit","query":search[1].strip()[:200]}
    filtered=re.fullmatch(r"show (?:the )?(blocked|allowed|review) (?:interactions|actions|events)",value)
    if filtered:return {"kind":"audit","query":"","decision":{"blocked":"BLOCK","allowed":"ALLOW","review":"REVIEW"}[filtered[1]]}
    if re.fullmatch(r"(?:please )?(?:run|start|execute) (?:the )?(?:regression suite|scenario tests|scenarios|tests|threat lab tests)",value):return {"kind":"report"}
    if re.fullmatch(r"(?:please )?(pause|resume) (?:the )?agent",value):return {"kind":"pause","paused":value.replace("please ","").startswith("pause")}
    if re.fullmatch(r"sync now|refresh(?: dashboard| data| status)?",value):return {"kind":"refresh"}
    if re.fullmatch(r"(?:what is |what's |show |tell me )?(?:my |the |current )?(?:security status|system status|backend status|status|security health)",value) or re.fullmatch(r"(?:how many|what is the number of) (?:interactions|threats|blocked actions|pending approvals)(?: are there)?",value):return {"kind":"status"}
    if re.fullmatch(r"(?:show |explain |read |what was |what is )?(?:the |my )?(?:latest|last|recent) (?:assessment|interaction|decision|result)",value):return {"kind":"latest"}
    draft=re.match(r"^(?:prepare|draft|assess|check)\s+(?:(?:an? |this )?(?:instruction|task)[:\s]+)?(.+)$",text,re.I|re.S)
    if draft and draft[1].strip():return {"kind":"draft","text":draft[1].strip()[:2000]}
    patterns=[("risk",r"risk score|risk scoring|risk band"),("injection",r"prompt injection|malicious instruction"),("permissions",r"permission|unauthori[sz]ed|least privilege"),("decisions",r"human approval|review|allow|block"),("tests",r"dataset|accuracy|false positive|false negative|regression|detection rate"),("project",r"what is jarvis|what are you|how (?:does|do) (?:jarvis|you|this) work|what does (?:this|jarvis) do")]
    for topic,pattern in patterns:
        if re.search(pattern,value):return {"kind":"explain","topic":topic}
    return {"kind":"help"}

def model_path():
    return Path(os.getenv("JARVIS_VOSK_MODEL","/opt/jarvis/speech/vosk-model-small-en-us-0.15"))

def configured():
    return (model_path()/"am"/"final.mdl").is_file() and importlib.util.find_spec("vosk") is not None

def validate_wav(raw):
    if not raw or len(raw)>MAX_WAV_BYTES:raise ValueError("Audio exceeds the ten-second limit.")
    try:
        with wave.open(io.BytesIO(raw),"rb") as stream:
            if (stream.getnchannels(),stream.getsampwidth(),stream.getframerate(),stream.getcomptype())!=(1,2,RATE,"NONE"):
                raise ValueError("Expected 16 kHz mono 16-bit PCM WAV.")
            frames=stream.getnframes()
            if frames<1600 or frames>RATE*MAX_SECONDS:raise ValueError("Record between 0.1 and 10 seconds.")
            pcm=stream.readframes(frames)
            if len(pcm)!=frames*2:raise ValueError("Incomplete audio.")
            return pcm
    except (wave.Error,EOFError,TypeError) as e:
        raise ValueError("Invalid WAV audio.") from e

class VoiceUnavailable(Exception):pass
class VoiceBusy(Exception):pass

def transcribe(pcm):
    global _MODEL
    if not configured():raise VoiceUnavailable()
    if not _LOCK.acquire(blocking=False):raise VoiceBusy()
    try:
        from vosk import Model,KaldiRecognizer,SetLogLevel
        SetLogLevel(-1)
        if _MODEL is None:_MODEL=Model(str(model_path()))
        decoder=KaldiRecognizer(_MODEL,RATE)
        chunks=[]
        for index in range(0,len(pcm),8000):
            if decoder.AcceptWaveform(pcm[index:index+8000]):
                chunks.append(json.loads(decoder.Result()).get("text",""))
        chunks.append(json.loads(decoder.FinalResult()).get("text",""))
        return " ".join(s for s in chunks if s).strip()[:2200]
    except Exception as e:
        raise VoiceUnavailable() from e
    finally:_LOCK.release()
