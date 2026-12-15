from pathlib import Path
import sys
root = Path(sys.argv[1]) / "app/src/main"
main = root / "java/com/jarvisai/mobile/MainActivity.kt"
s = main.read_text()
old = '        appendLine("ULTRON: Version 2.0 development build ready. Try \\'Open YouTube\\', \\'WhatsApp message hello\\', \\'tap Settings\\', or \\'type hello\\'.")'
if old in s:
    s = s.replace(old, '        appendLine("ULTRON 2.1: Tap Start listening to enable locked-screen wake listening. Say Hey ULTRON, then your command.")\n        handleVoiceIntent(intent)', 1)
a = s.index("    private fun toggleListening() {")
b = s.index("    private fun startListeningOnce()", a)
block = """    private fun toggleListening() {
        if (continuousListening) {
            stopBackgroundWakeListening()
        } else {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.RECORD_AUDIO), 10)
                return
            }
            val localeTag = when (selectedLanguage) {
                "Telugu" -> "te-IN"
                "Hindi" -> "hi-IN"
                else -> "en-US"
            }
            val serviceIntent = Intent(this, UltronVoiceService::class.java)
                .setAction(UltronVoiceService.ACTION_START).putExtra("locale", localeTag)
            try {
                ContextCompat.startForegroundService(this, serviceIntent)
                continuousListening = true
                findViewById<Button>(R.id.micButton).text = "Stop listening"
                reply("Wake listening started. Keep the ULTRON notification visible. Say Hey ULTRON.")
            } catch (e: Exception) {
                reply("Android could not start microphone listening. Check microphone permission and try again.")
            }
        }
    }

    private fun stopBackgroundWakeListening() {
        continuousListening = false
        stopService(Intent(this, UltronVoiceService::class.java).setAction(UltronVoiceService.ACTION_STOP))
        findViewById<Button>(R.id.micButton).text = "Start listening"
        status.text = "Wake listening off"
        reply("Wake listening stopped.")
    }

    private fun handleVoiceIntent(source: Intent?) {
        val command = source?.getStringExtra("ultron_voice_command") ?: return
        source.removeExtra("ultron_voice_command")
        appendLine("YOU (voice): $command")
        handleCommand(command)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleVoiceIntent(intent)
    }

"""
s = s[:a] + block + s[b:]
s = s.replace("""    override fun onPause() {
        // Privacy: continuous listening stops when the app is no longer visible.
        if (!isChangingConfigurations) stopListening()
        super.onPause()
    }""", """    override fun onPause() {
        // The user-started microphone foreground service continues with its visible notification.
        super.onPause()
    }""")
s = s.replace("""    override fun onDestroy() {
        stopListening()
        speechRecognizer?.destroy()""", """    override fun onDestroy() {
        continuousListening = false
        speechRecognizer?.destroy()""")
main.write_text(s)
manifest = root / "AndroidManifest.xml"
m = manifest.read_text()
for permission in [
    '<uses-permission android:name="android.permission.FOREGROUND_SERVICE" />',
    '<uses-permission android:name="android.permission.FOREGROUND_SERVICE_MICROPHONE" />',
    '<uses-permission android:name="android.permission.POST_NOTIFICATIONS" />'
]:
    if permission not in m:
        m = m.replace('<uses-permission android:name="android.permission.RECORD_AUDIO" />',
                      '<uses-permission android:name="android.permission.RECORD_AUDIO" />\n    ' + permission, 1)
decl = '        <service android:name=".UltronVoiceService" android:exported="false" android:foregroundServiceType="microphone" />\n'
if ".UltronVoiceService" not in m:
    m = m.replace('        <activity\n', decl + '        <activity\n', 1)
manifest.write_text(m)
print("ULTRON 2.1 foreground wake service integrated.")
