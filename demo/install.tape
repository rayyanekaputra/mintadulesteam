# installation: download -> chmod -> move to path -> run
Output docs/demo/install.gif
Source demo/common.tape

Hide
Type "export DEMO_FRESH_INSTALL=1 && source demo/env.sh && cd ~/Downloads && clear" Enter
Sleep 2s
Show

Type "ls" Sleep 200ms Enter Sleep 900ms
Type "chmod +x mintadulesteam-linux-x86_64" Sleep 200ms Enter Sleep 600ms
Type "mv mintadulesteam-linux-x86_64 ~/.local/bin/mintadulesteam" Sleep 200ms Enter Sleep 600ms
Type "mintadulesteam" Sleep 300ms Enter
Wait+Screen /what do you want to do/
Sleep 2.5s
Hide
Ctrl+C
Sleep 500ms
