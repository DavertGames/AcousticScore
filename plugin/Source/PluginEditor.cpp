// AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
#include "PluginEditor.h"

#include <algorithm>
#include <cmath>

namespace
{
// UTF-8 written with escapes; the literals are split so that a hex escape never swallows the
// following letter ("\xad" + "a" would otherwise parse as one escape).
const juce::String kCredit (juce::CharPointer_UTF8 ("Made by David Garc" "\xc3\xad" "a (DavertBlaze) "
                                                    "\xc2\xb7" " Medell" "\xc3\xad" "n, Colombia "
                                                    "\xc2\xb7" " 2026"));
constexpr double kMinHz = 20.0;
constexpr double kMaxHz = 20000.0;
}  // namespace

RtaEditor::RtaEditor (RtaProcessor& p) : AudioProcessorEditor (&p), processor_ (p)
{
    modeBox_.addItem ("1/3 octave", 1);
    modeBox_.addItem ("1/6 octave", 2);
    modeBox_.addItem ("1/12 octave", 3);
    modeBox_.setSelectedId (1, juce::dontSendNotification);
    modeBox_.onChange = [this]
    {
        switch (modeBox_.getSelectedId())
        {
            case 2: bandsPerOctave_ = 6;  processor_.core().setMode (acoustiscore::Mode::SixthOctave); break;
            case 3: bandsPerOctave_ = 12; processor_.core().setMode (acoustiscore::Mode::TwelfthOctave); break;
            default: bandsPerOctave_ = 3; processor_.core().setMode (acoustiscore::Mode::ThirdOctave); break;
        }
    };

    averagingBox_.addItem ("Fast", 1);
    averagingBox_.addItem ("Slow", 2);
    averagingBox_.addItem ("Infinite", 3);
    averagingBox_.setSelectedId (1, juce::dontSendNotification);
    averagingBox_.onChange = [this]
    {
        const int id = averagingBox_.getSelectedId();
        processor_.core().setAveraging (id == 2 ? acoustiscore::Averaging::Slow
                                        : id == 3 ? acoustiscore::Averaging::Infinite
                                                  : acoustiscore::Averaging::Fast);
    };

    for (int n : { 4096, 8192, 16384, 32768 })
        fftBox_.addItem (juce::String (n) + " pts", n);
    fftBox_.setSelectedId (8192, juce::dontSendNotification);
    fftBox_.onChange = [this] { processor_.core().setFftSize (fftBox_.getSelectedId()); };

    peakToggle_.setToggleState (true, juce::dontSendNotification);
    peakToggle_.onClick = [this] { processor_.core().setPeakHold (peakToggle_.getToggleState()); };
    resetButton_.onClick = [this] { processor_.core().resetPeaks(); };

    for (juce::Component* c : std::initializer_list<juce::Component*> { &modeBox_, &averagingBox_, &fftBox_,
                                                                         &peakToggle_, &resetButton_ })
        addAndMakeVisible (c);

    setResizeLimits (640, 380, 2400, 1400);
    setResizable (true, true);
    setSize (920, 540);
    startTimerHz (30);
}

float RtaEditor::freqToX (double frequency, float width) noexcept
{
    const double f = std::clamp (frequency, kMinHz, kMaxHz);
    return static_cast<float> (std::log (f / kMinHz) / std::log (kMaxHz / kMinHz)) * width;
}

void RtaEditor::resized()
{
    auto area = getLocalBounds().reduced (14);
    auto bar = area.removeFromTop (30);
    modeBox_.setBounds (bar.removeFromLeft (120));
    bar.removeFromLeft (8);
    averagingBox_.setBounds (bar.removeFromLeft (100));
    bar.removeFromLeft (8);
    fftBox_.setBounds (bar.removeFromLeft (100));
    bar.removeFromLeft (14);
    peakToggle_.setBounds (bar.removeFromLeft (100));
    resetButton_.setBounds (bar.removeFromLeft (110));
    area.removeFromBottom (26);  // footer (credit line)
    plotArea_ = area.withTrimmedLeft (40).withTrimmedBottom (22).withTrimmedTop (10);
}

void RtaEditor::timerCallback()
{
    const double now = juce::Time::getMillisecondCounterHiRes();
    const double dt = lastTimeMs_ > 0.0 ? (now - lastTimeMs_) / 1000.0 : 0.033;
    lastTimeMs_ = now;
    processor_.pump (dt);
    repaint();
}

