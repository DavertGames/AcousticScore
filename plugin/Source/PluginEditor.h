// AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
#pragma once

#include <juce_audio_processors/juce_audio_processors.h>

#include "PluginProcessor.h"

// Real-time spectrum window: log-frequency bars with peak hold, level meters and the credit line.
class RtaEditor : public juce::AudioProcessorEditor, private juce::Timer
{
public:
    explicit RtaEditor (RtaProcessor&);
    ~RtaEditor() override { stopTimer(); }

    void paint (juce::Graphics&) override;
    void resized() override;

private:
    void timerCallback() override;
    static float freqToX (double frequency, float width) noexcept;

    RtaProcessor& processor_;
    juce::ComboBox modeBox_, averagingBox_, fftBox_;
    juce::ToggleButton peakToggle_ { "Peak hold" };
    juce::TextButton resetButton_ { "Reset peaks" };
    juce::Rectangle<int> plotArea_;
    double lastTimeMs_ = 0.0;
    int bandsPerOctave_ = 3;
    float rangeTop_ = 0.0f, rangeBottom_ = -100.0f;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (RtaEditor)
};
