"""
Speech Sensor Module — Primary input interface for the accessibility assistant.

Handles real-time speech-to-text processing using the speech_recognition library.
Runs a background thread that continuously listens to the microphone and pushes
transcribed text into an asyncio.Queue for consumption by the API layer.

Usage:
    sensor = SpeechSensor()
    await sensor.start()           # begins listening in background thread
    text = await sensor.get()      # blocks until speech is transcribed
    await sensor.stop()            # gracefully shuts down the listener
"""

import time
import asyncio
import logging
import threading
import speech_recognition as sr

# ─── Module Logger ────────────────────────────────────────────────────
logger = logging.getLogger(__name__)


class SpeechSensor:
    """
    Background speech-to-text sensor using Google's free speech recognition API.

    The sensor runs in a dedicated daemon thread to avoid blocking the async
    event loop. Transcribed text is pushed into an asyncio.Queue so the FastAPI
    endpoints can await new speech input.

    Attributes:
        is_listening (bool): Whether the sensor is currently active.
    """

    def __init__(self):
        # ─── Core speech recognition objects ──────────────────────────
        self._recognizer = sr.Recognizer()
        self._microphone = sr.Microphone()

        # ─── Threading & state management ─────────────────────────────
        self._listening = False                  # current listening state
        self._stop_event = threading.Event()     # signal to stop the listener thread
        self._thread: threading.Thread | None = None  # reference to the listener thread
        
        # ─── Temporal Suppression (Echo Cancellation) ─────────────────
        # Used to track exact times assistant was talking to prevent tail-echo.
        self._suppressed = False
        self._last_suppression_end = 0.0

        # ─── Async output queue ───────────────────────────────────────
        # The API layer reads from this queue to get transcribed text
        self._queue: asyncio.Queue[str] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None  # reference to the main event loop

        # ─── Recognizer tuning ────────────────────────────────────────
        # Energy threshold determines the minimum audio energy to consider as speech
        self._recognizer.dynamic_energy_threshold = True
        self._recognizer.pause_threshold = 0.8  # seconds of silence before considering phrase complete

    @property
    def is_listening(self) -> bool:
        """Returns True if the sensor is currently listening for speech."""
        return self._listening

    @property
    def suppressed(self) -> bool:
        """Returns True if transcription is currently paused/ignored."""
        return self._suppressed

    @suppressed.setter
    def suppressed(self, value: bool) -> None:
        """Toggle the transcription suppression flag and record lifecycle timestamps."""
        if self._suppressed != value:
            logger.debug(f"Speech suppression state changed: {value}")
            if not value:
                # Assistant stopped talking just now — record this timestamp
                self._last_suppression_end = time.time()
        self._suppressed = value

    async def start(self) -> None:
        """
        Start the background speech listener.

        Creates an asyncio.Queue and spawns a daemon thread that continuously
        listens to the microphone. Adjusts for ambient noise before starting.
        """
        if self._listening:
            logger.warning("Speech sensor is already listening — ignoring start()")
            return

        # ─── Capture the current event loop for cross-thread queue puts ──
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()

        # ─── Reset stop signal ────────────────────────────────────────
        self._stop_event.clear()

        # ─── Calibrate for ambient noise (runs in thread pool to not block) ──
        logger.info("Calibrating microphone for ambient noise...")
        await asyncio.get_running_loop().run_in_executor(
            None, self._calibrate_microphone
        )

        # ─── Launch listener thread ───────────────────────────────────
        self._thread = threading.Thread(
            target=self._listen_loop,
            name="SpeechSensorThread",
            daemon=True,  # auto-cleanup when main process exits
        )
        self._listening = True
        self._thread.start()
        logger.info("Speech sensor started — listening for voice input")

    async def stop(self) -> None:
        """
        Gracefully stop the background speech listener.

        Signals the listener thread to stop and waits for it to finish.
        """
        if not self._listening:
            logger.warning("Speech sensor is not listening — ignoring stop()")
            return

        logger.info("Stopping speech sensor...")
        self._stop_event.set()  # signal the thread to exit
        self._listening = False

        # ─── Wait for thread to finish (non-blocking) ────────────────
        if self._thread and self._thread.is_alive():
            await asyncio.get_running_loop().run_in_executor(
                None, self._thread.join, 3.0  # 3 second timeout
            )

        self._thread = None
        logger.info("Speech sensor stopped")

    async def get(self) -> str:
        """
        Await the next transcribed speech segment.

        Returns:
            str: The transcribed text from the user's speech.

        Raises:
            RuntimeError: If the sensor is not currently listening.
        """
        if self._queue is None:
            raise RuntimeError("Speech sensor is not started — call start() first")
        return await self._queue.get()

    # ─── Private Methods ──────────────────────────────────────────────

    def _calibrate_microphone(self) -> None:
        """
        Adjust the recognizer's energy threshold based on ambient noise.
        This runs once before the listener loop starts.
        """
        with self._microphone as source:
            self._recognizer.adjust_for_ambient_noise(source, duration=1.0)
        logger.debug(
            f"Ambient noise calibration complete — energy threshold: "
            f"{self._recognizer.energy_threshold}"
        )

    def _listen_loop(self) -> None:
        """
        Main listener loop — runs in a background thread.

        Continuously listens for speech phrases and pushes transcribed text
        into the asyncio queue. Stops when the stop event is set.
        """
        logger.debug("Listener thread started")

        with self._microphone as source:
            while not self._stop_event.is_set():
                # ─── Record the EXACT timestamp listening begins ────────
                capture_start_time = time.time()
                
                try:
                    # Listen for a single phrase block
                    audio = self._recognizer.listen(
                        source,
                        timeout=1.0,
                        phrase_time_limit=15,
                    )
                except sr.WaitTimeoutError:
                    continue
                except Exception as e:
                    logger.error(f"Error during audio capture: {e}")
                    continue

                # ─── Time-Window Suppression Check (Tail-Echo Solver) ─────
                # 1. Discard if Assistant is CURRENTLY speaking
                if self._suppressed:
                    logger.info("Discarded audio — suppression active during completion")
                    continue
                
                # 2. Discard if Assistant was speaking AFTER this capture began!
                # This mathematically catches the 'tail-echo' where capture overlaps.
                # Adding a tiny safety buffer of 0.1s for microphone latency.
                if self._last_suppression_end > (capture_start_time - 0.1):
                    logger.info("Discarded overlap audio — assistant output contaminated the buffer")
                    continue

                # ─── Transcribe the captured audio ────────────────────
                try:
                    text = self._recognizer.recognize_google(audio)
                    if text and text.strip():
                        logger.info(f"Transcribed speech: '{text}'")
                        # Push to the async queue from this sync thread
                        self._put_to_queue(text.strip())
                except sr.UnknownValueError:
                    # Speech was unintelligible — silently ignore
                    logger.debug("Could not understand audio — skipping")
                except sr.RequestError as e:
                    logger.error(f"Google Speech API request failed: {e}")
                except Exception as e:
                    logger.error(f"Unexpected transcription error: {e}")

        logger.debug("Listener thread exiting")

    def _put_to_queue(self, text: str) -> None:
        """
        Thread-safe method to push transcribed text into the asyncio queue.

        Uses call_soon_threadsafe to safely communicate from the listener
        thread back to the main async event loop.
        """
        if self._loop and self._queue:
            self._loop.call_soon_threadsafe(self._queue.put_nowait, text)
