from pathlib import Path
import sys
root = Path(sys.argv[1]) / "app/src/main"
main = root / "java/com/jarvisai/mobile/MainActivity.kt"
s = main.read_text()
lines = s.splitlines()
for i, line in enumerate(lines):
    if "Version 2.0 development build ready." in line:
        lines[i] = '        appendLine("ULTRON 2.1: Tap Start listening to enable locked-screen wake listening. Say Hey ULTRON, then your command.")'
        lines.insert(i + 1, "        handleVoiceIntent(intent)")
        break
s = "\n".join(lines) + "\n"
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

# ULTRON 2.2: contact-aware calling and WhatsApp drafts with explicit approval.
source = main.read_text()
if "private fun confirmWhatsAppToContact" not in source:
    old_wa = '''            val message = command.substring(waPrefix.length).trim()
            if (message.isNotBlank()) confirmWhatsAppDraft(message)
            else reply("Please include the message text.")'''
    new_wa = '''            val payload = command.substring(waPrefix.length).trim()
            val recipientMatch = Regex("(?i)^(.+?)\\\\s+saying\\\\s+(.+)$").find(payload)
            if (recipientMatch != null) {
                confirmWhatsAppToContact(recipientMatch.groupValues[1].trim(), recipientMatch.groupValues[2].trim())
            } else if (payload.isNotBlank()) confirmWhatsAppDraft(payload)
            else reply("Say WhatsApp message to a contact saying your message, or dictate the message and choose a recipient.")
'''
    if old_wa not in source: raise SystemExit("WhatsApp command block did not match expected source")
    source = source.replace(old_wa, new_wa, 1)
    source = source.replace(
        '''            lower.startsWith("play ") && (lower.contains("spotify") || lower.contains("on spotify")) ->
                openSpotifySearch(command)''',
        '''            lower.startsWith("play ") && (lower.contains("youtube") || lower.contains("on youtube")) ->
                openYouTubeSearch(command.replace(Regex("(?i)^play\\\\s+"), "").replace(Regex("(?i)\\\\s+(on\\\\s+)?youtube$"), ""))
            lower.startsWith("play ") ->
                openSpotifySearch(command)'''
    )
    source = source.replace(
        '                confirmDial(command.substringAfter("call ").trim())',
        '                confirmCallContact(command.substringAfter("call ").trim())',
        1
    )
    marker = '    private fun confirmDial('
    helpers = r'''    private fun findContactNumbers(query: String): List<Pair<String, String>> {
        val found = mutableListOf<Pair<String, String>>()
        val uri = android.provider.ContactsContract.CommonDataKinds.Phone.CONTENT_URI
        val projection = arrayOf(
            android.provider.ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
            android.provider.ContactsContract.CommonDataKinds.Phone.NUMBER
        )
        contentResolver.query(uri, projection,
            android.provider.ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME + " LIKE ?",
            arrayOf("%$query%"),
            android.provider.ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME + " ASC"
        )?.use { cursor ->
            val nameCol = cursor.getColumnIndexOrThrow(android.provider.ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME)
            val numberCol = cursor.getColumnIndexOrThrow(android.provider.ContactsContract.CommonDataKinds.Phone.NUMBER)
            while (cursor.moveToNext() && found.size < 8) {
                val name = cursor.getString(nameCol) ?: continue
                val number = cursor.getString(numberCol) ?: continue
                if (found.none { it.second == number }) found.add(Pair(name, number))
            }
        }
        return found
    }

    private fun ensureContactsPermission(): Boolean {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.READ_CONTACTS) == PackageManager.PERMISSION_GRANTED) return true
        ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.READ_CONTACTS), 12)
        reply("Please allow Contacts access, then repeat that command.")
        return false
    }

    private fun confirmCallContact(nameOrNumber: String) {
        if (nameOrNumber.matches(Regex("[+0-9() -]{3,}"))) {
            confirmDial(nameOrNumber)
            return
        }
        if (!ensureContactsPermission()) return
        val matches = findContactNumbers(nameOrNumber)
        if (matches.isEmpty()) {
            reply("I couldn't find " + nameOrNumber + " in your contacts. Try saying the phone number instead.")
            return
        }
        val choices = matches.map { it.first + " — " + it.second }.toTypedArray()
        AlertDialog.Builder(this).setTitle("Choose contact")
            .setItems(choices) { _, which -> confirmDial(matches[which].second, matches[which].first) }
            .setNegativeButton("Cancel", null).show()
    }

    private fun confirmWhatsAppToContact(name: String, message: String) {
        if (!ensureContactsPermission()) return
        val matches = findContactNumbers(name)
        if (matches.isEmpty()) {
            reply("I couldn't find " + name + " in your contacts. Say WhatsApp message followed by the text to choose a recipient in WhatsApp.")
            return
        }
        val choices = matches.map { it.first + " — " + it.second }.toTypedArray()
        AlertDialog.Builder(this).setTitle("Choose WhatsApp recipient")
            .setItems(choices) { _, which -> confirmWhatsAppToNumber(matches[which].second, message) }
            .setNegativeButton("Cancel", null).show()
    }

    private fun confirmWhatsAppToNumber(rawNumber: String, message: String) {
        val number = rawNumber.replace(Regex("[^+0-9]"), "")
        AlertDialog.Builder(this)
            .setTitle("Approve WhatsApp message")
            .setMessage("Open WhatsApp chat for " + number + " with this message ready to review?\n\n" + message)
            .setNegativeButton("Cancel") { _, _ -> reply("WhatsApp message cancelled.") }
            .setPositiveButton("Continue") { _, _ ->
                try {
                    val url = "https://wa.me/" + number.replace("+", "") + "?text=" + Uri.encode(message)
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                    reply("WhatsApp opened with your message. Review it and press Send yourself.")
                } catch (_: Exception) {
                    reply("Could not open that WhatsApp chat.")
                }
            }.show()
    }

'''
    # Avoid duplicate Kotlin declarations when the base project already has
    # a contact lookup helper; the previous guard skipped all new helpers in
    # that case, leaving confirmWhatsAppToContact unresolved.
    if "private fun findContactNumbers" in source:
        hs = helpers.find("    private fun findContactNumbers(")
        he = helpers.find("    private fun ensureContactsPermission(", hs)
        if hs >= 0 and he > hs:
            helpers = helpers[:hs] + helpers[he:]
    if "private fun ensureContactsPermission" in source:
        hs = helpers.find("    private fun ensureContactsPermission(")
        he = helpers.find("    private fun confirmCallContact(", hs)
        if hs >= 0 and he > hs:
            helpers = helpers[:hs] + helpers[he:]

    if marker in source:
        source = source.replace(marker, helpers + marker, 1)
    elif '    private fun confirmWhatsAppDraft(' in source:
        source = source.replace('    private fun confirmWhatsAppDraft(', helpers + '    private fun confirmWhatsAppDraft(', 1)
    else:
        raise SystemExit("Neither contact helper insertion point nor WhatsApp draft method was found; refusing to create a broken build.")
    source = source.replace(
        '    private fun confirmDial(rawNumber: String) {',
        '    private fun confirmDial(rawNumber: String, contactName: String? = null) {',
        1
    )
    source = source.replace(
        '.setMessage("Open the phone dialer with this number?\\n\\n$number")',
        '.setMessage("Open the phone dialer for " + (contactName ?: number) + "?\\n\\n" + number)',
        1
    )
    main.write_text(source)

