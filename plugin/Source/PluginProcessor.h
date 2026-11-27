// AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
// JUCE audio processor: passes audio through and hands a mono mix to the spectrum core.
// NOTE: this JUCE layer has NOT been compiled in the project's sandbox (no JUCE, no network).
// The DSP it uses (core/SpectrumCore.h) is compiled and tested against the Python analyzer.
#pragma once

#include <array>
#include <atomic>
#include <vector>

#include <juce_audio_processors/juce_audio_processors.h>

#include "../core/SpectrumCore.h"

class RtaProcessor : public juce::AudioProcessor
{
public:
    RtaProcessor();
    ~RtaProcessor() override = default;

    void prepareToPlay (double sampleRate, int samplesPerBlock) override;
    void releaseResources() override {}
    bool isBusesLayoutSupported (const BusesLayout& layouts) const override;
    void processBlock (juce::AudioBuffer<float>&, juce::MidiBuffer&) override;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }

    const juce::String getName() const override { return "AcoustiScore RTA"; }
    bool acceptsMidi() const override { return false; }
    bool producesMidi() const override { return false; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 0.0; }

    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram (int) override {}
    const juce::String getProgramName (int) override { return {}; }
    void changeProgramName (int, const juce::String&) override {}

    void getStateInformation (juce::MemoryBlock&) override {}
    void setStateInformation (const void*, int) override {}

    // Message-thread API used by the editor: FIFO -> core, then analyse.
    void pump (double dtSeconds);
    acoustiscore::SpectrumCore& core() noexcept { return core_; }

private:
    static constexpr int kFifoSize = 1 << 16;
    juce::AbstractFifo fifo_ { kFifoSize };
    std::array<float, kFifoSize> fifoData_ {};
    std::atomic<double> sampleRate_ { 48000.0 };
    acoustiscore::SpectrumCore core_ { 8192, 48000.0 };

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (RtaProcessor)
};
