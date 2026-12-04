import java.util.Properties

plugins {
    id("football.android.application")
    id("football.android.compose")
    alias(libs.plugins.google.services)
    alias(libs.plugins.firebase.crashlytics)
}

// Only the staging build reports crashes, with the Firebase config the owner
// keeps at src/staging/google-services.json, out of Git (ADR 028). The local
// build, and CI, which has no config, build without one.
googleServices {
    missingGoogleServicesStrategy =
        com.google.gms.googleservices.GoogleServicesPlugin.MissingGoogleServicesStrategy.IGNORE
}

// Addresses kept out of Git: a key in local.properties, or -P<name>=... on the
// command line, which wins.
val localProperties =
    Properties().apply {
        rootProject
            .file("local.properties")
            .takeIf { it.exists() }
            ?.reader()
            ?.use(::load)
    }

fun addressSetting(
    gradleName: String,
    fileKey: String,
    default: String,
): String = providers.gradleProperty(gradleName).orNull ?: localProperties.getProperty(fileKey, default)

// The staging API's HTTPS address: `staging.baseUrl` or -PstagingBaseUrl=...
val stagingBaseUrl: String = addressSetting("stagingBaseUrl", "staging.baseUrl", "")

// The local API: the emulator's alias for this PC by default. A real phone
// with `adb reverse tcp:8000 tcp:8000` needs `local.baseUrl=http://127.0.0.1:8000`.
val localBaseUrl: String = addressSetting("localBaseUrl", "local.baseUrl", "http://10.0.2.2:8000")

android {
    namespace = "com.footballintelligence.app"

    defaultConfig {
        applicationId = "com.footballintelligence.app"
        versionCode = 13
        versionName = "2.6.3"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    // local talks to the API on this PC (localBaseUrl above); staging is
    // a separate app beside it, pointed at the hosted staging API.
    flavorDimensions += "environment"
    productFlavors {
        create("local") {
            dimension = "environment"
            buildConfigField("String", "BASE_URL", "\"$localBaseUrl\"")
            // No Firebase config, so there is no app to upload R8 mappings to.
            configure<com.google.firebase.crashlytics.buildtools.gradle.CrashlyticsExtension> {
                mappingFileUploadEnabled = false
            }
        }
        create("staging") {
            dimension = "environment"
            applicationIdSuffix = ".stg"
            versionNameSuffix = "-stg"
            buildConfigField("String", "BASE_URL", "\"$stagingBaseUrl\"")
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }
}

dependencies {
    implementation(project(":core-common"))
    implementation(project(":core-model"))
    implementation(project(":core-network"))
    implementation(project(":core-design-system"))
    implementation(project(":core-navigation"))
    implementation(project(":core-ui"))
    implementation(project(":feature-home"))
    implementation(project(":feature-prediction"))
    implementation(project(":feature-assistant"))
    implementation(project(":feature-settings"))
    implementation(project(":feature-team"))
    implementation(project(":feature-auth"))

    implementation(compose.runtime)
    implementation(compose.ui)
    implementation(compose.material3)
    implementation(compose.foundation)
    implementation(compose.materialIconsExtended)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.ktor.client.android)
    implementation(libs.koin.android)
    implementation(libs.koin.androidx.compose)
    implementation(libs.bundles.lifecycle.compose)
    implementation(libs.napier)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.core.splashscreen)
    implementation(libs.kotlinx.coroutines.android)

    "stagingImplementation"(platform(libs.firebase.bom))
    "stagingImplementation"(libs.firebase.crashlytics)

    testImplementation(libs.junit5.api)
    testRuntimeOnly(libs.junit5.engine)
}

tasks.withType<Test>().configureEach { useJUnitPlatform() }

// A staging APK with no address would install and then fail every request,
// so asking for one by name fails at once. `assembleDebug` and the like still
// build it with an empty address, so a local build needs no staging URL.
val stagingUrlIsSet = stagingBaseUrl.startsWith("https://")
val stagingRequested = gradle.startParameter.taskNames.any { it.contains("Staging") }
tasks
    .matching { it.name.matches(Regex("(assemble|bundle|install)Staging.*")) }
    .configureEach {
        // Local copies, so the action holds Booleans, not the build script.
        val urlIsSet = stagingUrlIsSet
        val requested = stagingRequested
        doFirst {
            check(urlIsSet || !requested) {
                "Set staging.baseUrl=https://... in frontend/local.properties"
            }
        }
    }
