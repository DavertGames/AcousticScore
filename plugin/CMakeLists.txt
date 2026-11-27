# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
# Real-time analyzer plug-in (VST3, AU on macOS, Standalone) built with JUCE.
#
#   cmake -S plugin -B build/plugin -DCMAKE_BUILD_TYPE=Release
#   cmake --build build/plugin --config Release
#
# Only the dependency-free DSP core can be built and tested without network access:
#   cmake -S plugin -B build/core -DACOUSTISCORE_BUILD_PLUGIN=OFF && cmake --build build/core && ctest --test-dir build/core
cmake_minimum_required(VERSION 3.22)
project(AcoustiScoreRTA VERSION 0.2.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
option(ACOUSTISCORE_BUILD_PLUGIN "Build the JUCE plug-in (downloads JUCE)" ON)

enable_testing()
add_executable(test_core core/test_core.cpp)
add_test(NAME spectrum_core COMMAND test_core)

if(ACOUSTISCORE_BUILD_PLUGIN)
    include(FetchContent)
    FetchContent_Declare(JUCE
        GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
        GIT_TAG 8.0.4
        GIT_SHALLOW ON)
    FetchContent_MakeAvailable(JUCE)

    set(ACOUSTISCORE_FORMATS Standalone VST3)
    if(APPLE)
        list(APPEND ACOUSTISCORE_FORMATS AU)
    endif()

    juce_add_plugin(AcoustiScoreRTA
        COMPANY_NAME "DavertBlaze"
        PRODUCT_NAME "AcoustiScore RTA"
        BUNDLE_ID com.davertblaze.acoustiscore.rta
        PLUGIN_MANUFACTURER_CODE Dvbz
        PLUGIN_CODE Acrt
        FORMATS ${ACOUSTISCORE_FORMATS}
        VST3_CATEGORIES Fx Analyzer
        IS_SYNTH FALSE
        NEEDS_MIDI_INPUT FALSE
        NEEDS_MIDI_OUTPUT FALSE
        IS_MIDI_EFFECT FALSE
        EDITOR_WANTS_KEYBOARD_FOCUS FALSE
        COPY_PLUGIN_AFTER_BUILD FALSE
        MICROPHONE_PERMISSION_ENABLED TRUE
        MICROPHONE_PERMISSION_TEXT "AcoustiScore RTA analyses the audio from your measurement microphone.")

    target_sources(AcoustiScoreRTA PRIVATE Source/PluginProcessor.cpp Source/PluginEditor.cpp)
    target_compile_definitions(AcoustiScoreRTA PUBLIC
        JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0)
    target_link_libraries(AcoustiScoreRTA
        PRIVATE juce::juce_audio_utils
        PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_lto_flags
               juce::juce_recommended_warning_flags)
endif()
