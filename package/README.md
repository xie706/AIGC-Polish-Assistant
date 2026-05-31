# AIGC-Polish-Assistant Packaging

This directory contains the local full-stack application and PyInstaller packaging entrypoint.

## Local Build

Prerequisites:

- Python 3.9+
- Node.js 18+
- pip and npm

Windows:

```powershell
cd package
.\build.ps1
```

Linux / macOS:

```bash
cd package
chmod +x build.sh
./build.sh
```

Build outputs are written to `package/dist/` and are ignored by git.

## Runtime Files

The app creates runtime files next to the executable or inside `package/` during source runs:

- `.env`
- `ai_polish.db`
- `auth.json`
- `config.toml`

These files can contain API keys, admin passwords, uploaded document metadata, and local configuration. They are intentionally excluded from git.

Use `.env.example` as a safe template.
