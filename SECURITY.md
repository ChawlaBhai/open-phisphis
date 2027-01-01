# Security

Please report a security problem privately: open the **Security** tab of this repository on GitHub and choose **Report a vulnerability**. Don't open a public issue for it.

Say what you did, what happened, and which macOS version you use.

Worth knowing when you look for problems:

- phisphis holds the Microphone and Accessibility permissions. If you start it from a terminal, macOS grants them to that terminal, and so to everything you run in it.
- History, settings and recordings are plain files in `~/Library/Application Support/phisphis/`. They are not encrypted by the app.
- Cleanup talks to Ollama over plain HTTP. That is fine on `localhost`. If you point it at another computer, your text crosses the network unencrypted.
