import java.util.Properties

plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
    // R10a: FCM. لازم app/google-services.json (كل مطوّر بيحط نسختو، ما بينرفع عالـ git)
    id("com.google.gms.google-services")
}

// R10b: مفتاح التوقيع برّا الـ repo. android/key.properties (git-ignored) فيه
// storeFile / storePassword / keyAlias / keyPassword (الـ .jks برّا الـ repo، HANDOFF §4a R10b).
// مش موجود = release بيتوقّع بمفتاح الـ debug مع سطر تحذير واحد.
val keystorePropertiesFile = rootProject.file("key.properties")
val keystoreProperties = Properties().apply {
    if (keystorePropertiesFile.exists()) keystorePropertiesFile.inputStream().use { load(it) }
}
val hasReleaseKey = keystorePropertiesFile.exists()

fun keyProperty(name: String): String =
    keystoreProperties.getProperty(name)?.takeIf { it.isNotBlank() }
        ?: throw GradleException("android/key.properties: '$name' is missing")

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

    signingConfigs {
        if (hasReleaseKey) {
            create("release") {
                storeFile = file(keyProperty("storeFile"))
                storePassword = keyProperty("storePassword")
                keyAlias = keyProperty("keyAlias")
                keyPassword = keyProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            // R10b: مفتاح الـ release من key.properties؛ بدونو مفتاح الـ debug (مؤقت)
            signingConfig = signingConfigs.getByName(if (hasReleaseKey) "release" else "debug")
        }
    }
}

// R10b: تحذير واحد بس لما في بناء release بلا key.properties. على stderr (logger.error)
// لأن flutter build بيشغّل Gradle بـ -q وبيخبّي الـ WARN.
gradle.taskGraph.whenReady {
    if (!hasReleaseKey && allTasks.any { it.project == project && it.name.endsWith("Release") }) {
        logger.error("WARNING: release signed with the DEBUG key: create android/key.properties")
    }
}

flutter {
    source = "../.."
}

dependencies {
    // R10a: flutter_local_notifications (قناة الإشعارات `signals`)
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}
