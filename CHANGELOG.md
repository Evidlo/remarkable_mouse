# 7.5.0 - 2026-12-16
- fix rM2 on software 3.27+ being detected as rM Pro (#108)
- fix cursor stuck at top-left corner in --pressure/--evdev mode (#107, #100)

# 7.4.0 - 2026-12-16
- GNOME Settings recognizes reMarkable as a Wacom tablet in --pressure mode on Linux (#26)
- fix hang on macOS when detecting monitors (#83)
- only package source files in sdist/wheel

# 7.3.0 - 2026-12-16
- merge Windows API support (--pressure) (#97)
- better device detection for rmpro (#96, #109, #94)
- logging bugfixes

# 7.2.1 - 2026-05-04
- merge rmpro support
- catch TypeError on unknown evdev codes
- improved performance on windows (#93)
- switch to pyproject.toml

# 7.1.0 - 2022-09-25
- fix stretching/fitting/filling/rotation in evdev mode
- fix evdev tilt
- try to read Host config from ~/.ssh/config
- report tablet size correct in 'libinput list-devices'

# 7.0.2 - 2022-04-26
- fix import errors on OSX/Windows

