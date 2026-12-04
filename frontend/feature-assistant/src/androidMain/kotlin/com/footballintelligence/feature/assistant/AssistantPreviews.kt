package com.footballintelligence.feature.assistant

import androidx.compose.runtime.Composable
import androidx.compose.ui.tooling.preview.Preview
import com.footballintelligence.core.model.ChatMessage
import com.footballintelligence.core.model.MessageRole
import com.footballintelligence.core.model.SourceCitation
import com.footballintelligence.core.ui.PreviewSurface

private val sampleConversation = listOf(
    ChatMessage(role = MessageRole.USER, text = "Why does the model favour Arsenal at home?"),
    ChatMessage(
        role = MessageRole.ASSISTANT,
        text = "Arsenal's strength rating is the highest in the league, and they win 68% of home games.",
        sources = listOf(
            SourceCitation(source = "model_card.md", excerpt = "Elo rating", relevanceScore = 0.82),
            SourceCitation(source = "features.md", excerpt = "Home win rate", relevanceScore = 0.64),
        ),
        confidence = 0.74,
    ),
)

@Composable
private fun Assistant(state: AssistantUiState, isSending: Boolean = false, questionsLeft: Int? = null) {
    PreviewSurface {
        AssistantScreen(uiState = state, isSending = isSending, onSend = {}, questionsLeft = questionsLeft)
    }
}

@Preview
@Composable
private fun AssistantWelcomePreview() = Assistant(AssistantUiState.Idle)

@Preview
@Composable
private fun AssistantConversationPreview() = Assistant(AssistantUiState.Chatting(sampleConversation))

@Preview
@Composable
private fun AssistantQuestionsLeftPreview() =
    Assistant(AssistantUiState.Chatting(sampleConversation), questionsLeft = 3)

@Preview
@Composable
private fun AssistantBudgetUsedUpPreview() =
    Assistant(AssistantUiState.Chatting(sampleConversation), questionsLeft = 0)

@Preview
@Composable
private fun AssistantSendingPreview() = Assistant(
    AssistantUiState.Chatting(sampleConversation.dropLast(1)),
    isSending = true,
)

@Preview
@Composable
private fun AssistantUnavailablePreview() = Assistant(AssistantUiState.Unavailable("Ollama is not running."))

@Preview
@Composable
private fun AssistantStreamingPreview() = Assistant(
    AssistantUiState.Chatting(
        sampleConversation.dropLast(1) + ChatMessage(
            role = MessageRole.ASSISTANT,
            text = "Arsenal's strength rating is the **highest",
            isStreaming = true,
        ),
    ),
    isSending = true,
)

@Preview
@Composable
private fun AssistantStreamResetPreview() = Assistant(
    AssistantUiState.Chatting(
        sampleConversation.dropLast(1) + ChatMessage(role = MessageRole.ASSISTANT, text = "", isStreaming = true),
    ),
    isSending = true,
)

@Preview
@Composable
private fun AssistantInterruptedPreview() = Assistant(
    AssistantUiState.Chatting(
        sampleConversation.dropLast(1) + ChatMessage(
            role = MessageRole.ASSISTANT,
            text = "Arsenal's strength rating is the highest",
            interrupted = true,
        ),
    ),
)

@Preview
@Composable
private fun AssistantUnansweredPreview() = Assistant(
    AssistantUiState.Chatting(
        sampleConversation.dropLast(1) + ChatMessage(role = MessageRole.ASSISTANT, text = "", interrupted = true),
    ),
)
