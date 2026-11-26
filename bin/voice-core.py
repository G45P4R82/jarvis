#!/usr/bin/env python3
"""
voice-core: biblioteca compartilhada para ditado/pergunta por voz.

Uso típico:
    from voice_core import load_config, Recorder, Transcriber, type_text, speak, ask_llm
"""
from __future__ import annotations

import io
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib  # py3.11+
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.toml"
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Adiciona o root do projeto ao path pra importar `tools.*` e `homelab.*`
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)


def log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, file=sys.stderr, flush=True)
    try:
        with open(LOG_DIR / "voice.log", "a") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_config() -> dict:
    with open(CONFIG_PATH, "rb") as f:
        return tomllib.load(f)


def notify(summary: str, body: str = "", urgency: str = "normal", icon: str = "audio-input-microphone") -> None:
    if not shutil.which("notify-send"):
        return
    try:
        subprocess.run(
            ["notify-send", "-u", urgency, "-i", icon, "-a", "voice", summary, body],
            check=False,
            timeout=3,
        )
    except Exception:
        pass


def beep(freq: int = 800, dur_ms: int = 80) -> None:
    """Beep curto via paplay/aplay/sox. Silencioso se nada disponível."""
    # Preferimos gerar com ffmpeg -> aplay se disponível, mas um simples 'echo -e \a' já basta como fallback.
    try:
        if shutil.which("play"):  # sox
            subprocess.run(
                ["play", "-nq", "-t", "alsa", "synth", f"{dur_ms/1000}", "sine", str(freq)],
                check=False,
                stderr=subprocess.DEVNULL,
                timeout=2,
            )
            return
    except Exception:
        pass
    try:
        sys.stdout.write("\a")
        sys.stdout.flush()
    except Exception:
        pass


# ------------------------- ÁUDIO / GRAVAÇÃO -------------------------

@dataclass
class RecordResult:
    wav_bytes: bytes
    duration_s: float
    samplerate: int


