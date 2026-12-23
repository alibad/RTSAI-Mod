# Microsoft Store package

Windows warns about every unsigned download. Microsoft signs MSIX packages it publishes through the Store, so a Store
install shows no warning. This page is the state of that route on 23 December 2026. **Nothing has been submitted, no
account exists, and whether to go ahead is the owner's decision.**

## What today's Windows download would trip on

| In the public download | Problem | Store edition |
|---|---|---|
| 384 original EA art files and 568 original EA sound clips | Store policy 11.2 wants content that is ours or licensed. EA's modding guidelines allow free mods only, do not mention stores, and can be withdrawn at any time | left out; the build refuses them |
| Classic (downloads the 2008 freeware Red Alert files) and the RA2 mode | EA's content and EA's game names | left out |
| Community page (downloads and starts Combined Arms and OpenHV) | Policies 10.2.3 and 10.2.5: no other developer's software, games install and update through the Store only | left out |
| AI companion | It downloads models into the install folder, which is read-only in a Store package. Live AI must also be declared (11.16) | left out for now |
| GPLv3 | Allowed: the App Developer Agreement (4c, 4i) accepts open-source code, asks us to keep the source available and lets us supply our own licence | `COPYING` and `SOURCE.txt` are in the package; enter the GPL as the licence in the listing, or Microsoft's standard terms apply |

The Store edition is therefore the modern game alone, with the project's own art and sound. Its nine original countries
use the project's stand-in art.

## Build it (Windows host)

```powershell
packaging\windows\build-release.ps1 -Version 0.4.0-alpha.7 -StoreEdition `
    -OutputDirectory D:\rtsai-release\out -WorkDirectory D:\rtsai-release\work -RcEdit C:\tools\rcedit-x64.exe
```

It makes a package folder with `packaging/windows/store/build-msix.py` (which needs Python with Pillow) and packs it when
the Windows SDK's `makeappx.exe` is found. Without `-StoreIdentity` the package has a placeholder identity for local tests.
The Store wants version numbers above 1, so `0.4.0-alpha.7` becomes package version `1.4.7.0`.

## Still open

- A trial on the Mac published the Windows game, made the package folder (554 MB) and passed the strict standalone
  check. `-StoreEdition` itself has not run on Windows, the game has not started from a package, and `makeappx` and the Windows App Certification Kit have not seen the package.
- The strings EA would recognise (Kirov Airship, Tesla Tank, Yuri) are still in `languages/rules/en.ftl` underneath the
  project's own names (`standalone/names.ftl`: Heavy Airship, Arc Tank, Control Specialist). Players see the latter.
- Store listing, age rating and privacy details are the owner's to declare.
- The owner opens the developer account and reserves the name. Partner Center then shows the identity for `-StoreIdentity`.

Sources: [code signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options),
[Store policies 7.20](https://learn.microsoft.com/en-us/windows/apps/publish/store-policies),
[preparing a desktop app for MSIX](https://learn.microsoft.com/en-us/windows/msix/desktop/desktop-to-uwp-prepare),
[App Developer Agreement 8.11](https://go.microsoft.com/fwlink/?linkid=528905),
[EA's Command & Conquer modding guidelines](https://www.ea.com/games/command-and-conquer/modding-faq).
