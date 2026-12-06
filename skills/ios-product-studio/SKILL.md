---
name: ios-product-studio
description: Storyboard, rehearse and shoot an iOS app on a private Mac Worker with Maestro and simctl, then edit the verified takes locally with Remotion. Use for product demos, walkthrough videos, and independent shot retakes.
---

# iOS Product Studio

Act as the director on the machine that owns the editing workspace. The Mac supplies the simulator, Maestro and the camera through the existing Worker HTTPS connection. Windows, macOS and Linux can direct. Render on the director's machine.

1. Establish who the video is for, the feature to demonstrate, the delivery aspect ratio, and one observable outcome for each shot. Use the user's brief and app source. Work with demo fixtures and localized copy suitable for the audience.
2. Run `python scripts/studio.py doctor` from this skill. Use `ios-worker` for source sync, build, device inventory and optional UI exploration. Select an existing idle managed simulator. Open a studio session for that build with `open`, optionally passing the app's documented fixture arguments. Record the returned session ID. See [the shooting guide](references/shooting.md).
3. Write one shot JSON per starting state and visible action. Rehearse, inspect assertions, then record the same file. Keep model calls out of the timed shot. A changed take ID creates a retake of only that shot. A repeated submission of the identical take recovers its existing job. Close the session you opened when shooting is finished, including after failures.
4. Fetch each accepted recording to the editing volume. Fetch checks every byte count and SHA-256 before acknowledging the take. Use the action times in `shot.json` to find edit points and inspect the footage around them. Store review notes and edit decisions locally.
5. Follow [the editing guide](references/editing.md) to render the requested layouts. Check the exported MP4, visible interaction, legibility, captions, trim and any voiceover. Report the actual output paths, measured duration and any unverified delivery target.

A static page can use the existing Worker screenshot API. Choose a visible product action when recording motion. For a failed assertion, inspect the job's log summary and the existing UI tree before changing the shot. Preserve unfinished footage until transfer is verified.
