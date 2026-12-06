# Shoot on the Mac from any director

Use Python 3.9+ on the director. Commands below assume its working directory is the installed skill. On Windows `py -3` also works. The client finds the sibling `ios-worker/private/connection.json` automatically. Alternatively set `IOS_WORKER_CONFIG` or put `--config <build-profile>` before the command. Keep the matching CA beside the profile. Use the normal build credential.

```text
python scripts/studio.py doctor
python scripts/studio.py open --project my-app --build BUILD_ID
python scripts/studio.py rehearse --session SESSION_ID --shot shot.json --take r1
python scripts/studio.py record --session SESSION_ID --shot shot.json --take r1
python scripts/studio.py fetch --job RECORD_JOB_ID --workspace PATH_TO_MEDIA
python scripts/studio.py close --session SESSION_ID
```

Use `--device UDID` with `open` for a specific managed device. The Worker enforces the reservation. A developer session already owned by the same task can be reused by ID. Keep ownership with its creator. Use the existing Worker session API for appearance and status bar. Use app launch arguments for language, locale, demo data and initial navigation. For example, pass `--fixture fixture.json` with `{"arguments":["-AppleLanguages","(en)","-AppleLocale","en_US"],"environment":{}}`. Add app-specific fixture flags only when implemented by that app. Each rehearsal or take relaunches the session app with these settings; relaunch preserves persisted app data. Implement deterministic fixture resets inside your app if needed.

Each shot JSON contains a lowercase `shot` identifier, optional `setup` array and required `steps` array. [Counter sample](../assets/counter-shot.json) works with the repository's CounterDemo. A Worker-validated subset of Maestro runs locally. Tap, double tap, long press, assertVisible and assertNotVisible accept a text selector or an object with `id` or `text` and optional `index`; the action keys are `tapOn`, `doubleTapOn`, `longPressOn`, `assertVisible`, `assertNotVisible`. Also supported are `inputText`, `swipe` with `direction` and optional millisecond `duration`, `extendedWaitUntil` with `visible` or `notVisible` and millisecond `timeout`, and the plain strings `scroll`, `hideKeyboard`, `waitForAnimationToEnd`. Use stable accessibility IDs and locally generated demo text. For recording, setup runs before the camera opens. Put an assertion after the action to prove the product outcome. Interactive exploration remains available through the existing Worker UI commands outside the take.

Get device capabilities via `GET /v1/studio`. Submit `POST /v1/jobs` with `action: studio`, `operation: rehearse` or `record`, `session_id`, `take` and the shot fields. Poll the normal job summary. Retry the same operation, session, shot, take and content after a lost response. For a changed flow or a new attempt, choose a new take ID. A failed recording can be diagnosed with the normal job log. The session timeout for a Maestro invocation is five minutes.

The checked-out bundle, the exact compiled Maestro flow, approximate command start/duration relative to recording start and measured video properties are recorded in the shot materials. Timing marks describe automation commands, so choose final cuts from the video. `fetch` writes `shots/<shot>/<take>-<job>/` with footage, flow, shot manifest and a local receipt. Interrupted downloads can retry into the same workspace. The server acknowledges all registered digests via `POST /v1/studio/<job>/receipt`; existing admin retention then applies. Release only your own session.
