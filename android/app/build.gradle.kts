plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

val jamendoClientId = (project.findProperty("JARVIS_JAMENDO_CLIENT_ID") as String?) ?: ""
val escapedJamendoClientId = jamendoClientId.replace("\\", "\\\\").replace("\"", "\\\"")

android {
    buildFeatures {
        buildConfig = true
    }
    namespace = "com.jarvis.app"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.jarvis.privateassistant"
        minSdk = 24
        targetSdk = 35
        versionCode = 703
        versionName = "7.0.3"
        buildConfigField("String", "JARVIS_JAMENDO_CLIENT_ID", "\"$escapedJamendoClientId\"")
        ndk {
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

chaquopy {
    defaultConfig {
        version = "3.12"
        pip {
            install("requests>=2.31,<3")
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.17.0")
    implementation("androidx.media3:media3-exoplayer:1.11.1")
    implementation("androidx.media3:media3-session:1.11.1")
}
