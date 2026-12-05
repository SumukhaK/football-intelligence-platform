package com.footballintelligence.core.model

import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

/** The assistant conversation kept on the phone between app runs (ADR 038). */
@Serializable
data class SavedChat(
    val conversationId: String,
    /** When the last question was asked, for ADR 030's 30-minute idle reset. */
    val lastActivity: Long,
    val messages: List<ChatMessage>,
)

/** Where the conversation is kept on the phone; never on the server. */
interface ChatStore {
    /** The current session's saved chat, or null when there is none. */
    fun load(): SavedChat?

    /** Replaces the saved chat with [chat]. */
    fun save(chat: SavedChat)

    /** Forgets the saved chat. */
    fun clear()
}

/** A store that lasts only as long as the process: the default, and the tests' store. */
class MemoryChatStore : ChatStore {
    private var chat: SavedChat? = null

    override fun load(): SavedChat? = chat

    override fun save(chat: SavedChat) {
        this.chat = chat
    }

    override fun clear() {
        chat = null
    }
}

private val chatJson = Json { ignoreUnknownKeys = true }

/** [this] as text for storage. */
fun SavedChat.toJson(): String = chatJson.encodeToString(SavedChat.serializer(), this)

/** The chat stored as [text], or null when it can't be read (an older or damaged copy). */
fun savedChatFromJson(text: String): SavedChat? = try {
    chatJson.decodeFromString(SavedChat.serializer(), text)
} catch (_: SerializationException) {
    null
} catch (_: IllegalArgumentException) {
    null
}