manifest = root / "AndroidManifest.xml"
manifest_text = manifest.read_text()
contact_permission = '<uses-permission android:name="android.permission.READ_CONTACTS" />'
if contact_permission not in manifest_text:
    manifest_text = manifest_text.replace(
        '<uses-permission android:name="android.permission.RECORD_AUDIO" />',
        '<uses-permission android:name="android.permission.RECORD_AUDIO" />\n    ' + contact_permission,
        1
    )
manifest.write_text(manifest_text)
print("Added contact lookup and user-approved WhatsApp/call flows.")


# Financial privacy hardening: do not register an Accessibility Service.
manifest = root / "AndroidManifest.xml"
m = manifest.read_text()
import re
m, removed = re.subn(
    r'\s*<service\s+android:name="\.JarvisAccessibilityService".*?</service>',
    '',
    m,
    count=1,
    flags=re.S
)
manifest.write_text(m)

# Remove UI entry points for broad cross-app screen reading/control.
activity = root / "java/com/jarvisai/mobile/MainActivity.kt"
a = activity.read_text()
a = re.sub(
    r'\s*findViewById<Button>\(R\.id\.accessibilityButton\)\.setOnClickListener\s*\{\s*startActivity\(Intent\(android\.provider\.Settings\.ACTION_ACCESSIBILITY_SETTINGS\)\)\s*\}',
    '',
    a,
    count=1,
    flags=re.S
)
a = a.replace(
    'reply("Enable JARVIS screen-control permission in Android Accessibility settings first.")',
    'reply("Cross-app screen control is disabled to protect banking and payment apps.")'
)
a = a.replace(
    'lower.startsWith("tap ") || lower.startsWith("click ") -> {',
    'lower.startsWith("tap ") || lower.startsWith("click ") -> {\n                reply("Screen-control commands are disabled for your privacy.")\n            }\n            /* disabled financial-risk screen automation */\n            false -> {'
)
a = a.replace(
    'lower.startsWith("type ") -> {',
    'lower.startsWith("type ") -> {\n                reply("Typing into other apps is disabled for your privacy.")\n            }\n            /* disabled financial-risk text injection */\n            false -> {'
)
a = a.replace(
    'if (continuousListening && JarvisAccessibilityService.activeService != null) {',
    'if (continuousListening) {'
)
a = a.replace(
    '        if (JarvisAccessibilityService.activeService == null) {\n            reply("Cross-app screen control is disabled to protect banking and payment apps.")\n            return\n        }',
    '        reply("Cross-app screen control is disabled to protect banking and payment apps.")\n        return'
)

