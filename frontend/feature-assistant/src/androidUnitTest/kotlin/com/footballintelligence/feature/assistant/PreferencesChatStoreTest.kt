package com.footballintelligence.feature.assistant

import android.content.SharedPreferences
import com.footballintelligence.core.model.ChatMessage
import com.footballintelligence.core.model.MessageRole
import com.footballintelligence.core.model.SavedChat
import com.footballintelligence.core.model.TokenStore
import com.footballintelligence.core.network.AuthSession
import io.mockk.every
import io.mockk.mockk
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test
import java.security.MessageDigest

class PreferencesChatStoreTest {
    private val values = mutableMapOf<String, String>()
    private val editor = mockk<SharedPreferences.Editor>(relaxed = true)
    private val prefs = mockk<SharedPreferences>()
    private val tokens = object : TokenStore {
        override fun load() = "A"
        override fun save(token: String) = Unit
        override fun clear() = Unit
    }
    private val session = AuthSession(tokens)
    private val chat = SavedChat("c", 1L, listOf(ChatMessage(role = MessageRole.USER, text = "Q")))

    init {
        every { prefs.edit() } returns editor
        every { prefs.getString(any(), null) } answers { values[firstArg()] }
        every { editor.putString(any(), any()) } answers {
            values[firstArg()] = secondArg()
            editor
        }
        every { editor.clear() } answers {
            values.clear()
            editor
        }
    }

    @Test
    fun `the session that saved the chat gets it back`() {
        val store = PreferencesChatStore(prefs, session)
        store.load()
        store.save(chat)
        assertEquals(chat, store.load())
    }

    @Test
    fun `another session never sees the chat and it is wiped`() {
        PreferencesChatStore(prefs, session).apply { load() }.save(chat)
        session.signOut()
        session.signIn("B")
        assertNull(PreferencesChatStore(prefs, session).load())
        assertEquals(emptyMap<String, String>(), values)
    }

    @Test
    fun `the token itself is never written`() {
        PreferencesChatStore(prefs, session).apply { load() }.save(chat)
        val digest = MessageDigest.getInstance("SHA-256").digest("A".toByteArray())
        assertEquals(setOf("chat:" + digest.joinToString("") { "%02x".format(it) }), values.keys)
    }

    @Test
    fun `a save after the session changed is dropped`() {
        val store = PreferencesChatStore(prefs, session).apply { load() }
        session.signOut()
        session.signIn("B")
        store.save(chat)
        assertNull(PreferencesChatStore(prefs, session).load())
    }

    @Test
    fun `clear removes the chat`() {
        val store = PreferencesChatStore(prefs, session).apply { load() }
        store.save(chat)
        store.clear()
        assertNull(store.load())
    }
}
