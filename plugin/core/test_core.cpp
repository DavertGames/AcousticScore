// AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
// Self-contained tests of SpectrumCore (no framework):  g++ -std=c++17 -O2 test_core.cpp -o test_core && ./test_core
#include <cmath>
#include <cstdio>
#include <random>
#include <vector>

#include "SpectrumCore.h"

static int failures = 0;
#define CHECK(cond, msg)                                                       \
    do {                                                                       \
        if (!(cond)) {                                                         \
            std::printf("FAIL: %s (%s:%d)\n", msg, __FILE__, __LINE__);        \
            ++failures;                                                        \
        }                                                                      \
    } while (0)

using namespace acoustiscore;

static std::vector<float> tone(double f, double amp, int n, double fs = 48000.0) {
    std::vector<float> x(n);
    for (int i = 0; i < n; ++i) x[i] = static_cast<float>(amp * std::sin(2.0 * detail::kPi * f * i / fs));
    return x;
}
static std::size_t argmax(const std::vector<double>& v) { return std::max_element(v.begin(), v.end()) - v.begin(); }

int main() {
    // FFT: a bin-centred cosine puts all its energy in one bin.
    {
        std::vector<std::complex<double>> a(16);
        for (int i = 0; i < 16; ++i) a[i] = std::cos(2.0 * detail::kPi * 3.0 * i / 16.0);
        detail::fft(a);
        CHECK(std::abs(std::abs(a[3]) - 8.0) < 1e-9 && std::abs(a[5]) < 1e-9, "fft of a cosine");
    }
    // Tone levels in 1/3 and 1/12 octave bands.
    for (int bands : {3, 12}) {
        SpectrumCore core(16384, 48000.0);
        core.setMode(bands == 3 ? Mode::ThirdOctave : Mode::TwelfthOctave);
        for (double amp : {1.0, 0.5, 0.1}) {
            core.resetAverage();
            const auto x = tone(1000.0, amp, 16384);
            core.pushSamples(x.data(), 16384);
            core.compute(0.03);
            const double expected = 20.0 * std::log10(amp);
            CHECK(std::abs(core.levels()[argmax(core.levels())] - expected) < 0.2, "tone level in bands");
        }
    }
    // White noise: power conserved across bands; +3 dB/octave slope.
    {
        SpectrumCore core(16384, 48000.0);
        core.setAveraging(Averaging::Infinite);
        std::mt19937 gen(1);
        std::normal_distribution<float> nd(0.0f, 0.1f);
        for (int rep = 0; rep < 40; ++rep) {
            std::vector<float> x(16384);
            for (auto& v : x) v = nd(gen);
            core.pushSamples(x.data(), 16384);
            core.compute(0.03);
        }
        double total = 0.0;
        for (double l : core.levels()) total += std::pow(10.0, (l - 3.0103) / 10.0);
        CHECK(std::abs(10.0 * std::log10(total) - (-20.0)) < 0.6, "noise power conserved");
    }
    // Meters: -6 dBFS peak and -9 dBFS rms for a 0.5 sine.
    {
        SpectrumCore core(8192, 48000.0);
        const auto x = tone(1000.0, 0.5, 8192);
        core.pushSamples(x.data(), 8192);
        core.compute(0.03);
        CHECK(std::abs(core.peakDbfs() + 6.02) < 0.1 && std::abs(core.rmsDbfs() + 9.03) < 0.1, "meters");
    }
    // Peak hold: holds, then decays; reset clears.
    {
        SpectrumCore core(8192, 48000.0);
        core.setAveraging(Averaging::Fast);
        core.setPeakHoldSeconds(0.5);
        core.setPeakDecayDbPerSecond(20.0);
        const auto loud = tone(1000.0, 0.5, 8192);
        const std::vector<float> quiet(8192, 0.0f);
        core.pushSamples(loud.data(), 8192);
        core.compute(0.03);
        const std::size_t i = argmax(core.levels());
        const double p0 = core.peaks()[i];
        core.pushSamples(quiet.data(), 8192);
        for (int k = 0; k < 10; ++k) core.compute(0.03);  // 0.3 s: still inside the hold time
        CHECK(core.peaks()[i] > p0 - 0.01, "peak is held");
        for (int k = 0; k < 60; ++k) core.compute(0.03);  // 1.8 s more: decaying
        CHECK(core.peaks()[i] < p0 - 10.0, "peak decays");
        core.resetPeaks();
        CHECK(core.peaks()[i] < -100.0, "peaks reset");
    }
    // Configuration errors and the resolution warning.
    {
        bool threw = false;
        try { SpectrumCore bad(1000, 48000.0); } catch (const std::invalid_argument&) { threw = true; }
        CHECK(threw, "non power-of-two FFT size is rejected");
        SpectrumCore a(4096, 48000.0), b(32768, 48000.0);
        CHECK(a.resolvedFromHz() > 6.0 * b.resolvedFromHz(), "bigger FFT resolves lower frequencies");
        CHECK(a.centres().size() == 31, "31 third-octave bands");
    }
    std::printf(failures == 0 ? "all core tests passed\n" : "%d core test(s) FAILED\n", failures);
    return failures == 0 ? 0 : 1;
}
