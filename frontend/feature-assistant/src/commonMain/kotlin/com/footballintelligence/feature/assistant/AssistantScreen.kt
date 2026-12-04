package com.footballintelligence.feature.assistant

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.footballintelligence.core.designsystem.GreenOnPrimary
import com.footballintelligence.core.model.ChatMessage
import com.footballintelligence.core.model.MessageRole
import com.footballintelligence.core.model.SourceCitation
import com.footballintelligence.core.ui.KickoffLoader
import com.footballintelligence.core.ui.appBarColors
import com.footballintelligence.core.ui.errorMessage
import com.footballintelligence.feature.assistant.resources.Res
import com.footballintelligence.feature.assistant.resources.answer_interrupted
import com.footballintelligence.feature.assistant.resources.assistant_title
import com.footballintelligence.feature.assistant.resources.cd_assistant_answering
import com.footballintelligence.feature.assistant.resources.cd_message_input
import com.footballintelligence.feature.assistant.resources.cd_send_message
import com.footballintelligence.feature.assistant.resources.confidence
import com.footballintelligence.feature.assistant.resources.input_placeholder
import com.footballintelligence.feature.assistant.resources.new_chat
import com.footballintelligence.feature.assistant.resources.questions_left
import com.footballintelligence.feature.assistant.resources.questions_used_up
import com.footballintelligence.feature.assistant.resources.retry
import com.footballintelligence.feature.assistant.resources.source_item
import com.footballintelligence.feature.assistant.resources.sources
import com.footballintelligence.feature.assistant.resources.unavailable_body
import com.footballintelligence.feature.assistant.resources.unavailable_title
import org.jetbrains.compose.resources.pluralStringResource
import org.jetbrains.compose.resources.stringResource

/** Multi-turn chat interface for the Football Intelligence Assistant. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AssistantScreen(
    uiState: AssistantUiState,
    isSending: Boolean,
    onSend: (String) -> Unit,
    modifier: Modifier = Modifier,
    actions: @Composable RowScope.() -> Unit = {},
    onNewChat: () -> Unit = {},
    questionsLeft: Int? = null,
    onRetry: () -> Unit = {},
) {
    Scaffold(
        topBar = {
            TopAppBar(
                colors = appBarColors(),
                title = { Text(stringResource(Res.string.assistant_title)) },
                actions = {
                    if (uiState is AssistantUiState.Chatting && !isSending) {
                        TextButton(onClick = onNewChat) {
                            Text(
                                stringResource(Res.string.new_chat),
                                color = GreenOnPrimary,
                            )
                        }
                    }
                    actions()
                },
            )
        },
        modifier = modifier,
    ) { padding ->
        when (uiState) {
            is AssistantUiState.Unavailable -> UnavailableContent(
                reason = uiState.reason,
                modifier = Modifier.padding(padding),
            )
            else -> ChatContent(
                messages = when (uiState) {
                    is AssistantUiState.Chatting -> uiState.messages
                    else -> emptyList()
                },
                isSending = isSending,
                onSend = onSend,
                questionsLeft = questionsLeft,
                onRetry = onRetry,
                modifier = Modifier.padding(padding),
            )
        }
    }
}

@Composable
private fun ChatContent(
    messages: List<ChatMessage>,
    isSending: Boolean,
    onSend: (String) -> Unit,
    questionsLeft: Int?,
    onRetry: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val listState = rememberLazyListState()
    var inputText by rememberSaveable { mutableStateOf("") }
    val inputDescription = stringResource(Res.string.cd_message_input)
    val sendDescription = stringResource(Res.string.cd_send_message)

    // Saved, so turning the phone keeps the reader's place instead of jumping again.
    var openedAtEnd by rememberSaveable { mutableStateOf(false) }
    val questionCount = messages.count { it.role == MessageRole.USER }
    var seenQuestions by rememberSaveable { mutableIntStateOf(questionCount) }

    // A streamed answer grows inside its bubble, so its length counts as a change too.
    val itemCount = chatItemCount(messages, isSending)
    LaunchedEffect(itemCount, messages.lastOrNull()?.text?.length) {
        if (messages.isEmpty()) return@LaunchedEffect
        val before = listState.layoutInfo
        val lastVisible = before.visibleItemsInfo.lastOrNull()?.index
        // Not ">": a new chat starts the count again from zero.
        val asked = questionCount != seenQuestions
        if (scrollsToEnd(openedAtEnd, asked, lastVisible, before.totalItemsCount)) {
            // The offset is clamped to the end, so a tall last bubble shows its bottom.
            listState.scrollToItem(itemCount - 1, scrollOffset = Int.MAX_VALUE)
        }
        // Only after the scroll, so a run cancelled mid-scroll tries again.
        seenQuestions = questionCount
        openedAtEnd = true
    }

    // The outer scaffolds already pad for the bars, so only the keyboard's
    // extra height is added and the message box stays above it.
    Column(modifier = modifier.fillMaxSize().imePadding()) {
        LazyColumn(
            modifier = Modifier.weight(1f),
            state = listState,
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (messages.isEmpty()) {
                item {
                    WelcomeMessage()
                }
            }
            items(shownMessages(messages)) { message ->
                // Only the latest interrupted answer can be asked again.
                val canRetry = message.interrupted && message === messages.last() && !isSending
                MessageBubble(message = message, canRetry = canRetry, onRetry = onRetry)
            }
            if (showTypingDots(isSending, messages)) {
                item {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Start) {
                        KickoffLoader(size = 36.dp, modifier = Modifier.padding(8.dp))
                    }
                }
            }
        }

        questionsLeft?.let { QuestionsLeft(it) }
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(8.dp),
            verticalAlignment = Alignment.Bottom,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            OutlinedTextField(
                value = inputText,
                onValueChange = { inputText = it },
                placeholder = { Text(stringResource(Res.string.input_placeholder)) },
                modifier = Modifier
                    .weight(1f)
                    .semantics { contentDescription = inputDescription },
                maxLines = 4,
                shape = RoundedCornerShape(24.dp),
            )
            IconButton(
                onClick = {
                    val text = inputText.trim()
                    if (text.isNotEmpty()) {
                        onSend(text)
                        inputText = ""
                    }
                },
                enabled = inputText.isNotBlank() && !isSending,
                modifier = Modifier.semantics { contentDescription = sendDescription },
            ) {
                Icon(Icons.AutoMirrored.Filled.Send, contentDescription = null)
            }
        }
    }
}

/** Today's allowance (ADR 036), so a used-up budget is never a surprise. */
@Composable
private fun QuestionsLeft(count: Int) {
    Text(
        text = if (count > 0) {
            pluralStringResource(Res.plurals.questions_left, count, count)
        } else {
            stringResource(Res.string.questions_used_up)
        },
        style = MaterialTheme.typography.labelMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        textAlign = TextAlign.Center,
        modifier = Modifier.fillMaxWidth().padding(top = 4.dp),
    )
}

