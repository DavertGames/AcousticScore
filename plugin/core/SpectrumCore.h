// AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
// Header-only, dependency-free real-time spectrum core (C++17).
//
// Same algorithm as src/acoustiscore/gui/analyzer.py: Hann-windowed FFT, Parseval-normalised bin
// powers, fractional-octave band power by cumulative integration, levels in dBFS with a sine's
// peak = 0 dB, exponential averaging, peak hold with decay. The JUCE plugin only draws what this
// core computes; tests/test_plugin_core.py checks it against the Python implementation.
#pragma once

#include <algorithm>
#include <cmath>
#include <complex>
#include <cstddef>
#include <stdexcept>
#include <vector>

namespace acoustiscore {

enum class Mode { ThirdOctave = 3, SixthOctave = 6, TwelfthOctave = 12 };
enum class Averaging { Fast, Slow, Infinite };

namespace detail {
constexpr double kPi = 3.14159265358979323846;
constexpr double kFloorDb = -140.0;
constexpr double kMinHz = 20.0, kMaxHz = 20000.0;

inline bool isPowerOfTwo(int n) { return n >= 2 && (n & (n - 1)) == 0; }

// In-place iterative radix-2 FFT.
inline void fft(std::vector<std::complex<double>>& a) {
    const std::size_t n = a.size();
    for (std::size_t i = 1, j = 0; i < n; ++i) {  // bit reversal
        std::size_t bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) std::swap(a[i], a[j]);
    }
    for (std::size_t len = 2; len <= n; len <<= 1) {
        const double ang = -2.0 * kPi / static_cast<double>(len);
        const std::complex<double> wlen(std::cos(ang), std::sin(ang));
        for (std::size_t i = 0; i < n; i += len) {
            std::complex<double> w(1.0, 0.0);
            for (std::size_t k = 0; k < len / 2; ++k) {
                const auto u = a[i + k], v = a[i + k + len / 2] * w;
                a[i + k] = u + v;
                a[i + k + len / 2] = u - v;
                w *= wlen;
            }
        }
    }
}

// Linear interpolation of y(x) on an ascending grid (flat outside), like numpy.interp.
inline double interp(double x, const std::vector<double>& xs, const std::vector<double>& ys) {
    if (x <= xs.front()) return ys.front();
    if (x >= xs.back()) return ys.back();
    const auto it = std::upper_bound(xs.begin(), xs.end(), x);
    const std::size_t i = static_cast<std::size_t>(it - xs.begin());
    const double t = (x - xs[i - 1]) / (xs[i] - xs[i - 1]);
    return ys[i - 1] + t * (ys[i] - ys[i - 1]);
}
}  // namespace detail

class SpectrumCore {
public:
    explicit SpectrumCore(int fftSize = 8192, double sampleRate = 48000.0) {
        setSampleRate(sampleRate);
        setFftSize(fftSize);
    }

    // --- configuration (call from one thread only) -------------------------------------------
    void setSampleRate(double fs) {
        fs_ = fs;
        rebuild();
    }
    void setFftSize(int n) {
        if (!detail::isPowerOfTwo(n)) throw std::invalid_argument("FFT size must be a power of two");
        fftSize_ = n;
        rebuild();
    }
    void setMode(Mode m) {
        mode_ = m;
        rebuild();
    }
    void setAveraging(Averaging a) { averaging_ = a; }
    void setPeakHold(bool on) { peakHold_ = on; }
    void setPeakHoldSeconds(double s) { holdSeconds_ = s; }
    void setPeakDecayDbPerSecond(double d) { decayDbPerSecond_ = d; }

    void resetPeaks() {
        std::fill(peaks_.begin(), peaks_.end(), detail::kFloorDb);
        std::fill(holdTimer_.begin(), holdTimer_.end(), 0.0);
    }
    void resetAverage() {
        avgPower_.clear();
        avgCount_ = 0;
    }

    // --- data in -----------------------------------------------------------------------------
    void pushSamples(const float* x, int n) {
        for (int i = 0; i < n; ++i) {
            ring_[writePos_] = x[i];
            writePos_ = (writePos_ + 1) % ring_.size();
        }
    }

    // Analyse the most recent fftSize samples; dt = seconds since the previous call.
    void compute(double dt) {
        const std::size_t n = static_cast<std::size_t>(fftSize_);
        std::vector<std::complex<double>> buf(n);
        double peak = 0.0, sumSq = 0.0;
        const std::size_t meterN = std::min<std::size_t>(n, static_cast<std::size_t>(0.1 * fs_) + 1);
        for (std::size_t i = 0; i < n; ++i) {
            const double x = ring_[(writePos_ + ring_.size() - n + i) % ring_.size()];
            buf[i] = x * window_[i];
            if (i >= n - meterN) {
                peak = std::max(peak, std::abs(x));
                sumSq += x * x;
            }
        }
        detail::fft(buf);
        std::vector<double> power(n / 2 + 1);
        for (std::size_t k = 0; k < power.size(); ++k) {
            power[k] = std::norm(buf[k]) / (static_cast<double>(n) * winPower_);
            if (k != 0 && k != n / 2) power[k] *= 2.0;
        }
        updateAverage(power, dt);

        std::vector<double> cum(avgPower_.size() + 1, 0.0);
        for (std::size_t k = 0; k < avgPower_.size(); ++k) cum[k + 1] = cum[k] + avgPower_[k];
        for (std::size_t b = 0; b < centres_.size(); ++b) {
            const double band = detail::interp(hi_[b], binEdges_, cum) - detail::interp(lo_[b], binEdges_, cum);
            levels_[b] = std::max(10.0 * std::log10(std::max(band, 1e-30)) + 3.010299956639812, detail::kFloorDb);
        }
        updatePeaks(dt);
        peakDbfs_ = 20.0 * std::log10(std::max(peak, 1e-9));
        rmsDbfs_ = 20.0 * std::log10(std::max(std::sqrt(sumSq / static_cast<double>(meterN)), 1e-9));
    }

