# Contributing to Remi

Thanks for your interest! Remi is an early-stage project; issues and pull requests are welcome.

## Ground rules

- Keep changes small and focused; one topic per PR.
- Run the tests in `remi-os/` before opening a PR: `cd remi-os && pytest -q`.
- Follow the existing code style; documentation is currently mostly Serbian.
- **Never commit** secrets, tokens, personal data, model weights (`.gguf`), voice files
  (`.onnx`), recordings or logs. Add them to `.gitignore` instead.
- For firmware changes, mention the board you tested on and attach `pio run` output if relevant.

## Reporting security issues

Please do not open a public issue for security problems. Use GitHub's private vulnerability
reporting (Security tab → Report a vulnerability) or contact the maintainer directly.

## What is most useful right now

- Testing the Windows installer build and the ESP32 one-click flasher on real hardware
- Reporting which robots/firmware work with the OpenAI-compatible `/v1` proxy
- Documentation and translations (docs are in Serbian; English help is welcome)
- Bug reports with logs from `<data>/logs/remi-os.log` (remove personal data first)
