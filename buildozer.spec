[app]

# App title shown on the phone
title = Domino Advisor
# Package identifier (change to your own reverse-domain if you like)
package.name = dominoadvisor
package.domain = org.dominoadvisor

# Use current folder as the source
source.dir = .
source.include_extensions = py,ttf,png,txt
source.exclude_patterns = gui_pro.py,__pycache__,*.pyc,test_*.py,buildozer.spec

version = 0.1

# Kivy app
requirements = python3,kivy

# Phone: landscape, resizable, not fullscreen
orientation = landscape
fullscreen = 0

# Android settings
android.permissions =
android.api = 31
android.minapi = 21
android.build_tools_version = 33.0.2
android.ndk = 25b
android.archs = arm64-v8a
android.allow_backup = True
android.accept_sdk_license = True

p4a.bootstrap = sdl2
