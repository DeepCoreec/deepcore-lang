"""
voice.py — Motor de voz bidireccional para DeepCore Lang
Entrada: SpeechRecognition | Salida: pyttsx3 (offline) o ElevenLabs (premium)
"""
from __future__ import annotations
import threading
import queue
import time

# ── TTS (salida de voz) ───────────────────────────────────────────────────────

try:
    import pyttsx3
    TTS_OK = True
except ImportError:
    TTS_OK = False

# ── STT (entrada de voz) ──────────────────────────────────────────────────────

try:
    import speech_recognition as sr
    STT_OK = True
except ImportError:
    STT_OK = False


class VoiceEngine:
    """
    Motor de voz bidireccional.
    - say(texto): habla el texto en voz alta
    - listen(): escucha y retorna texto
    - Soporta palabra clave de activación: "Aria, ..."
    """

    def __init__(self, language: str = 'es-EC', keyword: str = 'aria',
                 elevenlabs_key: str = None):
        self.language       = language
        self.keyword        = keyword.lower()
        self._elevenlabs    = elevenlabs_key
        self._tts_queue     = queue.Queue()
        self._tts_thread    = None
        self._running       = False
        self._tts_engine    = None
        self._recognizer    = None
        self._microphone    = None
        self._speed         = 150
        self._volume        = 0.9
        self._initialized   = False

    def initialize(self):
        """Inicializa motores TTS y STT."""
        if self._initialized:
            return

        # TTS
        if TTS_OK:
            try:
                self._tts_engine = pyttsx3.init()
                self._tts_engine.setProperty('rate',   self._speed)
                self._tts_engine.setProperty('volume', self._volume)
                # Intentar voz en español
                voices = self._tts_engine.getProperty('voices')
                for v in voices:
                    if 'spanish' in v.name.lower() or 'es' in v.id.lower():
                        self._tts_engine.setProperty('voice', v.id)
                        break
                self._running    = True
                self._tts_thread = threading.Thread(target=self._tts_worker, daemon=True)
                self._tts_thread.start()
            except Exception as e:
                print(f'⚠ TTS no disponible: {e}')

        # STT
        if STT_OK:
            try:
                self._recognizer  = sr.Recognizer()
                self._recognizer.energy_threshold = 300
                self._recognizer.pause_threshold  = 0.8
                self._microphone  = sr.Microphone()
            except Exception as e:
                print(f'⚠ STT no disponible: {e}')

        self._initialized = True

    def _tts_worker(self):
        """Hilo dedicado para hablar sin interrumpirse."""
        while self._running:
            try:
                text = self._tts_queue.get(timeout=0.5)
                if text is None:
                    break
                if self._tts_engine:
                    self._tts_engine.say(text)
                    self._tts_engine.runAndWait()
            except queue.Empty:
                continue
            except Exception as e:
                print(f'TTS error: {e}')

    def say(self, text: str, priority: bool = False):
        """Habla el texto. Si priority=True, limpia la cola antes."""
        if not self._initialized:
            self.initialize()
        text = str(text)

        # ElevenLabs premium
        if self._elevenlabs:
            self._say_elevenlabs(text)
            return

        # pyttsx3 offline
        if self._tts_engine and self._running:
            if priority:
                while not self._tts_queue.empty():
                    try: self._tts_queue.get_nowait()
                    except queue.Empty: break
            self._tts_queue.put(text)
        else:
            print(f'🔊 {text}')

    def _say_elevenlabs(self, text: str):
        """TTS premium con ElevenLabs."""
        try:
            import requests, tempfile, os, subprocess
            url  = 'https://api.elevenlabs.io/v1/text-to-speech/21m00Tcm4TlvDq8ikWAM'
            resp = requests.post(url,
                headers={'xi-api-key': self._elevenlabs, 'Content-Type': 'application/json'},
                json={'text': text, 'model_id': 'eleven_multilingual_v2',
                      'voice_settings': {'stability': 0.5, 'similarity_boost': 0.75}},
                timeout=10,
            )
            if resp.status_code == 200:
                with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as f:
                    f.write(resp.content)
                    fname = f.name
                subprocess.run(['ffplay', '-nodisp', '-autoexit', fname],
                               capture_output=True)
                os.unlink(fname)
        except Exception:
            # Fallback a pyttsx3
            if self._tts_engine:
                self._tts_queue.put(text)

    def listen(self, timeout: int = 5, phrase_timeout: int = 3) -> str | None:
        """
        Escucha del micrófono y retorna texto.
        Filtra automáticamente por palabra clave si está configurada.
        """
        if not self._initialized:
            self.initialize()
        if not STT_OK or not self._recognizer or not self._microphone:
            return input('🎙 (escribe tu comando): ')

        try:
            with self._microphone as source:
                self._recognizer.adjust_for_ambient_noise(source, duration=0.3)
                audio = self._recognizer.listen(source,
                    timeout=timeout, phrase_time_limit=phrase_timeout)

            # Intentar reconocimiento en español
            try:
                text = self._recognizer.recognize_google(audio, language=self.language)
            except Exception:
                try:
                    text = self._recognizer.recognize_google(audio, language='es-ES')
                except Exception:
                    return None

            text = text.strip()

            # Filtrar por keyword si está configurado
            if self.keyword and self.keyword in text.lower():
                # Remover el keyword y devolver el resto
                lower = text.lower()
                idx   = lower.find(self.keyword)
                text  = text[idx + len(self.keyword):].strip().lstrip(',').strip()

            return text or None

        except sr.WaitTimeoutError:
            return None
        except sr.UnknownValueError:
            return None
        except Exception as e:
            print(f'STT error: {e}')
            return None

    def listen_keyword(self, callback, running_ref: list):
        """
        Escucha en loop esperando la keyword "Aria, ...".
        Llama callback(texto) cuando detecta la keyword.
        running_ref: lista de un bool para detener el loop.
        """
        def _loop():
            print(f'🎤 Escuchando... (di "{self.keyword}, <comando>")')
            while running_ref[0]:
                text = self.listen(timeout=10)
                if text:
                    callback(text)
        threading.Thread(target=_loop, daemon=True).start()

    def set_language(self, lang: str):
        self.language = lang

    def set_speed(self, speed: int):
        self._speed = max(50, min(300, speed))
        if self._tts_engine:
            self._tts_engine.setProperty('rate', self._speed)

    def set_volume(self, volume: float):
        self._volume = max(0.0, min(1.0, volume))
        if self._tts_engine:
            self._tts_engine.setProperty('volume', self._volume)

    def stop(self):
        self._running = False
        if self._tts_queue:
            self._tts_queue.put(None)

    @property
    def tts_disponible(self) -> bool:
        return TTS_OK and self._tts_engine is not None

    @property
    def stt_disponible(self) -> bool:
        return STT_OK and self._recognizer is not None