@Composable
private fun MessageBubble(message: ChatMessage, canRetry: Boolean = false, onRetry: () -> Unit = {}) {
    val isUser = message.role == MessageRole.USER
    val answering = stringResource(Res.string.cd_assistant_answering)
    Row(
        modifier = Modifier.fillMaxWidth().answerSemantics(message, answering),
        horizontalArrangement = if (isUser) Arrangement.End else Arrangement.Start,
    ) {
        Column(
            modifier = Modifier.widthIn(max = 300.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            if (message.text.isNotEmpty() || !message.interrupted) BubbleText(message, isUser)
            if (message.interrupted) InterruptedNote(canRetry, onRetry)
            if (message.sources.isNotEmpty()) {
                SourcesSection(message.sources)
            }
            message.confidence?.let { conf ->
                Text(
                    stringResource(Res.string.confidence, (conf * 100).toInt()),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

/** The bubble itself: the question, the answer or a plain-language error. */
@Composable
private fun BubbleText(message: ChatMessage, isUser: Boolean) {
    Box(
        modifier = Modifier
            .clip(
                RoundedCornerShape(
                    topStart = 16.dp,
                    topEnd = 16.dp,
                    bottomStart = if (isUser) 16.dp else 4.dp,
                    bottomEnd = if (isUser) 4.dp else 16.dp,
                ),
            )
            .background(
                if (isUser) {
                    MaterialTheme.colorScheme.primary
                } else {
                    MaterialTheme.colorScheme.surfaceVariant
                },
            )
            .padding(12.dp),
    ) {
        val error = message.errorKind?.let { errorMessage(it, message.text) }
        Text(
            text = when {
                isUser -> AnnotatedString(message.text)
                error != null -> AnnotatedString(error)
                else -> formatAnswer(message.text, streaming = message.isStreaming)
            },
            color = if (isUser) {
                MaterialTheme.colorScheme.onPrimary
            } else {
                MaterialTheme.colorScheme.onSurfaceVariant
            },
            style = MaterialTheme.typography.bodyMedium,
        )
    }
}

/** "Answer interrupted", with Retry on the latest one (issue #232). */
@Composable
private fun InterruptedNote(canRetry: Boolean, onRetry: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(
            stringResource(Res.string.answer_interrupted),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (canRetry) {
            TextButton(onClick = onRetry) { Text(stringResource(Res.string.retry)) }
        }
    }
}

@Composable
private fun SourcesSection(sources: List<SourceCitation>) {
    Card(
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.secondaryContainer,
        ),
    ) {
        Column(
            modifier = Modifier.padding(8.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Text(stringResource(Res.string.sources), style = MaterialTheme.typography.labelSmall)
            sources.take(3).forEach { src ->
                Text(
                    stringResource(Res.string.source_item, src.source, (src.relevanceScore * 100).toInt()),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSecondaryContainer,
                )
            }
        }
    }
}

@Composable
private fun UnavailableContent(reason: String, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(stringResource(Res.string.unavailable_title), style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(8.dp))
        Text(
            stringResource(Res.string.unavailable_body, reason),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

/**
 * TalkBack reads a finished answer once; a growing one is only labelled.
 * The growing text is cleared from the tree, or TalkBack would focus it
 * instead of the label (issue #230).
 */
private fun Modifier.answerSemantics(message: ChatMessage, answering: String): Modifier =
    when (bubbleAccessibility(message)) {
        BubbleAccessibility.LABELLED_ANSWERING -> clearAndSetSemantics { contentDescription = answering }
        BubbleAccessibility.ANNOUNCED -> semantics { liveRegion = LiveRegionMode.Polite }
        BubbleAccessibility.PLAIN -> this
    }
