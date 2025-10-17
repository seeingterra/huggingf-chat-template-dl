# Hugging Face Chat Template Downloader

A sleek, modern desktop app (PySide6 + QML) to search Hugging Face models and quickly view/copy/download their chat templates.

## Features
- Fast search for models on huggingface.co
- Detects chat_template from tokenizer_config.json / tokenizer.json
- Beautiful Material-styled UI with cards and dialogs
- Copy to clipboard and save templates locally
- Runs entirely as a desktop app (not browser-based)

## Requirements
- Python 3.9+
- macOS, Linux, or Windows

## Quick Start
1. Create and activate a virtual environment
2. Install dependencies
3. Run the app

### Commands
```
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
python src/main.py
```

## Notes
- Some models require an HF token to access. You can paste a token in settings (top-right) if needed.
- Rate limits: We limit concurrent metadata fetches to be friendly to the API.

## Next steps
- Add settings persistence (token, theme)
- More filters (license, library, language)
- Offline cache of previous searches
