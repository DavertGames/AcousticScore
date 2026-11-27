// AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
// Reads raw little-endian float32 mono samples on stdin, prints one analysis frame.
//   core_cli <sample_rate> <fft_size> <bands_per_octave: 3|6|12> < samples.f32
// Used by tests/test_plugin_core.py to compare the C++ core with the Python analyzer.
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "SpectrumCore.h"

int main(int argc, char** argv) {
    if (argc != 4) {
        std::fprintf(stderr, "usage: core_cli <sample_rate> <fft_size> <3|6|12>\n");
        return 2;
    }
    const double fs = std::atof(argv[1]);
    const int fft = std::atoi(argv[2]);
    const int bands = std::atoi(argv[3]);
    std::vector<float> samples;
    float buf[4096];
    std::size_t got;
    while ((got = std::fread(buf, sizeof(float), 4096, stdin)) > 0) samples.insert(samples.end(), buf, buf + got);

    acoustiscore::SpectrumCore core(fft, fs);
    core.setMode(bands == 12 ? acoustiscore::Mode::TwelfthOctave
                 : bands == 6 ? acoustiscore::Mode::SixthOctave
                              : acoustiscore::Mode::ThirdOctave);
    core.pushSamples(samples.data(), static_cast<int>(samples.size()));
    core.compute(0.03);
    for (std::size_t b = 0; b < core.centres().size(); ++b)
        std::printf("%.6f %.6f %.6f\n", core.centres()[b], core.levels()[b], core.peaks()[b]);
    std::printf("meters %.6f %.6f %.6f\n", core.peakDbfs(), core.rmsDbfs(), core.resolvedFromHz());
    return 0;
}
