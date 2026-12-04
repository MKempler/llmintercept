# Browser extension

Experimental Manifest V3 extension code for routing browser-based LLM API calls through a local or deployed LLM Intercept gateway.

This component has not been verified in Chrome. It is not ready to be relied on as a security control.

## Known issues

- The `webRequest` listener requests blocking behavior that normal Manifest V3 extensions cannot use outside managed enterprise environments.
- The content script wraps `window.fetch` in the extension's isolated world, which does not reliably intercept requests made by the host page.
- Requests fail open when the gateway cannot be reached or returns an unexpected response.
- Streaming requests can bypass the gateway path.
- The manifest targets older ChatGPT and Bard hostnames as well as current Claude and Gemini hostnames; current site compatibility is untested.

## Load for development

1. Start the gateway with `DEMO_MODE=true`.
2. Open `chrome://extensions/` in a Chromium browser.
3. Enable Developer mode and choose Load unpacked.
4. Select this `browser-extension` directory.
5. Set the gateway URL in the extension popup. The default is `http://localhost:8000`.

`./build.sh` copies the extension files into `dist/` and creates a zip archive. The archive is a generated artifact and is not committed.