# Replace complete screen-control branches so no hidden/dead code retains access paths.
tap_start = a.find('            lower.startsWith("tap ")')
ask_start = a.find('            lower.startsWith("ask ")', tap_start)
if tap_start >= 0 and ask_start > tap_start:
    a = a[:tap_start] + '''            lower.startsWith("tap ") || lower.startsWith("click ") ->
                reply("Screen-control commands are disabled to protect banking and payment apps.")
            lower.startsWith("type ") ->
                reply("Typing into other apps is disabled to protect your privacy.")
''' + a[ask_start:]
helper_start = a.find('    private fun confirmAccessibilityAction(')
helper_end = a.find('    private fun confirmWhatsAppDraft(', helper_start)
if helper_start >= 0 and helper_end > helper_start:
    a = a[:helper_start] + a[helper_end:]

activity.write_text(a)

layout = root / "res/layout/activity_main.xml"
if layout.exists():
    ui = layout.read_text()
    ui = re.sub(r'\s*<Button\s+android:id="@\+id/accessibilityButton"[^>]*/>', '', ui, count=1)
    layout.write_text(ui)

# Remove the unused service source so it cannot accidentally be re-enabled by a future manifest edit.
service = root / "java/com/jarvisai/mobile/JarvisAccessibilityService.kt"
if service.exists():
    service.unlink()
print("Financial privacy hardening applied: Accessibility Service removed; no cross-app screen reading or text injection.")

print("ULTRON 2.1 foreground wake service integrated.")


# Installable side-by-side test build: separate application ID avoids
# conflicts with older builds signed by another debug key.
gradle_file = root.parent.parent / "build.gradle.kts"
gradle_lines = gradle_file.read_text().splitlines()
for i, line in enumerate(gradle_lines):
    stripped = line.strip()
    if stripped.startswith('applicationId ='):
        gradle_lines[i] = '        applicationId = "com.jarvisai.mobile.ultrontest"'
    elif stripped.startswith('versionCode ='):
        gradle_lines[i] = '        versionCode = 3'
    elif stripped.startswith('versionName ='):
        gradle_lines[i] = '        versionName = "1.2-test"'
gradle_file.write_text("\n".join(gradle_lines) + "\n")
print("Separate-install test package configured: com.jarvisai.mobile.ultrontest")


