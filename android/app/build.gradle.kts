plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("com.chaquo.python")
}

val jamendoClientId = (project.findProperty("JARVIS_JAMENDO_CLIENT_ID") as String?) ?: ""
val escapedJamendoClientId = jamendoClientId.replace("\\", "\\\\").replace("\"", "\\\"")

android {
    namespace = "com.jarvis.app"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.jarvis.privateassistant"
        minSdk = 24
        targetSdk = 36
        versionCode = 705
        versionName = "7.0.5-dev"
        buildConfigField("String", "JARVIS_JAMENDO_CLIENT_ID", "\"$escapedJamendoClientId\"")
        ndk {
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
    }

    buildFeatures {
        buildConfig = true
        compose = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

chaquopy {
    defaultConfig {
        version = "3.12"
        pip {
            options("--retries", "5", "--timeout", "60", "--verbose")
            install("requests==2.32.5")
            install("charset-normalizer==3.4.4")
            install("idna==3.11")
            install("urllib3==2.6.3")
            install("certifi==2026.11.20")
        }
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2026.12.00")
    implementation(composeBom)

    implementation("androidx.core:core-ktx:1.17.0")
    implementation("androidx.activity:activity-compose:1.13.0")
    implementation("androidx.compose.animation:animation")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    debugImplementation("androidx.compose.ui:ui-tooling")

    implementation("androidx.media3:media3-exoplayer:1.11.1")
    implementation("androidx.media3:media3-session:1.11.1")
}