class Recorder:
    def __init__(self, cfg: dict):
        import sounddevice as sd  # import tardio pra dar erro claro só quando usar
        import numpy as np
        self.sd = sd
        self.np = np
        self.cfg = cfg["audio"]
        self.samplerate = int(self.cfg["samplerate"])
        self.channels = int(self.cfg["channels"])
        self.silence_rms = float(self.cfg["silence_rms"])
        self.auto_stop_silence_s = float(self.cfg["auto_stop_silence_s"])
        self.max_record_s = float(self.cfg["max_record_s"])
        # VAD avançado
        self.vad_calibration_s = float(self.cfg.get("vad_calibration_s", 0.4))
        self.vad_noise_margin = float(self.cfg.get("vad_noise_margin", 2.5))  # threshold = noise * margin
        self.vad_min_voice_s = float(self.cfg.get("vad_min_voice_s", 0.25))   # voz contínua mínima pra "iniciar"
        self.vad_silence_hangover_s = float(self.cfg.get("vad_silence_hangover_s", 0.8))  # silêncio após voz
        self.vad_max_wait_voice_s = float(self.cfg.get("vad_max_wait_voice_s", 15.0))  # espera antes de desistir
        self.device = self._resolve_device(self.cfg.get("input_device_name", ""))
        log(f"Recorder: device={self.device} samplerate={self.samplerate}")

    def _resolve_device(self, name_fragment: str):
        if not name_fragment:
            return None
        name_fragment = name_fragment.lower()
        for idx, dev in enumerate(self.sd.query_devices()):
            if dev.get("max_input_channels", 0) > 0 and name_fragment in dev.get("name", "").lower():
                log(f"Mic encontrado idx={idx} name={dev['name']}")
                return idx
        log(f"AVISO: mic '{name_fragment}' não encontrado, usando default do sistema")
        return None

    @staticmethod
    def _rms(block_i16) -> float:
        import numpy as np
        f = block_i16.astype(np.float32) / 32768.0
        return float(np.sqrt(np.mean(f ** 2)) + 1e-12)

    def record_toggle(self, stop_flag_path: Path, on_level=None) -> RecordResult:
        """
        Modo clássico: grava até stop_flag ou silêncio prolongado (threshold fixo).
        on_level(rms_float_0_1): callback opcional para visualização de nível.
        """
        import numpy as np
        blocksize = int(self.samplerate * 0.05)  # 50ms
        frames: list[np.ndarray] = []
        start = time.time()
        last_voice = start

        def callback(indata, nframes, time_info, status):
            frames.append(indata.copy())

        with self.sd.InputStream(
            samplerate=self.samplerate, channels=self.channels, dtype="int16",
            blocksize=blocksize, device=self.device, callback=callback,
        ):
            while True:
                time.sleep(0.05)
                now = time.time()
                if stop_flag_path.exists():
                    log("Stop flag detectada, parando.")
                    break
                if now - start > self.max_record_s:
                    log("Max record atingido.")
                    break
                if frames:
                    rms = self._rms(frames[-1])
                    if on_level:
                        try:
                            on_level(min(1.0, rms * 10))
                        except Exception:
                            pass
                    if rms > self.silence_rms:
                        last_voice = now
                    elif now - last_voice > self.auto_stop_silence_s and (now - start) > 1.0:
                        log(f"Silêncio por {self.auto_stop_silence_s}s, parando.")
                        break

        return self._pack(frames)

    def record_vad(self, stop_flag_path: Path, on_level=None, on_state=None) -> RecordResult:
        """
        VAD inteligente para modo streaming:
          1. Calibra ruído ambiente por vad_calibration_s.
          2. Espera voz (RMS > threshold) por pelo menos vad_min_voice_s.
          3. Grava até vad_silence_hangover_s de silêncio.
        on_state("calibrando"|"aguardando"|"gravando"|"finalizando"): callback de status.
        Retorna RecordResult vazio se não detectou voz em vad_max_wait_voice_s.
        """
        import numpy as np
        blocksize = int(self.samplerate * 0.05)  # 50ms
        all_frames: list[np.ndarray] = []
        calib_frames: list[float] = []
        start = time.time()

        def callback(indata, nframes, time_info, status):
            all_frames.append(indata.copy())

        state = "calibrando"
        if on_state: on_state(state)

        voice_run_s = 0.0      # tempo contínuo acima do threshold antes de "iniciar"
        voice_started_at = None
        last_voice_at = None
        threshold = self.silence_rms  # fallback

        with self.sd.InputStream(
            samplerate=self.samplerate, channels=self.channels, dtype="int16",
            blocksize=blocksize, device=self.device, callback=callback,
        ):
            calib_until = start + self.vad_calibration_s
            while True:
                time.sleep(0.03)
                now = time.time()
                if stop_flag_path.exists():
                    log("VAD: stop flag.")
                    break

                if not all_frames:
                    continue
                rms = self._rms(all_frames[-1])
                if on_level:
                    try: on_level(min(1.0, rms * 10))
                    except Exception: pass

                # Fase 1: calibração
                if state == "calibrando":
                    calib_frames.append(rms)
                    if now >= calib_until:
                        noise = sorted(calib_frames)[len(calib_frames) // 2]  # mediana
                        threshold = max(self.silence_rms, noise * self.vad_noise_margin)
                        log(f"VAD: ruído={noise:.4f} threshold={threshold:.4f}")
                        # descarta frames de calibração do áudio final
                        all_frames.clear()
                        state = "aguardando"
                        if on_state: on_state(state)
                    continue

                # Fase 2: aguardando início de voz
                if state == "aguardando":
                    if rms > threshold:
                        voice_run_s += 0.05
                        if voice_run_s >= self.vad_min_voice_s:
                            state = "gravando"
                            voice_started_at = now
                            last_voice_at = now
                            log(f"VAD: voz detectada após {now - calib_until:.2f}s")
                            if on_state: on_state(state)
                    else:
                        voice_run_s = 0.0
                        # abandono: muito tempo sem nada
                        if now - calib_until > self.vad_max_wait_voice_s:
                            log("VAD: timeout aguardando voz.")
                            return RecordResult(wav_bytes=b"", duration_s=0.0, samplerate=self.samplerate)
                    continue

                # Fase 3: gravando (já detectou voz)
                if state == "gravando":
                    if rms > threshold:
                        last_voice_at = now
                    elif now - last_voice_at > self.vad_silence_hangover_s:
                        log(f"VAD: silêncio hangover {self.vad_silence_hangover_s}s, parando.")
                        state = "finalizando"
                        if on_state: on_state(state)
                        break
                    if now - voice_started_at > self.max_record_s:
                        log("VAD: max_record atingido.")
                        break

        return self._pack(all_frames)

    def _pack(self, frames) -> RecordResult:
        import numpy as np
        if not frames:
            return RecordResult(wav_bytes=b"", duration_s=0.0, samplerate=self.samplerate)
        audio = np.concatenate(frames, axis=0)
        duration = len(audio) / self.samplerate
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)
            wf.setframerate(self.samplerate)
            wf.writeframes(audio.tobytes())
        return RecordResult(wav_bytes=buf.getvalue(), duration_s=duration, samplerate=self.samplerate)


