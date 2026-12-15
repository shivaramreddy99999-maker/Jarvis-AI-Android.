package com.jarvisai.mobile

import android.app.*
import android.media.AudioManager
import android.content.Intent
import android.os.*
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.core.app.NotificationCompat
import java.util.Locale

class UltronVoiceService : Service() {
    companion object {
        const val ACTION_START = "com.jarvisai.mobile.START_WAKE_LISTENING"
        const val ACTION_STOP = "com.jarvisai.mobile.STOP_WAKE_LISTENING"
        const val ACTION_COMMAND = "com.jarvisai.mobile.ULTRON_VOICE_COMMAND"
        private const val CHANNEL = "ultron_voice"
        private const val NOTIFICATION_ID = 2402
    }

    private val handler = Handler(Looper.getMainLooper())
    private var recognizer: SpeechRecognizer? = null
    private var waitingForCommand = false
    private var localeTag = "en-US"
    private var alive = false

    private fun isCallAudioActive(): Boolean {
        val audio = getSystemService(AUDIO_SERVICE) as AudioManager
        return audio.mode == AudioManager.MODE_IN_CALL ||
            audio.mode == AudioManager.MODE_IN_COMMUNICATION
    }

    override fun onCreate() {
        super.onCreate()
        createChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> { stopListeningService(); return START_NOT_STICKY }
            ACTION_START -> {
                localeTag = intent.getStringExtra("locale") ?: "en-US"
                alive = true
                startForeground(NOTIFICATION_ID, notification("Say “Hey ULTRON” to wake me."))
                listenAgain(300)
            }
        }
        return START_STICKY
    }

    private fun createChannel() {
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(
            CHANNEL, "ULTRON voice listening", NotificationManager.IMPORTANCE_LOW
        ).apply { description = "Visible notification while ULTRON listens for its wake phrase." })
    }

    private fun notification(text: String, command: String? = null): Notification {
        val open = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
            if (command != null) putExtra("ultron_voice_command", command)
        }
        val pending = PendingIntent.getActivity(
            this, if (command == null) 2402 else command.hashCode(),
            open, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle("ULTRON is listening")
            .setContentText(text)
            .setContentIntent(pending)
            .setOngoing(command == null)
            .setAutoCancel(command != null)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .build()
    }

    private fun listenAgain(delay: Long = 500) {
        if (!alive) return
        handler.postDelayed({ startRecognition() }, delay)
    }

    private fun startRecognition() {
        if (!alive) return
        if (isCallAudioActive()) {
            updateNotification("Voice listening paused during your call. It will resume afterward.")
            listenAgain(2500)
            return
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            updateNotification("Speech recognition is unavailable on this phone.")
            stopListeningService()
            return
        }
        try {
            recognizer?.destroy()
            recognizer = SpeechRecognizer.createSpeechRecognizer(this)
            recognizer?.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) {}
                override fun onBeginningOfSpeech() {
                    updateNotification("Microphone detected speech. Listening for Hey ULTRON…")
                }
                override fun onRmsChanged(rmsdB: Float) {}
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {}
                override fun onError(error: Int) {
                    if (isCallAudioActive()) {
                        updateNotification("Voice listening paused during your call.")
                        listenAgain(2500)
                        return
                    }
                    val detail = when (error) {
                        SpeechRecognizer.ERROR_AUDIO -> "Audio recording error"
                        SpeechRecognizer.ERROR_CLIENT -> "Speech recognizer client error"
                        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "Microphone permission is missing"
                        SpeechRecognizer.ERROR_NETWORK -> "Speech service network error"
                        SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> "Speech service timed out"
                        SpeechRecognizer.ERROR_NO_MATCH -> "No speech recognized"
                        SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "Speech recognizer busy"
                        SpeechRecognizer.ERROR_SERVER -> "Speech service server error"
                        SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "No speech detected"
                        SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED -> "Selected language is not supported"
                        SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE -> "Selected language is unavailable"
                        else -> "Speech recognition error $error"
                    }
                    updateNotification("$detail. Retrying…")
                    listenAgain(if (error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY) 1800 else 1000)
                }
                override fun onPartialResults(partialResults: Bundle?) {}
                override fun onEvent(eventType: Int, params: Bundle?) {}
                override fun onResults(results: Bundle?) {
                    if (isCallAudioActive()) {
                        updateNotification("Voice listening paused during your call.")
                        listenAgain(2500)
                        return
                    }
                    val spoken = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        ?.firstOrNull()?.trim().orEmpty()
                    if (spoken.isNotBlank()) processSpeech(spoken)
                    else {
                        updateNotification("Speech service returned no words. Retrying…")
                        listenAgain()
                    }
                }
            })
            val speechIntent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, localeTag)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, localeTag)
                putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
                putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, packageName)
            }
            recognizer?.startListening(speechIntent)
        } catch (e: SecurityException) {
            updateNotification("Microphone permission denied. Enable it in Android app settings.")
            listenAgain(2500)
        } catch (e: Exception) {
            updateNotification("Could not start speech recognition: ${e.javaClass.simpleName}")
            listenAgain(2500)
        }
    }

    private fun processSpeech(text: String) {
        val normalized = text.lowercase(Locale.ROOT).trim()
        if (!waitingForCommand) {
            val wakeMatch = Regex("\\bhey\\s+ultra[nm]?\\b").find(normalized)
            if (wakeMatch != null) {
                val rest = text.substring((wakeMatch.range.last + 1).coerceAtMost(text.length)).trim()
                if (rest.isNotBlank()) {
                    notifyCommand(rest)
                } else {
                    waitingForCommand = true
                    updateNotification("Wake phrase heard. Say your command now.")
                    listenAgain(250)
                }
            } else {
                updateNotification("Heard: $text · Say Hey ULTRON to wake me.")
                listenAgain()
            }
            return
        }
        waitingForCommand = false
        if (normalized in listOf("cancel", "never mind", "stop")) {
            updateNotification("Still listening. Say “Hey ULTRON” when you need me.")
            listenAgain()
        } else notifyCommand(text)
    }

    private fun notifyCommand(command: String) {
        waitingForCommand = false
        sendBroadcast(Intent(ACTION_COMMAND).setPackage(packageName).putExtra("ultron_voice_command", command))
        val manager = getSystemService(NotificationManager::class.java)
        manager.notify(NOTIFICATION_ID + 1, notification("Command heard: $command · Tap to review and continue", command))
        updateNotification("Command received. Tap the ULTRON notification to continue.")
        listenAgain(700)
    }

    private fun updateNotification(text: String) {
        val manager = getSystemService(NotificationManager::class.java)
        manager.notify(NOTIFICATION_ID, notification(text))
    }

    private fun stopListeningService() {
        alive = false
        handler.removeCallbacksAndMessages(null)
        recognizer?.cancel()
        recognizer?.destroy()
        recognizer = null
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        alive = false
        handler.removeCallbacksAndMessages(null)
        recognizer?.destroy()
        recognizer = null
        super.onDestroy()
    }

    override fun onBind(intent: Intent?) = null
}
