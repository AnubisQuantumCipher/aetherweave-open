"""Default distribution. The isolated Linux build replaces this module."""
PROFILE = "python-v1"


def invoke(*args):
    raise RuntimeError("No native kernel in this build")