# ------------------------- STT -------------------------

class Transcriber:
    _instance = None

    def __init__(self, cfg: dict):
        from faster_whisper import WhisperModel
        w = cfg["whisper"]
        log(f"Carregando Whisper ({w['model_size']}, {w['compute_type']})...")
        t0 = time.time()
        self.model = WhisperModel(
            w["model_size"],
            device="cpu",
            compute_type=w["compute_type"],
            download_root=w.get("model_dir") or None,
            cpu_threads=int(w.get("cpu_threads", 4)),
        )
        self.language = w.get("language", "pt")
        log(f"Whisper carregado em {time.time() - t0:.1f}s")

    def transcribe(self, wav_bytes: bytes) -> str:
        if not wav_bytes:
            return ""
        # faster-whisper aceita file-like
        buf = io.BytesIO(wav_bytes)
        segments, info = self.model.transcribe(
            buf,
            language=self.language,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=300),
            beam_size=1,
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        return text


# ------------------------- SAÍDA DE TEXTO -------------------------

def _wtype_available() -> bool:
    return shutil.which("wtype") is not None


def _wl_copy_available() -> bool:
    return shutil.which("wl-copy") is not None


def type_text(text: str, mode: str = "wtype") -> str:
    """
    Retorna uma string descrevendo o que aconteceu.
    """
    if not text:
        return "nada a digitar"

    did_type = False
    did_copy = False
    errs = []

    if mode in ("wtype", "both"):
        if _wtype_available():
            try:
                subprocess.run(["wtype", "--", text], check=True, timeout=30)
                did_type = True
            except Exception as e:
                errs.append(f"wtype falhou: {e}")
        else:
            errs.append("wtype não instalado")

    if mode in ("clipboard", "both") or (mode == "wtype" and not did_type):
        if _wl_copy_available():
            try:
                p = subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE)
                p.communicate(input=text.encode("utf-8"), timeout=5)
                did_copy = True
            except Exception as e:
                errs.append(f"wl-copy falhou: {e}")
        else:
            errs.append("wl-copy não instalado")

    tags = []
    if did_type:
        tags.append("digitado")
    if did_copy:
        tags.append("📋 clipboard")
    if not tags:
        tags.append("FALHOU")
    return ", ".join(tags) + (f" ({'; '.join(errs)})" if errs and not did_type else "")


# ------------------------- TTS -------------------------

def speak(text: str, cfg: dict) -> None:
    """
    Gera áudio com piper para arquivo temporário e toca com aplay.
    Mais robusto em threads do que pipe encadeado.
    """
    t = cfg.get("tts", {})
    if not t.get("enabled"):
        log("TTS desabilitado na config.")
        return
    if not text.strip():
        return
    piper = t["piper_bin"]
    piper_args = t.get("piper_args", [])  # ex.: ["-m", "piper"] para rodar módulo
    voice = t["voice_model"]
    if not Path(piper).exists():
        log(f"TTS: binário piper ausente: {piper}")
        return
    if not Path(voice).exists():
        log(f"TTS: voz ausente: {voice}")
        return

    import tempfile
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            wav_path = tmp.name

        cmd = [piper, *piper_args, "--model", voice, "--output_file", wav_path]
        log(f"TTS: gerando WAV ({len(text)} chars) em {wav_path}")
        gen = subprocess.run(
            cmd,
            input=text.encode("utf-8"),
            capture_output=True,
            timeout=120,
        )
        if gen.returncode != 0:
            log(f"TTS piper falhou (rc={gen.returncode}): {gen.stderr.decode(errors='ignore')[:300]}")
            return
        if not Path(wav_path).exists() or Path(wav_path).stat().st_size < 100:
            log(f"TTS: WAV vazio em {wav_path}")
            return

        log(f"TTS: tocando {Path(wav_path).stat().st_size} bytes")
        play = subprocess.run(
            ["aplay", "-q", wav_path],
            capture_output=True,
            timeout=120,
        )
        if play.returncode != 0:
            log(f"TTS aplay falhou: {play.stderr.decode(errors='ignore')[:300]}")
        else:
            log("TTS: reprodução concluída.")
    except subprocess.TimeoutExpired as e:
        log(f"TTS timeout: {e}")
    except Exception as e:
        log(f"TTS exceção: {e}")
    finally:
        try:
            Path(wav_path).unlink(missing_ok=True)
        except Exception:
            pass


