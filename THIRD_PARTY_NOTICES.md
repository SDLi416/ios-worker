# Third-party components

The original code in this repository is MIT-licensed. Dependencies retain their own licenses.

- **WebDriverAgent** — downloaded separately from [appium/WebDriverAgent](https://github.com/appium/WebDriverAgent), pinned by `scripts/prepare_ui.py` to commit `3d6a4e03cdd673e540289c610f7e189f8ffea434` (16.15.3). Its upstream BSD license is reproduced in [third_party/WebDriverAgent-LICENSE](third_party/WebDriverAgent-LICENSE). No upstream source or compiled runner is bundled here.
- **FastAPI, Uvicorn, Pillow and Python dependencies** — installed using `requirements.lock`; package code is not vendored. Consult their distributed licenses when redistributing a runtime environment.
- **Apple Xcode, SDKs and simulator runtimes** — installed separately under Apple's terms. No Apple binaries, SDKs or runtime images are distributed here.

The optional launcher is compiled locally from this repository's Swift source. Generated client profiles and certificates are deployment-specific data, not part of the public distribution.

- **Maestro and Eclipse Temurin** are fetched separately by the optional studio preparer. Each pinned upstream archive is checked by SHA-256. Their source and license terms are available from [Maestro](https://github.com/mobile-dev-inc/Maestro) and [Eclipse Adoptium](https://adoptium.net/temurin/).
- **Remotion** and its compositor are installed by npm when the director renders. The template source is part of this repository. The renderer and its packages have their own [license terms](https://www.remotion.dev/license).