# ULTRON voice command handoff fix.
activity = root / "java/com/jarvisai/mobile/MainActivity.kt"
a = activity.read_text()
if "ultronCommandReceiver" not in a:
    a = a.replace(
        "import android.content.Intent\n",
        "import android.content.Intent\nimport android.content.BroadcastReceiver\nimport android.content.IntentFilter\n"
    )
    a = a.replace(
        "    private lateinit var chatLog: TextView\n",
        """    private val ultronCommandReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: android.content.Context?, intent: Intent?) {
            val command = intent?.getStringExtra("ultron_voice_command") ?: return
            runOnUiThread {
                appendLine("YOU (voice): $command")
                handleCommand(command)
            }
        }
    }
    private var ultronReceiverRegistered = false
    private lateinit var chatLog: TextView
"""
    )
    a = a.replace(
        """    override fun onPause() {
        // The user-started microphone foreground service continues with its visible notification.
        super.onPause()
    }""",
        """    override fun onResume() {
        super.onResume()
        if (!ultronReceiverRegistered) {
            ContextCompat.registerReceiver(
                this, ultronCommandReceiver,
                IntentFilter(UltronVoiceService.ACTION_COMMAND),
                ContextCompat.RECEIVER_NOT_EXPORTED
            )
            ultronReceiverRegistered = true
        }
    }

    override fun onPause() {
        if (ultronReceiverRegistered) {
            unregisterReceiver(ultronCommandReceiver)
            ultronReceiverRegistered = false
        }
        super.onPause()
    }"""
    )
    activity.write_text(a)

manifest = root / "AndroidManifest.xml"
m = manifest.read_text()
m = m.replace(
    'android:name=".MainActivity"\n            android:exported="true"',
    'android:name=".MainActivity"\n            android:exported="true"\n            android:launchMode="singleTop"'
)
manifest.write_text(m)
print("ULTRON command handoff receiver and singleTop activity configured.")


# ULTRON command reliability patch: visible feedback, safe intent launching,
# and natural WhatsApp-to-self phrasing. No Accessibility service is added.
activity = root / "java/com/jarvisai/mobile/MainActivity.kt"
source = activity.read_text()

# Make every Send tap visibly acknowledge the command and surface failures.
old_submit = """    private fun submitCommand() {
        val command = commandInput.text.toString().trim()
        if (command.isEmpty()) return
        commandInput.setText("")
        appendLine("YOU: $command")
        handleCommand(command)
    }"""
new_submit = """    private fun submitCommand() {
        val command = commandInput.text.toString().trim()
        if (command.isEmpty()) {
            Toast.makeText(this, "Type a command first.", Toast.LENGTH_SHORT).show()
            return
        }
        commandInput.setText("")
        appendLine("YOU: $command")
        status.text = "Processing: $command"
        try {
            handleCommand(command)
        } catch (e: Exception) {
            status.text = "Command failed"
            appendLine("ULTRON: I couldn't complete that command (" + e.javaClass.simpleName + ").")
            Toast.makeText(this, "ULTRON command failed. Please try again.", Toast.LENGTH_LONG).show()
        }
    }"""
if old_submit in source:
    source = source.replace(old_submit, new_submit, 1)

# Accept natural phrasing such as "send hi to myself on WhatsApp".
marker = '        // WhatsApp drafts are handed to WhatsApp only after explicit user approval.\n'
natural = """        val selfWhatsApp = Regex("(?i)^(?:send|message)\\\\s+(.+?)\\\\s+to\\\\s+(?:myself|me)\\\\s+(?:on\\\\s+)?whatsapp$").find(command.trim())
        if (selfWhatsApp != null) {
            confirmWhatsAppDraft(selfWhatsApp.groupValues[1].trim())
            return
        }

"""
if "val selfWhatsApp = Regex" not in source and marker in source:
    source = source.replace(marker, natural + marker, 1)

# Launch target apps via a package-scoped launcher intent, with a clear visible result.
start = source.find('    private fun launchApp(packageName: String, appName: String) {')
end = source.find('    private fun reply(message: String) {', start)
if start >= 0 and end > start:
    launch = """    private fun launchApp(packageName: String, appName: String) {
        try {
            val launch = packageManager.getLaunchIntentForPackage(packageName)
                ?: Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setPackage(packageName)
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            startActivity(launch)
            status.text = "Opening $appName"
            appendLine("ULTRON: Opening $appName.")
            speak("Opening $appName")
        } catch (e: Exception) {
            status.text = "$appName could not be opened"
            reply("$appName could not be opened. Check that it is installed and enabled.")
        }
    }

"""
    source = source[:start] + launch + source[end:]

activity.write_text(source)