# ------------------------- LLM -------------------------

def _read_opencode_config(path: str) -> dict:
    # opencode.json pode ter comentários e controles; json5 é permissivo.
    try:
        import json5  # type: ignore
        return json5.loads(Path(path).read_text())
    except ModuleNotFoundError:
        import re
        text = Path(path).read_text()
        text = re.sub(r"//.*", "", text)
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        return json.loads(text)


def _resolve_llm_creds(llm: dict, provider_name: str) -> tuple[str, str]:
    """
    Resolve (api_key, base_url) seguindo ordem:
      1. llm.api_key / llm.base_url do config.toml
      2. Env var (OPENAI_API_KEY / ANTHROPIC_API_KEY)
      3. Fallback: ler opencode_config se definido
    Levanta RuntimeError se nada encontrar.
    """
    # 1. explicit em config.toml
    api_key = llm.get("api_key", "").strip() or None
    base_url = llm.get("base_url", "").strip() or None

    # 2. env vars
    if not api_key:
        env_name = {
            "openai": "OPENAI_API_KEY",
            "openai_azure": "AZURE_OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "anthropic_azure": "AZURE_ANTHROPIC_API_KEY",
        }.get(provider_name)
        if env_name:
            api_key = os.environ.get(env_name)

    # 3. opencode config
    if not api_key and llm.get("opencode_config"):
        oc_path = os.path.expanduser(llm["opencode_config"])
        if Path(oc_path).exists():
            oc = _read_opencode_config(oc_path)
            sdk = "anthropic" if "anthropic" in provider_name else "openai"
            try:
                opts = oc["provider"][sdk]["options"]
                model_name = llm["model"]
                model_opts = oc["provider"][sdk].get("models", {}).get(model_name, {}).get("options", {})
                api_key = api_key or model_opts.get("apiKey") or opts.get("apiKey")
                base_url = base_url or model_opts.get("baseURL") or opts.get("baseURL")
            except KeyError:
                pass

    if not api_key:
        raise RuntimeError(
            f"LLM: nenhuma credencial encontrada para '{provider_name}'. "
            f"Defina via env var, config.toml:llm.api_key, ou llm.opencode_config."
        )
    return api_key, base_url


