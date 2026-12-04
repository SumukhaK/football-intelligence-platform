package com.footballintelligence.feature.assistant

import android.content.SharedPreferences
import com.footballintelligence.core.model.ChatStore
import com.footballintelligence.core.model.SavedChat
import com.footballintelligence.core.model.savedChatFromJson
import com.footballintelligence.core.model.toJson
import com.footballintelligence.core.network.AuthSession
import java.security.MessageDigest

/**
 * Keeps the chat in this app's private preferences (app backup is off), under a
 * hash of the session token: after sign-out or another sign-in the old chat is
 * not found, and is wiped on the next read (ADR 038).
 */
class PreferencesChatStore(
    private val prefs: SharedPreferences,
    private val session: AuthSession,
) : ChatStore {

    override fun load(): SavedChat? {
        val text = prefs.getString(key(), null)
        if (text == null) clear()
        return text?.let(::savedChatFromJson)
    }

    override fun save(chat: SavedChat) {
        prefs.edit().clear().putString(key(), chat.toJson()).apply()
    }

    override fun clear() {
        prefs.edit().clear().apply()
    }

    private fun key(): String {
        val token = session.token.value.orEmpty().toByteArray()
        val digest = MessageDigest.getInstance("SHA-256").digest(token)
        return "chat:" + digest.joinToString("") { "%02x".format(it) }
    }
}
