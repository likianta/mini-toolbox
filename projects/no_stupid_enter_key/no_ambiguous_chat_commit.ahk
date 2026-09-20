#Requires AutoHotkey v2.0

; Documentation
; RShift means Shift + Enter (the soft line break).
; RCtrl means just submit Sogou Input.

RShift::+Enter
;RCtrl:::Enter

global blockNextRCtrl := false

; InputHook is used only while we are waiting to see
; whether another key is pressed before the next RCtrl.
global watcher := InputHook("V")
watcher.KeyOpt("{All}", "N V")
watcher.OnKeyDown := OnWatcherKeyDown

RCtrl::
{
    global blockNextRCtrl, watcher

    ; We already handled one RCtrl and no other key
    ; has appeared since then: swallow this RCtrl.
    if blockNextRCtrl
    {
        blockNextRCtrl := false
        watcher.Stop()
        return
    }

    ; First RCtrl.
    blockNextRCtrl := true
    Send "{Enter}"

    ; Start watching for the next physical key.
    watcher.Start()
}

OnWatcherKeyDown(ih, vk, sc)
{
    global blockNextRCtrl, watcher

    ; Right Shift = VK 0xA1.
    ;
    ; Do not clear the state for another RCtrl.
    ; The RCtrl hotkey above will deal with it.
    if vk = 0xA1
        return

    ; Any other key cancels the "block next RCtrl" state.
    blockNextRCtrl := false
    watcher.Stop()
}