def ask_llm(prompt: str, cfg: dict, history: list | None = None,
            tools_enabled: bool | None = None,
            on_tool_start=None, on_tool_end=None,
            extra_system: str = "") -> str:
    """
    history: lista de dicts [{'role': 'user'|'assistant', 'content': str}, ...]
    tools_enabled: None = usa cfg[tools][enabled]
    on_tool_start(name, args), on_tool_end(name, result_dict): callbacks pra GUI
    extra_system: texto extra pra adicionar ao system prompt (ex.: contexto do homelab)
    """
    llm = cfg["llm"]
    provider = llm["provider"]
    history = history or []
    api_key, base_url = _resolve_llm_creds(llm, provider)

    # Tools?
    if tools_enabled is None:
        tools_enabled = cfg.get("tools", {}).get("enabled", False)
    tool_specs = []
    if tools_enabled:
        try:
            from tools import registry as _tr, runner as _trn  # type: ignore
            _tr.load_all()
            tool_specs = _tr.to_openai_tools()
        except Exception as e:
            log(f"Tools disabled (import erro): {e}")
            tools_enabled = False

    system_prompt = llm["system_prompt"]

    # Auto-inject briefing do homelab se habilitado e disponível
    if tools_enabled and cfg.get("tools", {}).get("inject_homelab_context", True):
        try:
            from homelab.context_builder import build_briefing, build_routines_hint  # type: ignore
            briefing = build_briefing()
            if briefing:
                system_prompt += "\n\n" + briefing
            routines = build_routines_hint()
            if routines:
                system_prompt += "\n\n" + routines
        except Exception as e:
            log(f"context_builder skip: {e}")

    if extra_system:
        system_prompt = system_prompt + "\n\n" + extra_system

    # --------- Anthropic (ambos) — por enquanto SEM tools ---------
    if provider.startswith("anthropic"):
        from anthropic import Anthropic
        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        client = Anthropic(**kwargs)
        msgs = list(history) + [{"role": "user", "content": prompt}]
        resp = client.messages.create(
            model=llm["model"],
            max_tokens=int(llm.get("max_tokens", 400)),
            system=system_prompt,
            messages=msgs,
        )
        parts = [b.text for b in resp.content if getattr(b, "type", "") == "text"]
        return "\n".join(parts).strip()

    # --------- OpenAI / Azure OpenAI (com suporte a tools) ---------
    elif provider.startswith("openai"):
        import urllib.request
        import urllib.error
        if not base_url:
            base_url = "https://api.openai.com/v1"
        url = base_url.rstrip("/") + "/chat/completions"
        msgs: list[dict] = [{"role": "system", "content": system_prompt}]
        msgs.extend(history)
        msgs.append({"role": "user", "content": prompt})

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        if provider == "openai_azure":
            headers["api-key"] = api_key

        max_steps = int(cfg.get("tools", {}).get("max_steps", 5))
        from tools import runner as _trn  # type: ignore

        for step in range(max_steps + 1):
            payload = {
                "model": llm["model"],
                "messages": msgs,
            }
            if provider == "openai_azure":
                payload["max_completion_tokens"] = int(llm.get("max_tokens", 400))
            else:
                payload["max_tokens"] = int(llm.get("max_tokens", 400))
            if tools_enabled and tool_specs and step < max_steps:
                payload["tools"] = tool_specs
                payload["tool_choice"] = "auto"

            body = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.loads(r.read())
            except urllib.error.HTTPError as e:
                raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', errors='ignore')[:500]}")

            choice = data["choices"][0]
            msg = choice["message"]
            finish = choice.get("finish_reason")

            # Caso 1: LLM pediu tool calls
            if finish == "tool_calls" and msg.get("tool_calls"):
                msgs.append({
                    "role": "assistant",
                    "content": msg.get("content"),
                    "tool_calls": msg["tool_calls"],
                })
                for tc in msg["tool_calls"]:
                    tc_id = tc["id"]
                    fn_name = tc["function"]["name"]
                    try:
                        fn_args = json.loads(tc["function"].get("arguments") or "{}")
                    except Exception:
                        fn_args = {}
                    result = _trn.run_tool(
                        fn_name, fn_args, cfg,
                        on_start=on_tool_start, on_end=on_tool_end,
                    )
                    msgs.append({
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "content": _trn.result_to_llm_content(result),
                    })
                continue  # próximo step

            # Caso 2: resposta final
            return (msg.get("content") or "").strip()

        return "[excedido max_steps de tool calls]"

    else:
        raise ValueError(f"Provider desconhecido: {provider}")


# ------------------------- CONVERSA STREAMING -------------------------