void RtaEditor::paint (juce::Graphics& g)
{
    g.setGradientFill (juce::ColourGradient (juce::Colour (0xff12204a), 0.0f, 0.0f, juce::Colour (0xff070b16), 0.0f,
                                             static_cast<float> (getHeight()), false));
    g.fillAll();

    const auto plot = plotArea_.toFloat();
    g.setColour (juce::Colour (0xff0b1226));
    g.fillRoundedRectangle (plot, 8.0f);

    // Grid and labels.
    g.setFont (11.0f);
    const float span = rangeTop_ - rangeBottom_;
    for (int db = static_cast<int> (rangeBottom_); db <= static_cast<int> (rangeTop_); db += 10)
    {
        const float y = plot.getY() + plot.getHeight() * (rangeTop_ - static_cast<float> (db)) / span;
        g.setColour (juce::Colour (0x22789bff));
        g.drawHorizontalLine (static_cast<int> (y), plot.getX(), plot.getRight());
        g.setColour (juce::Colour (0xff6f7ca2));
        g.drawText (juce::String (db), static_cast<int> (plot.getX()) - 38, static_cast<int> (y) - 7, 34, 14,
                    juce::Justification::centredRight);
    }
    for (double f : { 20.0, 50.0, 100.0, 200.0, 500.0, 1000.0, 2000.0, 5000.0, 10000.0, 20000.0 })
    {
        const float x = plot.getX() + freqToX (f, plot.getWidth());
        g.setColour (juce::Colour (0x22789bff));
        g.drawVerticalLine (static_cast<int> (x), plot.getY(), plot.getBottom());
        g.setColour (juce::Colour (0xff8b97b8));
        const juce::String label = f >= 1000.0 ? juce::String (static_cast<int> (f / 1000.0)) + "k"
                                               : juce::String (static_cast<int> (f));
        g.drawText (label, static_cast<int> (x) - 20, static_cast<int> (plot.getBottom()) + 4, 40, 14,
                    juce::Justification::centred);
    }

    // Spectrum bars with peak-hold ticks.
    auto& core = processor_.core();
    const auto& centres = core.centres();
    const auto& levels = core.levels();
    const auto& peaks = core.peaks();
    const double half = std::pow (2.0, 1.0 / (2.0 * bandsPerOctave_));

    juce::ColourGradient bars (juce::Colour (0xff22d3ee), 0.0f, plot.getBottom(), juce::Colour (0xfff43f5e), 0.0f,
                               plot.getY(), false);
    bars.addColour (0.45, juce::Colour (0xff34d399));
    bars.addColour (0.75, juce::Colour (0xfffbbf24));

    {
    juce::Graphics::ScopedSaveState clipState (g);  // everything in this block is clipped to the plot
    g.reduceClipRegion (plotArea_);
    auto yOf = [&] (double db)
    {
        const float t = std::clamp ((static_cast<float> (db) - rangeBottom_) / span, 0.0f, 1.0f);
        return plot.getBottom() - t * plot.getHeight();
    };
    for (std::size_t i = 0; i < centres.size() && i < levels.size(); ++i)
    {
        const float x0 = plot.getX() + freqToX (centres[i] / half, plot.getWidth());
        const float x1 = plot.getX() + freqToX (centres[i] * half, plot.getWidth());
        const float w = std::max (x1 - x0 - (x1 - x0 > 5.0f ? 2.0f : 0.5f), 1.0f);
        const float y = yOf (levels[i]);
        g.setGradientFill (bars);
        g.fillRect (x0 + 1.0f, y, w, plot.getBottom() - y);
        g.setColour (juce::Colours::white.withAlpha (0.85f));
        g.fillRect (x0 + 1.0f, y, w, 1.5f);
        if (i < peaks.size())
        {
            g.setColour (juce::Colour (0xfffbbf24));
            g.fillRect (x0 + 1.0f, yOf (peaks[i]) - 1.0f, w, 2.0f);
        }
    }

    // Resolution warning: bands below this frequency are narrower than four FFT bins.
    const double resolved = core.resolvedFromHz();
    if (resolved > 25.0)
    {
        const float x = plot.getX() + freqToX (resolved, plot.getWidth());
        g.setColour (juce::Colour (0x88fbbf24));
        g.drawVerticalLine (static_cast<int> (x), plot.getY(), plot.getBottom());
        g.setFont (10.5f);
        g.drawText ("low resolution: raise FFT size", static_cast<int> (plot.getX()) + 6,
                    static_cast<int> (plot.getY()) + 4, 220, 14, juce::Justification::centredLeft);
    }

    }  // end of the clipped block

    // Meters (text) and credit.
    g.setColour (juce::Colour (0xffe8ecf8));
    g.setFont (12.0f);
    g.drawText ("peak " + juce::String (core.peakDbfs(), 1) + " dBFS   rms " + juce::String (core.rmsDbfs(), 1) + " dBFS",
                plotArea_.withHeight (18).withTrimmedRight (8), juce::Justification::centredRight);

    g.setColour (juce::Colour (0xffc6d1f0));
    g.setFont (13.0f);
    g.drawText (kCredit, getLocalBounds().removeFromBottom (24), juce::Justification::centred);
}
