# Security

The maps can hold confidential facts about a company. The program is made for one person on one computer.

## What is protected

| Risk | What the program does |
|---|---|
| Someone on the network | It listens on `127.0.0.1` only. Other computers cannot reach it. |
| A website open in the same browser | Requests from other sites are refused, by `Origin` and `Sec-Fetch-Site`. A request must name this computer as its host, which stops DNS rebinding. |
| Another person signed in to the same computer, such as on a shared Windows server | Every start makes a new access key. The browser gets it in exchange for a code that works once, for five minutes. It is never a cookie, because browsers send cookies to every port. Without the key no map opens. |
| A harmful map file | A file is checked and worked out once before anything is stored. It is refused above 20 MB, above 1,000 steps in a map, or with numbers nobody can mean. Text from it is shown as text, never run. |
| Code from the internet in the pages | None is loaded. Fonts and scripts come with the program, and the browser is told to refuse anything else (Content Security Policy). |
| Altered parts | Every library is pinned to a version and a checksum (`backend/uv.lock`, `frontend/package-lock.json`). Not pinned: the helper uv itself, which comes from the Windows package catalogue or from its maker, and the Python that uv fetches. |
| Sending data out | The program sends nothing. There is no telemetry and no update check. |

## What is not protected

- **The files are not encrypted.** Anyone who can read your user folder can read the maps in `maps.db`. Turn on BitLocker or FileVault, and lock your screen.
- **The folder of the program.** Someone who can change it can change what it does. Unpack it inside your own user folder, not on a shared drive or directly under `C:\`.
- **Programs you run yourself** can read your files, this one included.
- **A file you send** is readable by whoever gets it.
- **An AI assistant you connect** sends what it reads to its provider.
- **It is not a server.** Do not put it behind a proxy or a tunnel. It has no user accounts.
- The start file is not signed, so Windows cannot tell you who made it. Check the checksum on the Releases page.

`vsm.api.main` starts the program without a key, for development only.

The code is in `backend/src/vsm/api/guard.py` and `backend/src/vsm/launch.py`; the tests are in `backend/tests/test_guard.py`.
