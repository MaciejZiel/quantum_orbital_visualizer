import os

# Widgets are created without a display; GL rendering itself is not tested here.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
