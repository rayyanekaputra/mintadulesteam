# usage: receive games from another pc, start to finish
Output docs/demo/usage.gif
Source demo/common.tape
Set Height 1000

Hide
Type "source demo/env.sh && clear" Enter
Sleep 2s
Show

Type "mintadulesteam" Sleep 300ms Enter
Wait+Screen /what do you want to do/
Sleep 1s Enter
Wait+Screen /which pc/
Sleep 1s Enter
Wait+Screen /which games/
Sleep 1s
Space Sleep 500ms Down Sleep 400ms Space Sleep 500ms Down Sleep 400ms Space
Sleep 800ms Enter
Wait@60s /recheck\?/
Sleep 1s Enter
Wait /gamer@pc/
Sleep 3s
