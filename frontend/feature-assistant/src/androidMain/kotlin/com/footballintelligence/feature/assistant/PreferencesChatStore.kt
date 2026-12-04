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
 * not found, and is wiped on the next read (ADR 038). A save is kept only for
 * the session that loaded the chat, so an answer finishing after sign-out never
 * lands under the next account. The file holds nothing else, hence clear().
 */
class PreferencesChatStore(
    private val prefs: SharedPreferences,
    private val session: AuthSession,
) : ChatStore {

    private var owner: String? = null

    override fun load(): SavedChat? {
        val key = key().also { owner = it }
        val text = prefs.getString(key, null)
        if (text == null) clear()
        return text?.let(::savedChatFromJson)
    }

    override fun save(chat: SavedChat) {
        val key = key().takeIf { it == owner } ?: return
        prefs.edit().clear().putString(key, chat.toJson()).apply()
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
