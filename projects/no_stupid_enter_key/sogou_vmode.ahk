#Requires AutoHotkey v2.0
#SingleInstance Force

vMode := false


; RShift enters v-mode.
RShift::
{
    global vMode

    Send "v"
    ; Sleep 10
    Send ","
    vMode := true
}


; Only active while v-mode is enabled.
#HotIf vMode

Space::
{
    global vMode

    ; Remove the leading "v."
    Send "{Home}"
    ; Sleep 10
    Send "{Delete 2}"
    ; Sleep 10
    ; Commit the remaining Sogou composition.
    Send "{Enter}"

    vMode := false
}


; Cancel / terminate v-mode.
Esc::
{
    global vMode
    vMode := false

    Send "{Esc}"
}

Enter::
{
    global vMode
    vMode := false

    Send "{Enter}"
}

#HotIf