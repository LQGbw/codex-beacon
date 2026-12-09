"""Cocoa menu bar integrated with Tk's macOS event loop (main thread)."""
from io import BytesIO

import AppKit as A
from Foundation import NSData, NSObject


class MenuTarget(NSObject):
    def performItem_(self, sender):
        self.commands[sender.tag()]()


class MacMenu:
    def __init__(self, entries):
        app = A.NSApplication.sharedApplication()
        app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
        self.item = A.NSStatusBar.systemStatusBar().statusItemWithLength_(A.NSSquareStatusItemLength)
        self.target = MenuTarget.alloc().init()
        self.target.commands = [fn for _, fn in entries]
        self.menu = A.NSMenu.alloc().init()
        for idx, (title, _) in enumerate(entries):
            item = self.menu.addItemWithTitle_action_keyEquivalent_(title, "performItem:", "")
            item.setTag_(idx)
            item.setTarget_(self.target)
        self.item.setMenu_(self.menu)

    def set_image(self, image):
        buf = BytesIO()
        image.save(buf, format="PNG")
        raw = buf.getvalue()
        data = NSData.dataWithBytes_length_(raw, len(raw))
        icon = A.NSImage.alloc().initWithData_(data)
        icon.setSize_((18, 18))
        self.item.button().setImage_(icon)

    icon = property(fset=set_image)

    def set_title(self, title):
        self.item.button().setToolTip_(title)

    title = property(fset=set_title)

    def stop(self):
        A.NSStatusBar.systemStatusBar().removeStatusItem_(self.item)
