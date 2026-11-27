# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""AcoustiScore: measure, score, and improve your loudspeaker with DSP.

The package is organised as a pipeline::

    signals -> capture -> analysis -> scoring -> report
                  ^
              simulation (virtual loudspeaker, no hardware needed)

Importing the package never touches audio hardware: ``sounddevice`` is only
imported lazily by :class:`acoustiscore.capture.hardware.HardwareBackend`.
"""

from ._version import __version__

__all__ = ["__version__"]
