plugins {
  alias(libs.plugins.android.application)
  alias(libs.plugins.compose.compiler)
  alias(libs.plugins.kotlin.serialization)
}

android {
  namespace = "com.eroldizdar.mediaviewer"
  compileSdk = 36
  defaultConfig {
    applicationId = "com.eroldizdar.mediaviewer"
    minSdk = 24
    targetSdk = 36
    versionCode = 27
    versionName = "1.6.1"
  }

  signingConfigs {
    create("release") {
      val keystoreFile = file("release.keystore")
      if (keystoreFile.exists()) {
        storeFile = keystoreFile
        storePassword = "mediaviewer2026"
        keyAlias = "mediaviewer"
        keyPassword = "mediaviewer2026"
      }
    }
  }

  buildTypes {
    release {
      isMinifyEnabled = false
      proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
      val keystoreFile = file("release.keystore")
      if (keystoreFile.exists()) {
        signingConfig = signingConfigs.getByName("release")
      }
    }
  }
  compileOptions {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
  }
  buildFeatures {
    compose = true
    aidl = false
    buildConfig = true
    shaders = false
  }

  packaging {
    resources {
      excludes += "/META-INF/{AL2.0,LGPL2.1}"
    }
  }

  lint {
    abortOnError = false
    checkReleaseBuilds = false
    disable += "InvalidFragmentVersionForActivityResult"
  }
}

kotlin {
  jvmToolchain(17)
}

dependencies {
  val composeBom = platform(libs.androidx.compose.bom)
  implementation(composeBom)
  androidTestImplementation(composeBom)

  // Core Android dependencies
  implementation(libs.androidx.core.ktx)
  implementation(libs.androidx.lifecycle.runtime.ktx)
  implementation(libs.androidx.activity.compose)

  // Arch Components
  implementation(libs.androidx.lifecycle.runtime.compose)
  implementation(libs.androidx.lifecycle.viewmodel.compose)

  // Compose
  implementation(libs.androidx.compose.ui)
  implementation(libs.androidx.compose.ui.tooling.preview)
  implementation(libs.androidx.compose.material3)
  implementation(libs.androidx.compose.material.icons.extended)
  // Tooling
  debugImplementation(libs.androidx.compose.ui.tooling)
  // Instrumented tests
  androidTestImplementation(libs.androidx.compose.ui.test.junit4)
  debugImplementation(libs.androidx.compose.ui.test.manifest)

  // Local tests: jUnit, coroutines, Android runner
  testImplementation(libs.junit)
  testImplementation(libs.kotlinx.coroutines.test)

  // Instrumented tests: jUnit rules and runners
  androidTestImplementation(libs.androidx.test.core)
  androidTestImplementation(libs.androidx.test.ext.junit)
  androidTestImplementation(libs.androidx.test.runner)
  androidTestImplementation(libs.androidx.test.espresso.core)

  // Navigation
  implementation(libs.androidx.navigation3.ui)
  implementation(libs.androidx.navigation3.runtime)
  implementation(libs.androidx.lifecycle.viewmodel.navigation3)

  // Media3 (ExoPlayer for ultra-fast, universal video, audio & network streaming playback)
  implementation(libs.media3.exoplayer)
  implementation(libs.media3.exoplayer.hls)
  implementation(libs.media3.exoplayer.rtsp)
  implementation(libs.media3.exoplayer.dash)
  implementation(libs.media3.ui)
  implementation(libs.media3.session)
  // FFmpeg software audio decoder (AC3, E-AC3, DTS, TrueHD, MP2, etc.) for devices lacking hardware audio decoders
  implementation("org.jellyfin.media3:media3-ffmpeg-decoder:1.5.0+1")

  // Coil (Async image/video/gif/svg loading for Jetpack Compose)
  implementation(libs.coil.compose)
  implementation(libs.coil.video)
  implementation(libs.coil.gif)
  implementation(libs.coil.svg)

  // Google Mobile Ads (AdMob)
  implementation(libs.play.services.ads)

  // Fragment KTX (Activity Result & Compose interop)
  implementation("androidx.fragment:fragment-ktx:1.8.6")
}
