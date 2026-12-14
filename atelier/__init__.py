"""LumiMotion Atelier - single portrait to local VTube Studio model."""

import os

# This CPU pipeline does not use OpenCL. Avoid starting an OpenCL driver in
# each worker thread, in particular on machines also running streaming tools.
os.environ.setdefault("OPENCV_OPENCL_RUNTIME", "disabled")

VERSION = "1.1.0"
