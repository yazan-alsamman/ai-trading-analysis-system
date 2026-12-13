plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
    // R10a: FCM. لازم app/google-services.json (كل مطوّر بيحط نسختو، ما بينرفع عالـ git)
    id("com.google.gms.google-services")
}

android {
    namespace = "com.example.trading_app"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
        // R10a: flutter_local_notifications بدها desugaring
        isCoreLibraryDesugaringEnabled = true
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_17.toString()
    }

    defaultConfig {
        // A1 (2026-12-13): الـ id النهائي، Firebase مسجّل عليه. ما بيتغيّر أبداً.
        // الـ namespace ضل com.example.trading_app (بس لـ R / MainActivity)، ما إلو علاقة بالـ id.
        applicationId = "blog.triad.trading"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    buildTypes {
        release {
            // TODO: Add your own signing config for the release build.
            // Signing with the debug keys for now, so `flutter run --release` works.
            signingConfig = signingConfigs.getByName("debug")
        }
    }
}

flutter {
    source = "../.."
}

dependencies {
    // R10a: flutter_local_notifications (قناة الإشعارات `signals`)
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}