    // --- results -----------------------------------------------------------------------------
    const std::vector<double>& centres() const { return centres_; }
    const std::vector<double>& levels() const { return levels_; }
    const std::vector<double>& peaks() const { return peaks_; }
    double peakDbfs() const { return peakDbfs_; }
    double rmsDbfs() const { return rmsDbfs_; }
    int fftSize() const { return fftSize_; }
    double sampleRate() const { return fs_; }

    // Below this frequency a band is narrower than four FFT bins and under-reads tones.
    double resolvedFromHz() const {
        const double n = static_cast<double>(static_cast<int>(mode_));
        const double width = std::pow(2.0, 1.0 / (2.0 * n)) - std::pow(2.0, -1.0 / (2.0 * n));
        return 4.0 * (fs_ / fftSize_) / width;
    }

private:
    void rebuild() {
        const std::size_t n = static_cast<std::size_t>(fftSize_);
        window_.resize(n);
        winPower_ = 0.0;
        for (std::size_t i = 0; i < n; ++i) {  // periodic Hann, like scipy.signal.get_window
            window_[i] = 0.5 - 0.5 * std::cos(2.0 * detail::kPi * static_cast<double>(i) / static_cast<double>(n));
            winPower_ += window_[i] * window_[i];
        }
        ring_.assign(std::max<std::size_t>(n * 2, 65536), 0.0f);
        writePos_ = 0;
        const double df = fs_ / static_cast<double>(n);
        binEdges_.resize(n / 2 + 2);
        for (std::size_t k = 0; k < binEdges_.size(); ++k) binEdges_[k] = (static_cast<double>(k) - 0.5) * df;

        const double bands = static_cast<double>(static_cast<int>(mode_));
        const double half = std::pow(2.0, 1.0 / (2.0 * bands));
        centres_.clear();
        for (int k = -static_cast<int>(12 * bands); k <= static_cast<int>(6 * bands); ++k) {
            const double c = 1000.0 * std::pow(2.0, k / bands);
            if (c >= detail::kMinHz / half && c <= detail::kMaxHz * half) centres_.push_back(c);
        }
        lo_.resize(centres_.size());
        hi_.resize(centres_.size());
        for (std::size_t b = 0; b < centres_.size(); ++b) {
            lo_[b] = centres_[b] / half;
            hi_[b] = centres_[b] * half;
        }
        levels_.assign(centres_.size(), detail::kFloorDb);
        peaks_.assign(centres_.size(), detail::kFloorDb);
        holdTimer_.assign(centres_.size(), 0.0);
        resetAverage();
    }

    void updateAverage(const std::vector<double>& power, double dt) {
        if (avgPower_.empty()) {
            avgPower_ = power;
            avgCount_ = 1;
            return;
        }
        if (averaging_ == Averaging::Infinite) {
            ++avgCount_;
            for (std::size_t k = 0; k < power.size(); ++k) avgPower_[k] += (power[k] - avgPower_[k]) / avgCount_;
        } else {
            const double tau = averaging_ == Averaging::Fast ? 0.125 : 1.0;
            const double alpha = 1.0 - std::exp(-std::max(dt, 1e-3) / tau);
            for (std::size_t k = 0; k < power.size(); ++k) avgPower_[k] += alpha * (power[k] - avgPower_[k]);
        }
    }

    void updatePeaks(double dt) {
        for (std::size_t b = 0; b < levels_.size(); ++b) {
            if (!peakHold_) {
                peaks_[b] = levels_[b];
                continue;
            }
            if (levels_[b] >= peaks_[b]) {
                peaks_[b] = levels_[b];
                holdTimer_[b] = holdSeconds_;
            } else {
                holdTimer_[b] -= dt;
            }
            if (holdTimer_[b] <= 0.0) peaks_[b] = std::max(peaks_[b] - decayDbPerSecond_ * dt, detail::kFloorDb);
        }
    }

    double fs_ = 48000.0;
    int fftSize_ = 8192;
    Mode mode_ = Mode::ThirdOctave;
    Averaging averaging_ = Averaging::Fast;
    bool peakHold_ = true;
    double holdSeconds_ = 2.0, decayDbPerSecond_ = 12.0;

    std::vector<double> window_, binEdges_, centres_, lo_, hi_, levels_, peaks_, holdTimer_, avgPower_;
    std::vector<float> ring_;
    std::size_t writePos_ = 0;
    double winPower_ = 1.0, peakDbfs_ = detail::kFloorDb, rmsDbfs_ = detail::kFloorDb;
    long avgCount_ = 0;
};

}  // namespace acoustiscore