class StreamingConversation:
    """
    Loop de conversa fluida:
      calibra -> ouve voz (VAD) -> transcreve -> LLM (com contexto) -> fala -> repete.
    Para quando: stop_event setado, stop_word detectada, ou timeout sem voz.
    """

    def __init__(self, cfg: dict, stt: "Transcriber",
                 on_state=None, on_level=None, on_user=None, on_assistant=None,
                 stop_event: threading.Event | None = None):
        self.cfg = cfg
        self.stt = stt
        self.on_state = on_state or (lambda s: None)
        self.on_level = on_level or (lambda v: None)
        self.on_user = on_user or (lambda t: None)
        self.on_assistant = on_assistant or (lambda t: None)
        self.stop_event = stop_event or threading.Event()
        stream_cfg = cfg.get("stream", {})
        self.turn_gap_s = float(stream_cfg.get("turn_gap_s", 0.3))
        self.stop_words = [w.lower() for w in stream_cfg.get("stop_words", [])]
        self.keep_context = bool(stream_cfg.get("keep_context", True))
        self.max_history = int(stream_cfg.get("max_history_turns", 10))
        self.history: list[dict] = []
        self.stop_flag_file = Path("/tmp/voice-stream.stop")
        self.stop_flag_file.unlink(missing_ok=True)

    def stop(self):
        self.stop_event.set()
        self.stop_flag_file.touch()

    def _should_stop(self) -> bool:
        return self.stop_event.is_set() or self.stop_flag_file.exists()

    def _stop_word_hit(self, text: str) -> bool:
        low = text.lower().strip().rstrip(".!?")
        for w in self.stop_words:
            if w in low:
                return True
        return False

    def run(self):
        import time as _t
        rec = Recorder(self.cfg)
        turn = 0
        try:
            while not self._should_stop():
                turn += 1
                log(f"Stream turno {turn}: aguardando voz…")
                self.on_state("listening")
                result = rec.record_vad(
                    stop_flag_path=self.stop_flag_file,
                    on_level=self.on_level,
                    on_state=self.on_state,
                )
                if self._should_stop():
                    break
                if result.duration_s < 0.3 or not result.wav_bytes:
                    log("Stream: nada captado (timeout de espera), encerrando.")
                    break

                self.on_state("transcribing")
                text = self.stt.transcribe(result.wav_bytes)
                if not text:
                    log("Stream: sem texto após STT.")
                    continue
                log(f"Stream user: {text}")
                self.on_user(text)

                if self._stop_word_hit(text):
                    log("Stream: stop-word detectada, encerrando.")
                    self.on_state("stopped")
                    farewell = "Ok, encerrando. Até logo."
                    try:
                        speak(farewell, self.cfg)
                    except Exception:
                        pass
                    break

                self.on_state("thinking")
                try:
                    history = self.history if self.keep_context else []
                    answer = ask_llm(text, self.cfg, history=history)
                except Exception as e:
                    log(f"Stream: LLM erro: {e}")
                    self.on_state("error")
                    self.on_assistant(f"[erro LLM: {e}]")
                    _t.sleep(1.0)
                    continue

                log(f"Stream assistant: {answer}")
                self.on_assistant(answer)

                if self.keep_context:
                    self.history.append({"role": "user", "content": text})
                    self.history.append({"role": "assistant", "content": answer})
                    # trim
                    if len(self.history) > self.max_history * 2:
                        self.history = self.history[-self.max_history * 2:]

                if self.cfg.get("tts", {}).get("enabled"):
                    self.on_state("speaking")
                    speak(answer, self.cfg)

                if self._should_stop():
                    break
                _t.sleep(self.turn_gap_s)
        finally:
            self.stop_flag_file.unlink(missing_ok=True)
            self.on_state("idle")
            log(f"Stream encerrado após {turn} turnos.")


# ------------------------- TOGGLE LOCK -------------------------

class ToggleSession:
    """
    Primeiro invocar: cria lockfile com PID, inicia gravação.
    Segunda invocação: detecta lockfile, cria stopflag, sai.
    """

    def __init__(self, name: str):
        self.lock = Path(f"/tmp/voice-{name}.pid")
        self.stop = Path(f"/tmp/voice-{name}.stop")

    def acquire_or_stop(self) -> bool:
        """
        Retorna True se adquiriu (primeira invocação -> deve gravar).
        Retorna False se sinalizou pra parar (segunda invocação -> deve sair imediato).
        """
        if self.lock.exists():
            try:
                pid = int(self.lock.read_text().strip())
                # verifica se ainda vive
                os.kill(pid, 0)
                # está vivo: criar stop flag
                self.stop.touch()
                log(f"Toggle: parando sessão pid={pid}")
                return False
            except (ProcessLookupError, ValueError, PermissionError):
                # processo morto, remove lock órfão
                self.lock.unlink(missing_ok=True)
                self.stop.unlink(missing_ok=True)
        # cria lock
        self.lock.write_text(str(os.getpid()))
        self.stop.unlink(missing_ok=True)
        return True

    def cleanup(self):
        self.lock.unlink(missing_ok=True)
        self.stop.unlink(missing_ok=True)


# ------------------------- CLI de teste -------------------------

def _main_test():
    cfg = load_config()
    print("== Dispositivos de áudio ==")
    import sounddevice as sd
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0:
            print(f"  [{i}] {d['name']}  (in={d['max_input_channels']})")
    print("\n== Testando TTS ==")
    speak("Teste de voz em português. Tudo funcionando.", cfg)
    print("\n== Testando LLM ==")
    try:
        r = ask_llm("Diga 'olá' em uma frase curta.", cfg)
        print(f"LLM: {r}")
    except Exception as e:
        print(f"LLM falhou: {e}")


if __name__ == "__main__":
    _main_test()
