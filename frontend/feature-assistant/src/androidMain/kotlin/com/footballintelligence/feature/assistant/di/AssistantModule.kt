package com.footballintelligence.feature.assistant.di

import android.content.Context
import com.footballintelligence.core.model.ChatStore
import com.footballintelligence.core.model.FavouriteTeamStore
import com.footballintelligence.feature.assistant.AssistantViewModel
import com.footballintelligence.feature.assistant.PreferencesChatStore
import com.footballintelligence.feature.assistant.repository.AssistantRepository
import com.footballintelligence.feature.assistant.repository.DefaultAssistantRepository
import org.koin.android.ext.koin.androidContext
import org.koin.androidx.viewmodel.dsl.viewModel
import org.koin.dsl.module

/** Koin DI module for the AI assistant chat feature. */
val assistantModule = module {
    single<AssistantRepository> { DefaultAssistantRepository(api = get()) }
    single<ChatStore> {
        PreferencesChatStore(androidContext().getSharedPreferences("assistant_chat", Context.MODE_PRIVATE), get())
    }
    viewModel {
        val favourites: FavouriteTeamStore = get()
        AssistantViewModel(repository = get(), favouriteTeam = favourites::load, chatStore = get())
    }
}