# ULTRON messaging composer: offer editable tone suggestions before handing
# a WhatsApp draft to the existing explicit-approval flow. These are offline
# starter suggestions; no message is sent automatically and no cloud AI is implied.
activity = root / "java/com/jarvisai/mobile/MainActivity.kt"
source = activity.read_text()
if "private fun showMessageSuggestions(" not in source:
    method = r"""
    private fun showMessageSuggestions(original: String) {
        val editor = EditText(this).apply {
            setText(original)
            setSelection(text.length)
            hint = "Edit your message"
            minLines = 2
            maxLines = 5
            inputType = android.text.InputType.TYPE_CLASS_TEXT or
                android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or
                android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE
        }
        val options = arrayOf("Keep original", "Friendly", "Polite", "Professional", "Shorter")
        val layout = android.widget.LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 12, 48, 8)
            addView(editor)
            val note = android.widget.TextView(this@MainActivity).apply {
                text = "Choose a tone to get a suggested draft, then edit it before continuing."
                textSize = 13f
                setPadding(0, 12, 0, 8)
            }
            addView(note)
            val choices = android.widget.RadioGroup(this@MainActivity).apply {
                orientation = RadioGroup.VERTICAL
            }
            options.forEachIndexed { index, label ->
                choices.addView(android.widget.RadioButton(this@MainActivity).apply {
                    id = android.view.View.generateViewId()
                    text = label
                    tag = index
                    if (index == 0) isChecked = true
                })
            }
            addView(choices)
            choices.setOnCheckedChangeListener { group, checkedId ->
                val selected = group.findViewById<RadioButton>(checkedId)?.tag as? Int ?: 0
                val raw = original.trim().replace(Regex("\\s+"), " ")
                val suggested = when (selected) {
                    1 -> if (raw.startsWith("Hey", true) || raw.startsWith("Hi", true)) raw else "Hey! $raw"
                    2 -> if (raw.contains("please", true) || raw.contains("thank you", true)) raw else "Could you please $raw"
                    3 -> if (raw.startsWith("Hello", true)) raw else "Hello, $raw"
                    4 -> raw.replace(Regex("[.!?]+$"), "").take(140).let { if (it.isBlank()) raw else it }
                    else -> original
                }
                editor.setText(suggested)
                editor.setSelection(editor.text.length)
            }
        }
        AlertDialog.Builder(this)
            .setTitle("ULTRON text suggestions")
            .setView(layout)
            .setNegativeButton("Cancel", null)
            .setNeutralButton("Use draft") { _, _ ->
                val chosen = editor.text.toString().trim()
                if (chosen.isNotBlank()) confirmWhatsAppDraft(chosen)
                else reply("The message is empty.")
            }
            .setPositiveButton("Continue") { _, _ ->
                val chosen = editor.text.toString().trim()
                if (chosen.isNotBlank()) confirmWhatsAppDraft(chosen)
                else reply("The message is empty.")
            }
            .show()
    }

"""
    marker = "    private fun confirmWhatsAppDraft("
    if marker not in source:
        raise SystemExit("WhatsApp draft method not found; refusing to patch messaging suggestions blindly.")
    source = source.replace(marker, method + marker, 1)
    source = source.replace("confirmWhatsAppDraft(selfWhatsApp.groupValues[1].trim())",
                            "showMessageSuggestions(selfWhatsApp.groupValues[1].trim())", 1)
    source = source.replace("confirmWhatsAppDraft(payload)",
                            "showMessageSuggestions(payload)", 1)
    activity.write_text(source)
    print("Offline editable messaging tone suggestions added before WhatsApp approval.")

# Explicit package visibility for the supported apps; this is not broad package access.
manifest = root / "AndroidManifest.xml"
m = manifest.read_text()
if '<queries>' not in m:
    query_block = """    <queries>
        <package android:name="com.whatsapp" />
        <package android:name="com.whatsapp.w4b" />
        <package android:name="com.spotify.music" />
        <package android:name="com.google.android.youtube" />
        <package android:name="com.android.chrome" />
    </queries>
"""
    m = m.replace('    <application', query_block + '    <application', 1)
else:
    for package in ["com.whatsapp", "com.whatsapp.w4b", "com.spotify.music", "com.google.android.youtube", "com.android.chrome"]:
        tag = f'<package android:name="{package}" />'
        if tag not in m:
            m = m.replace('    </queries>', '        ' + tag + '\\n    </queries>', 1)
manifest.write_text(m)
print("ULTRON command reliability patch applied; Accessibility remains disabled.")
