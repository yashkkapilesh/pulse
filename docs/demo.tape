# Record the README demo GIF with vhs (https://github.com/charmbracelet/vhs):
#   pip install -e . && vhs docs/demo.tape
Output docs/demo.gif
Set FontSize 16
Set Width 1200
Set Height 720
Set Theme "Catppuccin Mocha"
Set TypingSpeed 40ms

Type "pulse demo -o /tmp/pulse-demo"
Enter
Sleep 2s
Type "head -n 22 /tmp/pulse-demo/pulse-2026-12-05.md"
Enter
Sleep 6s
