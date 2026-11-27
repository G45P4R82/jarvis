"""
Unitários do StreamingSpeaker — foco em degradação graciosa.

Objetivo: se Piper falhar (voz ausente, binário quebrado), a sessão não cai.
`enabled` vai a False e o StreamingConversation.run usa fallback `speak()`.
"""
import voice_core as vc


def _cfg(tts_enabled=True, piper_bin="/bin/false", voice="/no/such/voice.onnx"):
    return {
        "tts": {
            "enabled": tts_enabled,
            "piper_bin": piper_bin,
            "piper_args": [],
            "voice_model": voice,
            "sample_rate": 22050,
        }
    }


def test_disabled_tts_does_nothing():
    sp = vc.StreamingSpeaker(_cfg(tts_enabled=False))
    assert sp.enabled is False
    # feed/close devem ser idempotentes
    sp.feed("oi")
    sp.close()


def test_missing_voice_disables_gracefully():
    sp = vc.StreamingSpeaker(_cfg(voice="/absolutely/does/not/exist.onnx"))
    assert sp.enabled is False
    sp.feed("oi")
    sp.close()


def test_feed_after_disabled_is_safe():
    sp = vc.StreamingSpeaker(_cfg(voice="/absolutely/does/not/exist.onnx"))
    # Mesmo que algum bug externo setasse enabled=True, feed sem proc deve ser safe
    sp.enabled = True
    sp.proc = None
    sp.feed("texto")  # não levanta
    sp.close()
