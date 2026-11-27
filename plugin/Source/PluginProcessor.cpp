// AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
#include "PluginProcessor.h"

#include "PluginEditor.h"

RtaProcessor::RtaProcessor()
    : AudioProcessor (BusesProperties()
                          .withInput ("Input", juce::AudioChannelSet::stereo(), true)
                          .withOutput ("Output", juce::AudioChannelSet::stereo(), true))
{
}

void RtaProcessor::prepareToPlay (double sampleRate, int /*samplesPerBlock*/)
{
    sampleRate_.store (sampleRate);
}

bool RtaProcessor::isBusesLayoutSupported (const BusesLayout& layouts) const
{
    const auto& out = layouts.getMainOutputChannelSet();
    if (out != juce::AudioChannelSet::mono() && out != juce::AudioChannelSet::stereo())
        return false;
    return out == layouts.getMainInputChannelSet();
}

void RtaProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer&)
{
    juce::ScopedNoDenormals noDenormals;
    const int numSamples = buffer.getNumSamples();
    const int numChannels = buffer.getNumChannels();

    if (numChannels > 0 && numSamples > 0)
    {
        int start1 = 0, size1 = 0, start2 = 0, size2 = 0;
        fifo_.prepareToWrite (numSamples, start1, size1, start2, size2);

        auto mixInto = [&] (int destination, int count, int sourceOffset)
        {
            for (int i = 0; i < count; ++i)
            {
                float sum = 0.0f;
                for (int ch = 0; ch < numChannels; ++ch)
                    sum += buffer.getReadPointer (ch)[sourceOffset + i];
                fifoData_[static_cast<size_t> (destination + i)] = sum / static_cast<float> (numChannels);
            }
        };
        if (size1 > 0) mixInto (start1, size1, 0);
        if (size2 > 0) mixInto (start2, size2, size1);
        fifo_.finishedWrite (size1 + size2);
    }

    // As a standalone application the input comes from a microphone: do not send it to the
    // speakers (feedback). Inside a DAW the audio is passed through untouched.
    if (wrapperType == wrapperType_Standalone)
        buffer.clear();
}

void RtaProcessor::pump (double dtSeconds)
{
    const double fs = sampleRate_.load();
    if (fs != core_.sampleRate())
        core_.setSampleRate (fs);

    const int ready = fifo_.getNumReady();
    if (ready > 0)
    {
        int start1 = 0, size1 = 0, start2 = 0, size2 = 0;
        fifo_.prepareToRead (ready, start1, size1, start2, size2);
        if (size1 > 0) core_.pushSamples (fifoData_.data() + start1, size1);
        if (size2 > 0) core_.pushSamples (fifoData_.data() + start2, size2);
        fifo_.finishedRead (size1 + size2);
    }
    core_.compute (dtSeconds);
}

juce::AudioProcessorEditor* RtaProcessor::createEditor()
{
    return new RtaEditor (*this);
}

// Entry point used by every plug-in format wrapper.
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new RtaProcessor();
}
